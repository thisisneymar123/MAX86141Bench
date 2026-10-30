"""One bounded C8-only capture, default LED-off, with raw evidence and verified OFF.

Requires pyserial. Does not flash firmware or operate the separate ECG board.
"""

import argparse
import csv
import json
from pathlib import Path
import re
import statistics
import subprocess
import time

from stream_capture_validation import HEADER, WAVELENGTHS, validate_capture, validate_dark_capture


class DeviceLines:
    def __init__(self):
        self.tail = b""

    def feed(self, data):
        self.tail += data
        result = []
        while b"\n" in self.tail:
            line, _, self.tail = self.tail.partition(b"\n")
            result.append(line.rstrip(b"\r").decode("ascii", errors="strict"))
        return result


def capture_settings(led, seconds):
    if type(led) is not int or led not in (0, 1, 2, 3):
        raise ValueError("Mode must select LED-off or physical LED1..3")
    if type(seconds) is not int or seconds not in (2, 60):
        raise ValueError("Bench windows must be exactly 2 or 60 seconds")
    return {
        "command": f"dark {seconds}" if led == 0 else f"stream {led} {seconds}",
        "led": led, "wavelength_nm": WAVELENGTHS.get(led, 0),
        "offset_counts": 8192 if led == 0 else 0,
        "led_pa": 0 if led == 0 else 8, "pilot_pa": 0,
        "nominal_led_range_mA": 31, "physical_led_current_measured": False,
        "mode": ("LED-off AFE residual; ALC enabled; not isolated PD current" if led == 0 else
                 "LED-on enclosure comparison; ALC enabled; not dark current"),
    }


def capture(seconds, prefix, led=0):
    settings = capture_settings(led, seconds)
    import serial
    from serial.tools import list_ports

    ports = [p for p in list_ports.comports() if p.vid == 0x303A and p.pid == 0x1001
             and (p.serial_number or "").upper() == "80:45:6B:2C:1B:C8"]
    if len(ports) != 1:
        raise RuntimeError("C8 target is not uniquely connected; no port opened")
    target = ports[0]
    owner = subprocess.run(["lsof", "-t", target.device], capture_output=True, text=True)
    if owner.stdout.strip() or owner.returncode not in (0, 1):
        raise RuntimeError("C8 serial port is occupied; no port opened")
    reader = DeviceLines()
    lines = []
    chunks = []
    commands = []
    serial_port = serial.Serial(port=None, baudrate=115200, timeout=0.02,
                                write_timeout=1, exclusive=True)
    serial_port.dtr = True
    serial_port.rts = False
    serial_port.port = target.device
    off_verified = False
    error = None
    byte_count = 0
    prefix = Path(prefix)
    with prefix.with_suffix(".raw.bin").open("xb") as raw, prefix.with_suffix(".log").open("x") as log:
        def pump():
            nonlocal byte_count
            data = serial_port.read(min(max(serial_port.in_waiting, 1), 4096))
            if not data:
                return []
            chunks.append({"monotonic": time.monotonic(), "offset": byte_count, "size": len(data)})
            byte_count += len(data)
            raw.write(data)
            records = reader.feed(data)
            for line in records:
                log.write(line + "\n")
                if line.startswith(("PART_ID[", "PASS passive", "DARK_CONFIG", "PASS capture", "FAIL ")):
                    print(line, flush=True)
            lines.extend(records)
            return records

        def drain(duration):
            end = time.monotonic() + duration
            records = []
            while time.monotonic() < end:
                records.extend(pump())
            return records

        def command(value):
            commands.append({"monotonic": time.monotonic(), "command": value})
            print("HOST> " + value, flush=True)
            serial_port.write((value + "\n").encode("ascii"))
            serial_port.flush()

        try:
            serial_port.open()
            drain(0.3)
            command("status")
            initial = "\n".join(drain(1.0))
            if "workflow=idle" not in initial or "3V3D=OFF 5V=OFF off_verified=yes fault_latched=no" not in initial:
                raise RuntimeError("Initial idle/OFF/no-FAULT gate did not pass")
            command("probe")
            probe = "\n".join(drain(8.0))
            if (re.findall(r"PART_ID\[\d+\]=0x([0-9A-Fa-f]{2})", probe) != ["25"] * 3 or
                    "PASS passive identity/reset/configuration" not in probe or "FAIL " in probe):
                raise RuntimeError("Fresh identity/reset/configuration probe did not pass")
            command("status")
            health = "\n".join(drain(1.0))
            if ("3V3D=ON 5V=ON off_verified=no fault_latched=no" not in health or
                    not re.search(r"DIAGv1 run=[1-9][0-9]* failure=none terminal=none", health)):
                raise RuntimeError("Fresh powered/diagnostic gate did not pass")
            command(settings["command"])
            end = time.monotonic() + seconds + 7
            completed = False
            while time.monotonic() < end:
                if any(re.match(r"(?:PASS|WARN|FAIL) capture\b", line) for line in pump()):
                    completed = True
                    break
            if not completed:
                raise RuntimeError("Bounded capture completion was not received")
            drain(0.3)
            command("status")
            drain(1.0)
        except BaseException as exc:
            error = repr(exc)
        finally:
            if serial_port.is_open:
                try:
                    command("stop")
                    drain(0.5)
                    command("status")
                    final = "\n".join(drain(1.2))
                    off_verified = "3V3D=OFF 5V=OFF off_verified=yes fault_latched=no" in final
                except BaseException as exc:
                    error = error or repr(exc)
                finally:
                    serial_port.close()
            print("HOST: OFF VERIFIED; serial closed" if off_verified else
                  "HOST: OFF UNCONFIRMED; disconnect MAX power", flush=True)

    report = {"target": target.serial_number, "port": target.device, "seconds": seconds,
              "mode": settings["mode"], "settings": settings,
              "off_verified": off_verified, "port_closed": not serial_port.is_open,
              "raw_bytes": byte_count, "tail_bytes": len(reader.tail),
              "chunks": chunks, "commands": commands, "error": error}
    try:
        if error or not off_verified or reader.tail:
            raise ValueError(error or "OFF or complete raw-line tail not verified")
        report["validation"] = (validate_dark_capture(lines, seconds) if led == 0 else
                                validate_capture(lines, led, seconds))
        if not report["validation"]["sample_count_acceptance_pass"]:
            raise ValueError("Window sample count exceeds the declared +/-1 policy")
        start = lines.index(HEADER) + 1
        stop = next(i for i in range(start, len(lines)) if lines[i].startswith("PASS capture"))
        rows = list(csv.reader(lines[start:stop]))
        report["channels"] = {}
        edge_seconds = min(10, seconds / 2)
        for channel in (1, 2):
            samples = [(int(row[0]), int(row[5])) for row in rows if int(row[4]) == channel]
            values = [value for _, value in samples]
            first = [value for elapsed, value in samples if elapsed < edge_seconds * 1000]
            last = [value for elapsed, value in samples if elapsed >= (seconds - edge_seconds) * 1000]
            report["channels"][str(channel)] = {
                "count": len(values), "raw_mean": statistics.mean(values),
                "corrected_mean_counts": statistics.mean(values) - settings["offset_counts"],
                "sd_counts": statistics.stdev(values), "raw_min": min(values), "raw_max": max(values),
                "zero": values.count(0), "full": values.count(524287),
                "edge_window_seconds": edge_seconds,
                "last_minus_first_mean_counts": statistics.mean(last) - statistics.mean(first),
            }
    except (ValueError, statistics.StatisticsError) as exc:
        report["error"] = report["error"] or str(exc)
    prefix.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("off_verified", "error", "validation", "channels")
                      if k in report}, indent=2), flush=True)
    return 1 if report["error"] else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, choices=(2, 60), required=True)
    parser.add_argument("--output-prefix", type=Path, required=True)
    args = parser.parse_args()
    return capture(args.seconds, args.output_prefix)


if __name__ == "__main__":
    raise SystemExit(main())
