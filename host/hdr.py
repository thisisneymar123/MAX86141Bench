"""Opt-in six-exposure dual-current protocol and lossless evidence handling."""

import csv
from dataclasses import asdict, dataclass
from datetime import datetime
import json
import math
from pathlib import Path
import re
import uuid

from .core import DeviceCaptureFailure, fields, require_status


HDR_CAPABILITY = "CAPABILITIES hdr=1"
HEADER = "elapsed_ms,slot,phase,led,wavelength_nm,tag,ppg,value"
WAVELENGTHS = (660, 770, 850)
CYCLE = tuple((slot, "low" if slot <= 3 else "high", (slot - 1) % 3 + 1,
               WAVELENGTHS[(slot - 1) % 3], slot + (pd - 1) * 6, pd)
              for slot in range(1, 7) for pd in (1, 2))
CSV_FIELDS = ("frame_index", "elapsed_ms", "slot", "phase", "led", "wavelength_nm", "tag", "ppg",
              "value", "raw_word", "led_range_ma", "pa", "nominal_led_current_ma", "pd_range_na",
              "saturated", "at_zero", "configuration_basis")


@dataclass(frozen=True)
class HdrParameters:
    low_range_ma: int = 62
    high_range_ma: int = 62
    low_pa: tuple = (4, 4, 4)
    high_pa: tuple = (8, 8, 8)
    adc1: int = 3
    adc2: int = 2

    def __post_init__(self):
        for value in (self.low_range_ma, self.high_range_ma):
            if type(value) is not int or value not in (31, 62, 93, 124):
                raise ValueError("LED range must be 31/62/93/124 mA")
        for values in (self.low_pa, self.high_pa):
            if (type(values) is not tuple or len(values) != 3 or
                    any(type(v) is not int or not 0 <= v <= 255 for v in values)):
                raise ValueError("Three immutable PA integers from 0 to 255 are required for each phase")
        for value in (self.adc1, self.adc2):
            if type(value) is not int or not 0 <= value <= 3:
                raise ValueError("ADC code must be an integer from 0 to 3")
        if any(self.low_range_ma * low > self.high_range_ma * high
               for low, high in zip(self.low_pa, self.high_pa)):
            raise ValueError("Low nominal current must not exceed high current for any LED")

    def to_hex(self):
        return bytes((self.low_range_ma // 31 - 1, self.high_range_ma // 31 - 1,
                      *self.low_pa, *self.high_pa, self.adc1, self.adc2)).hex().upper()

    @classmethod
    def from_hex(cls, payload):
        if not isinstance(payload, str) or not re.fullmatch(r"[0-9A-Fa-f]{20}", payload):
            raise ValueError("HDR payload must contain exactly 20 hexadecimal characters")
        data = bytes.fromhex(payload)
        return cls((data[0] + 1) * 31, (data[1] + 1) * 31,
                   tuple(data[2:5]), tuple(data[5:8]), data[8], data[9])

    @property
    def adc_ranges_na(self):
        return tuple((4096, 8192, 16384, 32768)[v] for v in (self.adc1, self.adc2))

    @property
    def nominal_currents_ma(self):
        return {"low": tuple(self.low_range_ma * v / 255 for v in self.low_pa),
                "high": tuple(self.high_range_ma * v / 255 for v in self.high_pa)}


@dataclass(frozen=True)
class HdrSettings:
    seconds: int = 10
    parameters: HdrParameters = HdrParameters()
    mode = "hdr"
    is_full = False
    led = 5
    output_rate_ratio = (24995, 1000)
    sync_timeout_ms = 181
    startup_allowance_seconds = 0.181
    endpoint_completion_grace_ms = 60
    terminal_diagnostic_allowance_ms = 100
    count_policy = "nominal_internal_clock_2pct_plus_1_frame"
    endpoint_policy = "no_new_frame_at_deadline_finish_existing_frame_with_bounded_tail"

    def __post_init__(self):
        if type(self.seconds) is not int or not 1 <= self.seconds <= 60:
            raise ValueError("Duration must be 1..60 seconds")
        if type(self.parameters) is not HdrParameters:
            raise ValueError("HDR requires an immutable HdrParameters snapshot")

    @property
    def command(self): return f"hdr {self.seconds} {self.parameters.to_hex()}"

    @property
    def output_rate_hz(self): return 24.995

    @property
    def sample_count_bounds(self):
        expected = self.seconds * self.output_rate_hz
        return max(1, math.floor(expected * 0.98) - 1), math.ceil(expected * 1.02) + 1

    @property
    def expected_metadata(self):
        return ("HDR_CONFIG protocol=1 sps=25 slots=6", "HDR_CONFIG data=" + self.parameters.to_hex(),
                "HDR_CONFIG verified=yes")

    @property
    def expected_registers(self):
        p = self.parameters
        return {0x02: 0x2A, 0x03: 0, 0x09: 0x10, 0x0A: 0, 0x0D: 4, 0x10: 0,
                0x11: p.adc2 << 4 | p.adc1 << 2 | 3, 0x12: 0, 0x13: 0xC0, 0x15: 0x11,
                0x20: 0x21, 0x21: 0xA3, 0x22: 0xCB,
                0x23: p.low_pa[0], 0x24: p.low_pa[1], 0x25: p.low_pa[2],
                0x26: p.high_pa[0], 0x27: p.high_pa[1], 0x28: p.high_pa[2], 0x29: 0,
                0x2A: (p.low_range_ma // 31 - 1) * 0x15,
                0x2B: (p.high_range_ma // 31 - 1) * 0x15}


@dataclass(frozen=True)
class HdrSample:
    frame_index: int
    elapsed_ms: int
    slot: int
    phase: str
    led: int
    wavelength_nm: int
    tag: int
    ppg: int
    value: int
    led_range_ma: int
    pa: int
    pd_range_na: int

    @property
    def saturated(self): return self.value == 524287

    @property
    def raw_word(self): return self.tag << 19 | self.value

    def csv_row(self):
        return (self.frame_index, self.elapsed_ms, self.slot, self.phase, self.led, self.wavelength_nm,
                f"0x{self.tag:02X}", self.ppg, self.value, f"0x{self.raw_word:06X}", self.led_range_ma,
                self.pa, self.led_range_ma * self.pa / 255, self.pd_range_na,
                int(self.saturated), int(self.value == 0), "requested_snapshot")


def is_display_sample(sample):
    return not isinstance(sample, HdrSample) or (sample.phase, sample.ppg) in (("low", 1), ("high", 2))


class HdrSession:
    def __init__(self, settings):
        self.settings = settings
        self.lines, self.samples = [], []
        self.started, self.done = False, None
        self.start_index, self.run, self.last_elapsed = None, None, -1

    def consume(self, line):
        self.lines.append(line)
        if line == HEADER:
            if self.started: raise ValueError("Duplicate HDR CSV header")
            previous = [s for s in self.lines[:-1] if s.startswith("DIAGv1 ")]
            if not previous: raise ValueError("No fresh pre-HDR diagnostic")
            info = fields(previous[-1], "DIAGv1 ")
            if (not re.fullmatch(r"[1-9][0-9]*", info.get("run", "")) or
                    info.get("failure") != "none" or info.get("terminal") != "none"):
                raise ValueError("HDR must start in a fresh healthy run")
            self.run, self.started, self.start_index = info["run"], True, len(self.lines) - 1
            return None
        if not self.started or self.done is not None:
            if re.match(r"\s*[+-]?[0-9].*,", line) or self.done is not None and re.match(r"(?:PASS|WARN|FAIL) capture\b", line):
                raise ValueError("HDR row/completion outside its single capture window")
            return None
        if line.startswith(("FAIL ", "CANCEL ")): raise DeviceCaptureFailure(line)
        if re.match(r"(?:PASS|WARN|FAIL) capture\b", line):
            match = re.fullmatch(r"PASS capture count1=(\d+) count2=(\d+) issues=0x0000", line)
            if match is None or len(self.samples) % 12: raise ValueError("Incomplete or failed HDR frame capture")
            self.done = int(match[1]), int(match[2])
            return None
        columns = next(csv.reader([line], strict=True))
        if (len(columns) != 8 or any(not re.fullmatch(r"[0-9]+", columns[i]) for i in (0, 1, 3, 4, 6, 7)) or
                not re.fullmatch(r"0x[0-9A-Fa-f]{2}", columns[5])):
            raise ValueError("Malformed original HDR CSV row")
        elapsed, slot, led, nm, tag, pd, value = (int(columns[i], 16 if i == 5 else 10) for i in (0, 1, 3, 4, 5, 6, 7))
        phase = columns[2]
        if (slot, phase, led, nm, tag, pd) != CYCLE[len(self.samples) % 12]:
            raise ValueError("Unexpected HDR exposure/phase/wavelength/tag/PD order")
        if (elapsed < self.last_elapsed or value > 524287 or
                not len(self.samples) % 12 and elapsed >= self.settings.seconds * 1000 or
                elapsed > self.settings.seconds * 1000 + self.settings.endpoint_completion_grace_ms):
            raise ValueError("HDR ADC/timestamp/deadline violation")
        p = self.settings.parameters
        sample = HdrSample(len(self.samples) // 12, elapsed, slot, phase, led, nm, tag, pd, value,
                           p.low_range_ma if phase == "low" else p.high_range_ma,
                           (p.low_pa if phase == "low" else p.high_pa)[led - 1], p.adc_ranges_na[pd - 1])
        self.last_elapsed = elapsed
        self.samples.append(sample)
        return sample

    def validate(self, *, tail, off_verified):
        if tail or not off_verified: raise ValueError("Complete HDR tail and verified OFF are required")
        replay = HdrSession(self.settings)
        for line in self.lines: replay.consume(line)
        if not self.samples or not self.done or replay.samples != self.samples or replay.done != self.done:
            raise ValueError("Original HDR CSV and parsed samples do not close")
        header = self.start_index
        completions = [i for i, line in enumerate(self.lines) if re.match(r"(?:PASS|WARN|FAIL) capture\b", line)]
        if len(completions) != 1 or completions[0] - header - 1 != len(self.samples):
            raise ValueError("HDR requires one exact original row window")
        completion = completions[0]
        initial = max(i for i, line in enumerate(self.lines[:header]) if line.startswith("DIAGv1 "))
        metadata = [(i, line) for i, line in enumerate(self.lines) if line.startswith("HDR_CONFIG")]
        registers = [(i, line) for i, line in enumerate(self.lines) if line.startswith("HDR_REG")]
        expected = [f"HDR_REG addr=0x{addr:02X} value=0x{value:02X}" for addr, value in self.settings.expected_registers.items()]
        if ([line for _, line in metadata] != list(self.settings.expected_metadata) or
                any(not initial < i < header for i, _ in metadata)):
            raise ValueError("Exact fresh applied HDR configuration required")
        if ([line for _, line in registers] != expected or
                any(not metadata[-1][0] < i < header for i, _ in registers)):
            raise ValueError("All 22 ordered fresh HDR register readbacks must match")
        if any(not line.isascii() or len(line) + 1 > 63 for _, line in metadata + registers):
            raise ValueError("HDR configuration exceeds bounded ASCII protocol")
        if any(line.startswith(("FULL_", "ACQ_", "WEAR_", "DARK_CONFIG", "BENCH_")) for line in self.lines):
            raise ValueError("Other acquisition evidence cannot qualify HDR")
        sync = [(i, line) for i, line in enumerate(self.lines) if line.startswith("HDR_SYNC")]
        if (len(sync) != 1 or not registers[-1][0] < sync[0][0] < header or
                re.fullmatch(r"HDR_SYNC discarded=(?:[0-9]|1[01])", sync[0][1]) is None):
            raise ValueError("Fresh bounded twelve-word HDR synchronization required")
        starts = [i for i, line in enumerate(self.lines[:initial]) if line.startswith("status=")]
        if not starts: raise ValueError("Fresh powered pre-HDR status required")
        baseline = self.lines[starts[-1]:initial + 1]
        require_status(baseline, True)
        if HDR_CAPABILITY not in baseline: raise ValueError("Fresh exact HDR capability required")
        prior = [fields(line, "AFE_STATUS ") for line in baseline if line.startswith("AFE_STATUS ")]
        if (len(prior) != 2 or "final" not in prior[0] or "alc_ovf" not in prior[1] or
                prior[0].get("run") != prior[1].get("run")):
            raise ValueError("Fresh pre-HDR AFE baseline required")

        def unsigned(info, key):
            if re.fullmatch(r"[0-9]+", info.get(key, "")) is None:
                raise ValueError("Missing or invalid HDR diagnostic: " + key)
            return int(info[key])

        def hexbyte(value):
            if not re.fullmatch(r"0x[0-9A-Fa-f]{2}", value): raise ValueError("Invalid HDR AFE byte")
            return int(value, 16)

        afe_run = unsigned(prior[0], "run") + 1
        count = len(self.samples) // 2
        if self.done != (count, count): raise ValueError("HDR PASS counts do not close with original CSV")
        starts = [i for i, line in enumerate(self.lines) if i > completion and line.startswith("status=")]
        if not starts or any(line.startswith(("DIAGv1 ", "DIAG capture ", "AFE_STATUS "))
                             for line in self.lines[completion + 1:starts[0]]):
            raise ValueError("Fresh post-HDR status evidence required")
        frozen_capture = frozen_afe = None
        for number, start in enumerate(starts):
            stop = starts[number + 1] if number + 1 < len(starts) else len(self.lines)
            block = self.lines[start:stop]
            require_status(block, False)
            for power in (s for s in block if s.startswith("power tca=")): require_status([block[0], power], False)
            diags = [fields(s, "DIAGv1 ") for s in block if s.startswith("DIAGv1 ")]
            if (len(diags) != 1 or diags[0].get("run") != self.run or diags[0].get("failure") != "none" or
                    diags[0].get("terminal") != "stream_complete"):
                raise ValueError("Final HDR diagnostic run/termination mismatch")
            safety = [fields(s, "DIAG safety ") for s in block if s.startswith("DIAG safety ")]
            if (len(safety) != 1 or set(safety[0]) != {"digital", "led", "fault", "overflow", "invalid", "acquisition_error"} or
                    any(safety[0][key] not in ("0", "1") for key in ("digital", "led")) or
                    any(unsigned(safety[0], key) != 0 for key in ("fault", "overflow", "invalid", "acquisition_error"))):
                raise ValueError("Final HDR safety snapshot is missing, malformed or reports data loss/fault")
            sources = [fields(s, "DIAG source ") for s in block if s.startswith("DIAG source ")]
            if len(sources) != 1 or sources[0].get("kind") != "stream_complete" or sources[0].get("cmd") != "hdr":
                raise ValueError("Final diagnostic must identify HDR command")
            captures = [fields(s, "DIAG capture ") for s in block if s.startswith("DIAG capture ")]
            if len(captures) != 1: raise ValueError("One final HDR capture diagnostic per status required")
            capture = captures[0]
            expected_capture = {"led": 5, "duration_ms": self.settings.seconds * 1000,
                                "count1": count, "count2": count, "tx_accepted": len(self.samples)}
            if any(unsigned(capture, key) != value for key, value in expected_capture.items()):
                raise ValueError("Final HDR diagnostic settings/counts mismatch")
            elapsed = unsigned(capture, "elapsed_ms")
            if not max(self.settings.seconds * 1000, self.last_elapsed) <= elapsed <= self.settings.seconds * 1000 + 160:
                raise ValueError("HDR terminal diagnostic exceeds declared endpoint allowances")
            afe = [fields(s, "AFE_STATUS ") for s in block if s.startswith("AFE_STATUS ")]
            if len(afe) != 2 or any(unsigned(info, "run") != afe_run for info in afe):
                raise ValueError("Final HDR AFE pair must belong to this acquisition")
            analog, alarms = afe
            if (set(analog) != {"run", "final", "polls", "status1_or", "status2_or", "alarm_mask"} or
                    set(alarms) != {"run", "alc_ovf", "led_comp", "vdd_oor"} or analog["final"] != "1" or
                    unsigned(analog, "polls") == 0 or hexbyte(analog["status1_or"]) & 0x2A or
                    hexbyte(analog["alarm_mask"]) != 0 or any(unsigned(alarms, k) for k in ("alc_ovf", "led_comp", "vdd_oor"))):
                raise ValueError("Final HDR AFE summary incomplete or reports analog alarms")
            hexbyte(analog["status2_or"])
            if frozen_capture is not None and (capture != frozen_capture or afe != frozen_afe):
                raise ValueError("Frozen HDR capture/AFE diagnostic changed during cleanup")
            frozen_capture, frozen_afe = capture, afe
        frames = len(self.samples) // 12
        low, high = self.settings.sample_count_bounds
        return {"run_id": int(self.run), "afe_run_id": afe_run, "frames": frames,
                "csv_rows": len(self.samples), "actual_count1": count, "actual_count2": count,
                "nominal_frames": self.settings.seconds * self.settings.output_rate_hz,
                "output_rate_ratio": list(self.settings.output_rate_ratio),
                "sample_count_bounds": [low, high], "sample_count_policy": self.settings.count_policy,
                "sample_count_acceptance_pass": low <= frames <= high,
                "endpoint_policy": self.settings.endpoint_policy,
                "endpoint_completion_grace_ms": 60, "terminal_diagnostic_allowance_ms": 100,
                "terminal_elapsed_ms": int(frozen_capture["elapsed_ms"]),
                "safety": safety[0],
                "afe": dict(frozen_afe[0], **frozen_afe[1]),
                "verified_configuration": {"metadata": [line for _, line in metadata],
                    "registers": {f"0x{addr:02X}": f"0x{value:02X}" for addr, value in self.settings.expected_registers.items()}},
                "timestamp_semantics": "FIFO read elapsed; not conversion time"}


class HdrEvidenceWriter:
    def __init__(self, folder, settings, simulated=False):
        folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
        self.prefix = folder / (("SIMULATED-" if simulated else "") +
                               datetime.now().strftime("%Y%m%d-%H%M%S") + "-HDR-" + uuid.uuid4().hex[:8])
        self.settings, self.simulated = settings, simulated
        self._raw = self.prefix.with_suffix(".raw.bin").open("xb")
        self._log = self.prefix.with_suffix(".device.log").open("x", encoding="ascii", newline="\n")
        self._csv = self.prefix.with_suffix(".csv").open("x", encoding="ascii", newline="")
        self.csv = csv.writer(self._csv); self.csv.writerow(CSV_FIELDS)

    def raw(self, data): self._raw.write(data)
    def line(self, line): self._log.write(line + "\n")
    def sample(self, sample): self.csv.writerow(sample.csv_row())

    def finish(self, report):
        for stream in (self._raw, self._log, self._csv): stream.flush(); stream.close()
        raw_lines = [s.rstrip(b"\r") for s in self.prefix.with_suffix(".raw.bin").read_bytes().split(b"\n") if s]
        log_lines = self.prefix.with_suffix(".device.log").read_bytes().split(b"\n")[:-1]
        try:
            replay = HdrSession(self.settings)
            for line in log_lines: replay.consume(line.decode("ascii"))
            expected = [list(CSV_FIELDS)] + [[str(v) for v in s.csv_row()] for s in replay.samples]
            with self.prefix.with_suffix(".csv").open(encoding="ascii", newline="") as stream:
                csv_log_match = list(csv.reader(stream, strict=True)) == expected
        except (ValueError, csv.Error, UnicodeError): csv_log_match = False
        p = self.settings.parameters
        verified = None if self.simulated else report.get("validation", {}).get("verified_configuration")
        report = dict(report, raw_log_match=raw_lines == log_lines, csv_log_match=csv_log_match,
                      simulated=self.simulated, mode="hdr", seconds=self.settings.seconds,
                      acquisition="experimental dual-current raw; no clinical interpretation",
                      requested_parameters=asdict(p), expected_applied_parameters=asdict(p),
                      applied_parameters=asdict(p) if verified else None, verified_configuration=verified,
                      expected_nominal_led_currents_ma=p.nominal_currents_ma,
                      nominal_led_currents_ma=p.nominal_currents_ma if verified else None,
                      expected_pd_ranges_nA=list(p.adc_ranges_na), pd_ranges_nA=list(p.adc_ranges_na) if verified else None,
                      physical_led_current_measured=False, temperature_enabled=False,
                      fixed_parameters={"sps": 25, "output_rate_ratio": [24995, 1000], "average": 1,
                          "tint_us": 117.3, "settle_us": 12, "alc": "on", "offset_counts": 0,
                          "low_power": True, "pd_bias": "0x11"},
                      display_selection={"PD1": "low", "PD2": "high"}, raw_words_per_frame=12,
                      raw_word_semantics="24-bit FIFO word reconstructed losslessly from original tag and 19-bit ADC value",
                      csv_configuration_semantics="Range/PA/current annotations use requested_snapshot; only verified_configuration proves applied register readback",
                      saturation_semantics="saturated=1 only at ADC full-scale 524287; at_zero marks the lower rail",
                      wavelength_mapping="user provided: LED1=660nm LED2=770nm LED3=850nm; not spectrally verified",
                      timestamp_semantics="firmware FIFO-read elapsed, not exact conversion time")
        if not report["raw_log_match"] or not csv_log_match or not verified: report["complete"] = False
        self.prefix.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return report
