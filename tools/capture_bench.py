"""One explicit off-body C8 bench window with strict evidence and safe cleanup.

Requires pyserial only for actual capture. No automatic profile progression,
current adjustment, flashing, GUI operation, or contact with the ECG board.
"""

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import re
import subprocess
import time

from bench_capture_validation import (HEADER, PROFILES, capture_settings, fields,
                                      summarize_bench_capture, unsigned, validate_bench_capture)


class DeviceLines:
    """Keep framing errors as evidence without preventing the shutdown drain."""

    def __init__(self):
        self.tail = b""
        self.error = None

    def feed(self, data):
        self.tail += data
        records = []
        while b"\n" in self.tail:
            raw, _, self.tail = self.tail.partition(b"\n")
            if raw.endswith(b"\r"):
                raw = raw[:-1]
            try:
                line = raw.decode("ascii", errors="strict")
            except UnicodeDecodeError:
                self.error = self.error or "Non-ASCII device bytes"
                line = raw.decode("ascii", errors="backslashreplace")
            if b"\r" in raw or len(raw) > 4096:
                self.error = self.error or "Malformed or oversized device line"
            records.append(line)
        if len(self.tail) > 4096:
            self.error = self.error or "Oversized unfinished device line"
        return records


def select_target(ports):
    candidates = [port for port in ports if port.vid == 0x303A and port.pid == 0x1001 and
                  (port.serial_number or "").replace(":", "").upper() == "80456B2C1BC8"]
    if len(candidates) != 1:
        raise ValueError("C8 USB303A:1001/80:45:6B:2C:1B:C8 is not uniquely connected")
    return candidates[0]


def require_status(lines, *, powered):
    statuses = [line for line in lines if line.startswith("status=")]
    powers = [fields(line, "power ") for line in lines if line.startswith("power ")]
    if not statuses or "workflow=idle" not in statuses[-1].split() or not powers:
        raise ValueError("Fresh idle status is required")
    expected = {"3V3D": "ON" if powered else "OFF", "5V": "ON" if powered else "OFF",
                "off_verified": "no" if powered else "yes", "fault_latched": "no"}
    if any(powers[-1].get(key) != value for key, value in expected.items()):
        raise ValueError("Fresh power/OFF/no-FAULT gate failed")
    if powered:
        diags = [fields(line, "DIAGv1 ") for line in lines if line.startswith("DIAGv1 ")]
        if (not diags or not unsigned(diags[-1], "run") or diags[-1].get("failure") != "none" or
                diags[-1].get("terminal") != "none"):
            raise ValueError("Fresh healthy powered diagnostic run is required")


def require_probe(lines):
    ids = [line for line in lines if line.startswith("PART_ID[")]
    if (ids != [f"PART_ID[{index}]=0x25" for index in (1, 2, 3)] or
            "PASS passive identity/reset/configuration" not in lines or
            any(line.startswith(("FAIL ", "CANCEL ")) for line in lines)):
        raise ValueError("Fresh three-ID 0x25/reset/configuration probe failed")


def capture(profile, seconds, prefix, *, serial_factory=None, enumerate_ports=None,
            owner_query=None, clock=time.monotonic, printer=print):
    """Acquire one requested profile; injectable dependencies are for offline tests."""
    settings = capture_settings(profile, seconds)
    prefix = Path(prefix)
    paths = {name: Path(str(prefix) + suffix) for name, suffix in
             (("raw", ".raw.bin"), ("log", ".device.log"), ("csv", ".csv"), ("json", ".json"))}
    # All paths are reserved exclusively before any enumeration or port access.
    for path in paths.values():
        if path.exists():
            raise FileExistsError("Evidence already exists: " + str(path))
    with ExitStack() as stack:
        raw = stack.enter_context(paths["raw"].open("xb"))
        log = stack.enter_context(paths["log"].open("x", encoding="ascii", newline="\n"))
        csv_file = stack.enter_context(paths["csv"].open("x", encoding="ascii", newline="\n"))
        summary = stack.enter_context(paths["json"].open("x", encoding="utf-8"))
        reader = DeviceLines()
        lines, chunks, commands = [], [], []
        byte_count = 0
        serial_port = None
        in_csv = False
        capture_requested = False
        off_verified = False
        report = {"complete": False, "progression_allowed": False, "error": None,
                  "analysis_qualified": False, "baseline_zero_diagnostic_warning": False,
                  "progression_scope": "blocked", "quality_warning": None,
                  "settings": settings, "profile": profile, "seconds": seconds,
                  "target": None, "port": None, "evidence": {key: str(path) for key, path in paths.items()},
                  "acquisition": "Off-body experimental raw bench comparison; no clinical interpretation",
                  "analysis_units": "Signed offset subtraction; code-equivalent pA inferred, not measured or isolated PD current",
                  "wavelength_mapping": "LED1=660nm LED2=770nm LED3=850nm, user-provided and not spectrally verified",
                  "commands": commands, "chunks": chunks}

        def pump():
            nonlocal byte_count, in_csv
            data = serial_port.read(min(max(serial_port.in_waiting, 1), 4096))
            if not data:
                return []
            raw.write(data)
            chunks.append({"monotonic": clock(), "offset": byte_count, "size": len(data)})
            byte_count += len(data)
            records = reader.feed(data)
            for line in records:
                log.write(line + "\n")
                if line == HEADER:
                    in_csv = True
                elif re.match(r"(?:PASS|WARN|FAIL) capture\b", line):
                    in_csv = False
                if in_csv:
                    csv_file.write(line + "\n")
                if line.startswith(("PART_ID[", "PASS passive", "BENCH_CONFIG ", "BENCH_REG ",
                                    "AFE_STATUS ", "PASS capture", "WARN ", "FAIL ")):
                    printer(line, flush=True)
            lines.extend(records)
            return records

        def drain(duration):
            deadline = clock() + duration
            records = []
            while clock() < deadline:
                records.extend(pump())
            return records

        def command(value):
            commands.append({"monotonic": clock(), "command": value})
            printer("HOST> " + value, flush=True)
            payload = (value + "\n").encode("ascii")
            if serial_port.write(payload) != len(payload):
                raise RuntimeError("Serial command write was incomplete")
            serial_port.flush()

        def owner_gate(device):
            aliases = [device]
            if device.startswith("/dev/cu."):
                aliases.append(device.replace("/dev/cu.", "/dev/tty.", 1))
            elif device.startswith("/dev/tty."):
                aliases.append(device.replace("/dev/tty.", "/dev/cu.", 1))
            for path in aliases:
                owner = owner_query(path)
                if owner.stdout.strip() or getattr(owner, "stderr", "").strip() or owner.returncode not in (0, 1):
                    raise RuntimeError("C8 serial ownership could not be verified; no port opened")

        try:
            if serial_factory is None or enumerate_ports is None:
                import serial
                from serial.tools import list_ports
                serial_factory = serial_factory or serial.Serial
                enumerate_ports = enumerate_ports or list_ports.comports
            if owner_query is None:
                owner_query = lambda device: subprocess.run(["lsof", "-t", device], capture_output=True,
                                                            text=True, timeout=3)
            target = select_target(enumerate_ports())
            report.update(target=target.serial_number, port=target.device)
            owner_gate(target.device)
            serial_port = serial_factory(port=None, baudrate=115200, timeout=0.02,
                                         write_timeout=1, exclusive=True)
            serial_port.dtr, serial_port.rts = True, False
            serial_port.port = target.device
            owner_gate(target.device)
            serial_port.open()
            drain(0.3)
            command("stop")
            drain(0.5)
            command("status")
            require_status(drain(1.0), powered=False)
            command("probe")
            require_probe(drain(8.0))
            command("status")
            require_status(drain(1.0), powered=True)
            if reader.error:
                raise ValueError(reader.error)
            command(settings["command"])
            capture_requested = True
            deadline = clock() + seconds + 7
            completed = False
            while clock() < deadline:
                records = pump()
                if any(re.match(r"(?:PASS|WARN|FAIL) capture\b", line) for line in records):
                    completed = True
                    break
                if reader.error or any(line.startswith(("FAIL ", "CANCEL ")) for line in records):
                    raise ValueError(reader.error or "Device cancelled or failed the bench run")
            if not completed:
                raise RuntimeError("Bounded bench capture completion was not received")
            drain(0.3)
            # Preserve the unmodified terminal run before the explicit cleanup stop.
            command("status")
            drain(1.0)
        except BaseException as exc:
            report["error"] = repr(exc)
        finally:
            if serial_port is not None and serial_port.is_open:
                try:
                    for value, duration in (("stop", 0.5), ("status", 1.2)):
                        try:
                            command(value)
                        except BaseException as exc:
                            report["error"] = report["error"] or repr(exc)
                        try:
                            received = drain(duration)
                            if value == "status":
                                received.extend(drain(0.2))
                                require_status(received, powered=False)
                                off_verified = True
                        except BaseException as exc:
                            report["error"] = report["error"] or repr(exc)
                except BaseException as exc:
                    report["error"] = report["error"] or repr(exc)
                finally:
                    try:
                        serial_port.close()
                    except BaseException as exc:
                        report["error"] = report["error"] or repr(exc)
            printer("HOST: OFF VERIFIED; serial closed" if off_verified and not serial_port.is_open else
                    "HOST: OFF UNCONFIRMED; disconnect MAX power", flush=True)

        raw.flush()
        log.flush()
        csv_file.flush()
        raw_data = paths["raw"].read_bytes()
        normalized = b"\n".join(part[:-1] if part.endswith(b"\r") else part
                                 for part in raw_data.split(b"\n")[:-1])
        if raw_data.endswith(b"\n"):
            normalized += b"\n"
        raw_log_match = not reader.tail and normalized == paths["log"].read_bytes()
        report.update(off_verified=off_verified,
                      port_closed=serial_port is None or not serial_port.is_open,
                      raw_bytes=byte_count, tail_bytes=len(reader.tail),
                      raw_log_match=raw_log_match, capture_requested=capture_requested)
        try:
            report["channels"] = summarize_bench_capture(lines, profile, seconds)
        except ValueError as exc:
            report["analysis_error"] = str(exc)
        try:
            if report["error"] or reader.error or not raw_log_match or not report["port_closed"]:
                raise ValueError(report["error"] or reader.error or "Raw/log closure or port closure failed")
            validation = validate_bench_capture(lines, profile, seconds, tail=reader.tail,
                                                off_verified=off_verified)
            report["validation"] = validation
            report["channels"] = validation["channels"]
            report["complete"] = True
            report["progression_allowed"] = validation["progression_allowed"]
            report["analysis_qualified"] = validation["quality_qualified"]
            report["baseline_zero_diagnostic_warning"] = validation["baseline_zero_diagnostic_warning"]
            report["progression_scope"] = validation["progression_scope"]
            report["quality_warning"] = validation["quality_warning"]
            if not validation["progression_allowed"]:
                report["error"] = "Zero/full-scale clipping risk: progression stopped; no automatic parameter change"
        except ValueError as exc:
            report["error"] = report["error"] or str(exc)
        summary.write(json.dumps(report, indent=2) + "\n")
        summary.flush()
        printer(json.dumps({key: report[key] for key in
                            ("complete", "off_verified", "port_closed", "progression_allowed", "analysis_qualified",
                             "baseline_zero_diagnostic_warning", "progression_scope", "quality_warning", "error")}, indent=2), flush=True)
        return 0 if report["complete"] and report["progression_allowed"] and not report["error"] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES, required=True)
    parser.add_argument("--seconds", type=int, choices=(2, 60), required=True)
    parser.add_argument("--output-prefix", type=Path, required=True)
    args = parser.parse_args()
    return capture(args.profile, args.seconds, args.output_prefix)


if __name__ == "__main__":
    raise SystemExit(main())
