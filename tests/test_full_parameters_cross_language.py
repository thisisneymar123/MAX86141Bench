"""Compare real C++ firmware parameter logic to host, without opening devices."""
from dataclasses import replace
from itertools import product
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

from host.core import FullAcquisitionParameters, Settings

ROOT = Path(__file__).resolve().parents[1]
MODES = ("dark", "led1", "led2", "led3", "wear")


def decode(data):
    return FullAcquisitionParameters(
        led_ranges_ma=tuple((v+1)*31 for v in data[:3]), pa=tuple(data[3:6]),
        adc1=data[6], adc2=data[7], tint=data[8], sample_rate_code=data[9], average_code=data[10],
        settle_code=data[11], pd1_bias=data[12], pd2_bias=data[13],
        alc_disabled=bool(data[14]&1), add_offset=bool(data[14]&2), filter_fdm=bool(data[14]&4),
        low_power=bool(data[14]&8), burst_enabled=bool(data[14]&16), burst_rate_code=data[15])


class FullParametersCrossLanguage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler=shutil.which("g++") or shutil.which("clang++")
        if not compiler: raise unittest.SkipTest("native C++ compiler required")
        cls.directory=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        cls.executable=Path(cls.directory.name)/("bridge.exe" if os.name=="nt" else "bridge")
        result=subprocess.run([compiler,"-std=c++11","-I"+str(ROOT/"include"),
            str(ROOT/"tests/full_parameters_bridge.cpp"),"-o",str(cls.executable)],
            capture_output=True,text=True,timeout=40)
        if result.returncode: raise AssertionError(result.stdout+result.stderr)

    def compare(self,cases):
        lines=[]; expected=[]
        for mode,seconds,data in cases:
            hex_data=bytes(data).hex().upper()
            lines.append(f"{mode} {seconds} {hex_data}\n")
            try:
                if data[14]&0xE0: raise ValueError("reserved flag")
                p=decode(data);s=Settings(MODES[mode],seconds,p)
            except (ValueError,IndexError):
                expected.append("0");continue
            self.assertEqual(p.to_hex(),hex_data)
            low,high=s.sample_count_bounds
            fields=("1",s.applied_parameters.to_hex(),*s.output_rate_ratio,
                    s.applied_parameters.offset_counts,s.sync_timeout_ms,s.endpoint_completion_grace_ms,low,high,
                    bytes(s.expected_registers.values()).hex().upper())
            expected.append(" ".join(map(str,fields)))
        result=subprocess.run([str(self.executable)],input="".join(lines),
            capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stderr)
        actual=result.stdout.splitlines()
        self.assertEqual(len(actual),len(expected))
        for request,want,got in zip(lines,expected,actual):
            self.assertEqual(got,want,request)

    def test_exhaustive_mode_sps_average_tint_lowpower_burst_matrix(self):
        cases=[]
        for i,(mode,sps,avg,tint,lp,burst,burst_rate) in enumerate(product(
                range(5),range(20),range(8),range(4),range(2),range(2),range(4))):
            p=FullAcquisitionParameters(led_ranges_ma=tuple((1+(i+j)%4)*31 for j in range(3)),
                pa=(i%256,(i//256)%256,255),adc1=i%4,adc2=(i//4)%4,tint=tint,
                sample_rate_code=sps,average_code=avg,settle_code=(i//16)%4,
                pd1_bias=(1,5,6,7)[(i//64)%4],pd2_bias=(1,5,6,7)[(i//256)%4],
                alc_disabled=bool(i&1),add_offset=bool(i&2),filter_fdm=bool(i&4),
                low_power=bool(lp),burst_enabled=bool(burst),burst_rate_code=burst_rate)
            cases.append((mode,1+i%60,bytes.fromhex(p.to_hex())))
        self.compare(cases)

    def test_each_payload_byte_all_values_and_reserved_flags(self):
        baseline=bytes.fromhex(FullAcquisitionParameters().to_hex())
        cases=[]
        for index,value in product(range(16),range(256)):
            data=bytearray(baseline);data[index]=value
            cases.append((4,30,data))
        self.compare(cases)

    def test_every_duration_for_each_output_ratio(self):
        cases=[];seen=set()
        for sps,avg,burst,burst_rate in product(range(20),range(8),range(2),range(4)):
            p=FullAcquisitionParameters(tint=0,low_power=False,sample_rate_code=sps,
                average_code=avg,burst_enabled=bool(burst),burst_rate_code=burst_rate)
            try: Settings("led1",1,p)
            except ValueError: continue
            if p.output_rate_ratio in seen: continue
            seen.add(p.output_rate_ratio)
            for seconds in range(1,61): cases.append((1,seconds,bytes.fromhex(p.to_hex())))
        self.compare(cases)


if __name__=="__main__": unittest.main()
