"""Pure raw-data protocol and evidence handling; no serial or GUI imports."""

import csv
from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import re
import uuid

from tools.stream_capture_validation import validate_capture, validate_dark_capture


HEADER = "elapsed_ms,led,wavelength_nm,tag,ppg,value"
WAVELENGTHS = {0: 0, 1: 660, 2: 770, 3: 850}
CYCLE = ((1, 1, 1), (1, 2, 7), (2, 1, 2), (2, 2, 8), (3, 1, 3), (3, 2, 9))
WEAR_METADATA = (
    "WEAR_CONFIG protocol=1 sps=25 ppg=2 slots=3 offset_counts=0",
    "WEAR_CONFIG leds=1,2,3 pa=8 range_mA=31 verified=yes",
    "WEAR_CONFIG tags=01,07,02,08,03,09",
)


@dataclass(frozen=True)
class Settings:
    mode: str = "wear"
    seconds: int = 10

    def __post_init__(self):
        if self.mode not in ("wear", "dark", "led1", "led2", "led3"):
            raise ValueError("Unknown capture mode")
        if type(self.seconds) is not int or not 1 <= self.seconds <= 60:
            raise ValueError("Duration must be 1..60 seconds")

    @property
    def led(self):
        return 4 if self.mode == "wear" else 0 if self.mode == "dark" else int(self.mode[-1])

    @property
    def command(self):
        if self.mode == "wear": return f"wear {self.seconds}"
        if self.mode == "dark": return f"dark {self.seconds}"
        return f"stream {self.led} {self.seconds}"


class LineDecoder:
    def __init__(self): self.tail = b""

    def feed(self, data):
        self.tail += data
        lines = []
        while b"\n" in self.tail:
            raw, self.tail = self.tail.split(b"\n", 1)
            if len(raw) > 4096: raise ValueError("Oversized device line")
            line = raw.rstrip(b"\r").decode("ascii", errors="strict")
            if "\r" in line: raise ValueError("Unexpected carriage return")
            if line: lines.append(line)
        if len(self.tail) > 4096: raise ValueError("Oversized device line")
        return lines


def select_target(ports):
    candidates = [p for p in ports if p.vid == 0x303A and p.pid == 0x1001 and
                  (p.serial_number or "").replace(":", "").upper() == "80456B2C1BC8"]
    if len(candidates) != 1: raise ValueError("C8/MAX target is not uniquely connected")
    return candidates[0]


def require_status(lines, powered):
    statuses = [s for s in lines if s.startswith("status=")]
    powers = [s for s in lines if s.startswith("power tca=")]
    if not statuses or "workflow=idle" not in statuses[-1] or not powers:
        raise ValueError("Fresh idle status is required")
    expected = ("3V3D=ON 5V=ON off_verified=no fault_latched=no" if powered else
                "3V3D=OFF 5V=OFF off_verified=yes fault_latched=no")
    if expected not in powers[-1]: raise ValueError("Fresh power/FAULT gate failed")
    if powered:
        diag = [s for s in lines if s.startswith("DIAGv1 ")]
        if not diag or not re.fullmatch(r"DIAGv1 run=[1-9][0-9]* failure=none terminal=none", diag[-1]):
            raise ValueError("Fresh clear diagnostic run is required")


def require_probe(lines):
    ids = [s for s in lines if s.startswith("PART_ID[")]
    if (ids != [f"PART_ID[{i}]=0x25" for i in range(1, 4)] or
            "PASS passive identity/reset/configuration" not in lines or
            any(s.startswith(("FAIL ", "CANCEL ")) for s in lines)):
        raise ValueError("Fresh three-ID/reset/configuration probe failed")


def fields(line, prefix):
    result = {}
    for token in line[len(prefix):].split():
        key, sep, value = token.partition("=")
        if not sep or not value or key in result: raise ValueError("Malformed diagnostic fields")
        result[key] = value
    return result


@dataclass(frozen=True)
class Sample:
    frame_index: int
    elapsed_ms: int
    led: int
    wavelength_nm: int
    tag: int
    ppg: int
    value: int


class CaptureSession:
    def __init__(self, settings):
        self.settings = settings
        self.lines = []
        self.samples = []
        self.started = False
        self.done = None
        self.start_index = None
        self.run = None
        self.last_elapsed = -1

    def consume(self, line):
        self.lines.append(line)
        if line == HEADER:
            if self.started: raise ValueError("Duplicate CSV header")
            self.started = True
            self.start_index = len(self.lines) - 1
            previous = [s for s in self.lines[:-1] if s.startswith("DIAGv1 ")]
            if not previous: raise ValueError("No fresh pre-capture DIAG")
            info = fields(previous[-1], "DIAGv1 ")
            if (not re.fullmatch(r"[1-9][0-9]*", info.get("run", "")) or
                    info.get("failure") != "none" or info.get("terminal") != "none"):
                raise ValueError("Capture must begin in a fresh healthy run")
            self.run = info["run"]
            return None
        if not self.started or self.done is not None:
            if (re.match(r"\d+,", line) or
                    self.done is not None and re.match(r"(?:PASS|WARN|FAIL) capture\b", line)):
                raise ValueError("CSV/completion outside the single capture window")
            return None
        if re.match(r"(?:PASS|WARN|FAIL) capture\b", line):
            match = re.fullmatch(r"PASS capture count1=(\d+) count2=(\d+) issues=0x0000", line)
            if match is None: raise ValueError("Capture did not finish with zero issues")
            cycle_size = 6 if self.settings.mode == "wear" else 2
            if len(self.samples) % cycle_size: raise ValueError("Incomplete frame")
            self.done = (int(match[1]), int(match[2]))
            return None
        columns = next(csv.reader([line], strict=True))
        if len(columns) != 6: raise ValueError("Malformed original CSV row")
        if any(not re.fullmatch(r"\d+", columns[i]) for i in (0, 1, 2, 4, 5)):
            raise ValueError("Malformed CSV integer")
        elapsed, led, nm, channel, value = (int(columns[i]) for i in (0, 1, 2, 4, 5))
        if not re.fullmatch(r"0x[0-9A-Fa-f]{2}", columns[3]): raise ValueError("Malformed tag")
        tag = int(columns[3], 16)
        if self.settings.mode == "wear":
            cycle_size = 6
            wanted = CYCLE[len(self.samples) % 6]
        else:
            cycle_size = 2
            ppg = 1 + len(self.samples) % 2
            wanted = (self.settings.led, ppg, 1 if ppg == 1 else 7)
        if (led, channel, tag) != wanted or nm != WAVELENGTHS[led]:
            raise ValueError("Unexpected wavelength/tag/channel order")
        if value > 524287 or elapsed < self.last_elapsed:
            raise ValueError("ADC range or elapsed order violation")
        self.last_elapsed = elapsed
        sample = Sample(len(self.samples) // cycle_size, elapsed, led, nm, tag, channel, value)
        self.samples.append(sample)
        return sample

    def validate(self, *, tail, off_verified):
        if tail or not off_verified: raise ValueError("Complete tail and verified OFF are required")
        if self.settings.mode != "wear":
            return (validate_dark_capture(self.lines, self.settings.seconds) if self.settings.led == 0 else
                    validate_capture(self.lines, self.settings.led, self.settings.seconds))
        if not self.done or not self.samples or len(self.samples) % 6:
            raise ValueError("Complete six-channel capture was not received")
        headers = [i for i, s in enumerate(self.lines) if s == HEADER]
        completions = [i for i, s in enumerate(self.lines) if re.match(r"(?:PASS|WARN|FAIL) capture\b", s)]
        if len(headers) != 1 or len(completions) != 1:
            raise ValueError("Exactly one header and completion are required")
        completion = completions[0]
        if completion <= headers[0] or completion - headers[0] - 1 != len(self.samples):
            raise ValueError("Original capture rows do not close with parsed samples")
        for i, line in enumerate(self.lines):
            if not headers[0] < i < completion and re.match(r"\s*[+-]?[0-9].*,", line):
                raise ValueError("CSV outside capture window")
        before = self.lines[:self.start_index]
        initial = max(i for i, s in enumerate(before) if s.startswith("DIAGv1 "))
        metadata = [(i, s) for i, s in enumerate(self.lines) if s.startswith("WEAR_CONFIG ")]
        if ([s for _, s in metadata] != list(WEAR_METADATA) or
                any(not initial < i < self.start_index for i, _ in metadata)):
            raise ValueError("Verified wear protocol metadata is missing or stale")
        sync = [(i, s) for i, s in enumerate(self.lines) if s.startswith("WEAR_SYNC ")]
        if (len(sync) != 1 or not initial < sync[0][0] < self.start_index or
                re.fullmatch(r"WEAR_SYNC discarded=[0-5]", sync[0][1]) is None):
            raise ValueError("Verified bounded wear synchronization is required")
        count = len(self.samples) // 2
        if self.done != (count, count): raise ValueError("PASS counts do not close with CSV")
        diags = [(i, fields(s, "DIAGv1 ")) for i, s in enumerate(self.lines) if s.startswith("DIAGv1 ")]
        i, info = diags[-1]
        if (i <= completion or info.get("run") != self.run or info.get("failure") != "none" or
                info.get("terminal") != "stream_complete"):
            raise ValueError("Final diagnostic run/termination mismatch")
        captures = [fields(s, "DIAG capture ") for s in self.lines[i:] if s.startswith("DIAG capture ")]
        if len(captures) != 1: raise ValueError("Missing final capture diagnostic")
        capture = captures[0]
        expected = {"led": "4", "duration_ms": str(self.settings.seconds * 1000),
                    "count1": str(count), "count2": str(count), "tx_accepted": str(len(self.samples))}
        if any(capture.get(k) != v for k, v in expected.items()):
            raise ValueError("Final capture diagnostic counts/settings mismatch")
        elapsed = capture.get("elapsed_ms", "")
        if not elapsed.isdecimal() or int(elapsed) < max(self.settings.seconds * 1000, self.last_elapsed):
            raise ValueError("Capture deadline did not complete")
        powers = [(i, s) for i, s in enumerate(self.lines) if s.startswith("power tca=")]
        if not powers or powers[-1][0] <= completion:
            raise ValueError("Missing post-capture OFF status")
        require_status(self.lines[completion + 1:], False)
        frames = len(self.samples) // 6
        return {"run_id": int(self.run), "frames": frames, "csv_rows": len(self.samples),
                "nominal_frames": self.settings.seconds * 25,
                "sample_count_acceptance_pass": abs(frames - self.settings.seconds * 25) <= 1,
                "timestamp_semantics": "FIFO read elapsed; not conversion time"}


class EvidenceWriter:
    def __init__(self, folder, settings, simulated=False):
        folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
        self.prefix = folder / (("SIMULATED-" if simulated else "") +
                               datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8])
        self.settings, self.simulated = settings, simulated
        self._raw = self.prefix.with_suffix(".raw.bin").open("xb")
        self._log = self.prefix.with_suffix(".device.log").open("x", encoding="ascii", newline="\n")
        self._csv = self.prefix.with_suffix(".csv").open("x", encoding="ascii", newline="")
        self.csv = csv.writer(self._csv)
        self.csv.writerow(("frame_index", "elapsed_ms", "led", "wavelength_nm", "tag", "ppg", "value"))

    def raw(self, data): self._raw.write(data)
    def line(self, line): self._log.write(line + "\n")
    def sample(self, sample):
        self.csv.writerow((sample.frame_index, sample.elapsed_ms, sample.led, sample.wavelength_nm,
                           f"0x{sample.tag:02X}", sample.ppg, sample.value))

    def finish(self, report):
        for file in (self._raw, self._log, self._csv): file.flush(); file.close()
        raw_lines = [s.rstrip(b"\r") for s in self.prefix.with_suffix(".raw.bin").read_bytes().split(b"\n") if s]
        log_lines = self.prefix.with_suffix(".device.log").read_bytes().splitlines()
        report = dict(report, raw_log_match=raw_lines == log_lines,
                      simulated=self.simulated, mode=self.settings.mode,
                      seconds=self.settings.seconds, acquisition="experimental raw; no clinical interpretation",
                      wavelength_mapping="user provided: LED1=660nm LED2=770nm LED3=850nm; not spectrally verified",
                      led_current=("PA0 / pilot0; LED-off" if self.settings.mode == "dark" else
                                   "PA8 / nominal31mA range; physical current not measured"),
                      offset_counts=8192 if self.settings.mode == "dark" else 0,
                      timestamp_semantics="firmware FIFO-read elapsed, not exact conversion time")
        if not report["raw_log_match"]: report["complete"] = False
        self.prefix.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return report
