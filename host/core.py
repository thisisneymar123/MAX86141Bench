"""Pure raw-data protocol and evidence handling; no serial or GUI imports."""

import csv
from dataclasses import asdict, dataclass, replace
from datetime import datetime
import json
import math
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
class AcquisitionParameters:
    led_range_ma: int = 62
    pa: tuple = (8, 8, 8)
    adc1: int = 2
    adc2: int = 2
    tint: int = 3
    add_offset: bool = False

    def __post_init__(self):
        if type(self.led_range_ma) is not int or self.led_range_ma not in (31, 62):
            raise ValueError("LED range must be 31 or 62 mA")
        if (type(self.pa) is not tuple or len(self.pa) != 3 or
                any(type(value) is not int or not 0 <= value <= 8 for value in self.pa)):
            raise ValueError("Three immutable LED PA integers from 0 to 8 are required")
        if any(type(value) is not int or not 0 <= value <= 3 for value in (self.adc1, self.adc2, self.tint)):
            raise ValueError("ADC and integration codes must be integers from 0 to 3")
        if type(self.add_offset) is not bool:
            raise ValueError("Offset must be a boolean")

    @property
    def adc_ranges_na(self):
        return tuple((4096, 8192, 16384, 32768)[code] for code in (self.adc1, self.adc2))

    @property
    def integration_time_us(self):
        return (14.8, 29.4, 58.7, 117.3)[self.tint]

    @property
    def nominal_led_currents_ma(self):
        return tuple(self.led_range_ma * value / 255 for value in self.pa)

    @property
    def offset_counts(self):
        return 8192 if self.add_offset else 0


SAMPLE_RATE_MILLIHZ = (24995, 50027, 84021, 99902, 199805, 399610,
                      24995, 50027, 84021, 99902, 8000, 16000, 32000, 64000,
                      128000, 256000, 512000, 1024000, 2048000, 4096000)
NOMINAL_SPS = (25, 50, 84, 100, 200, 400, 25, 50, 84, 100,
               8, 16, 32, 64, 128, 256, 512, 1024, 2048, 4096)
BURST_RATES = (8, 32, 84, 256)
SINGLE_MAXIMUM_SPS = ((4096, 2048, 2048, 1024), (2048, 1024, 1024, 512),
                      (1024, 1024, 512, 512), (1024, 512, 512, 400),
                      (512, 512, 512, 256), (512, 512, 400, 256))
DUAL_MAXIMUM_SPS = ((100, 100, 100, 100), (100, 84, 84, 84), (50, 50, 50, 50),
                   (25, 25, 25, 25), (25, 25, 25, 25), (25, 25, 25, 25))
BURST_MAXIMUM_AVERAGE = ((1, -1, -1, -1), (2, 0, -1, -1), (3, 1, -1, -1), (3, 1, -1, -1),
                         (4, 2, 0, -1), (5, 3, 1, -1), (1, -1, -1, -1), (2, 0, -1, -1),
                         (3, 1, -1, -1), (3, 1, -1, -1), (-1, -1, -1, -1), (0, -1, -1, -1),
                         (1, -1, -1, -1), (2, 0, -1, -1), (3, 1, 0, -1), (4, 2, 1, -1),
                         (5, 3, 2, -1), (6, 4, 3, 0), (7, 5, 4, 1), (7, 6, 5, 2))


@dataclass(frozen=True)
class FullAcquisitionParameters:
    led_ranges_ma: tuple = (62, 62, 62)
    pa: tuple = (8, 8, 8)
    adc1: int = 2
    adc2: int = 2
    tint: int = 3
    sample_rate_code: int = 0
    average_code: int = 0
    settle_code: int = 3
    pd1_bias: int = 1
    pd2_bias: int = 1
    alc_disabled: bool = False
    add_offset: bool = False
    filter_fdm: bool = False
    low_power: bool = True
    burst_enabled: bool = False
    burst_rate_code: int = 0

    def __post_init__(self):
        if (type(self.led_ranges_ma) is not tuple or len(self.led_ranges_ma) != 3 or
                any(type(v) is not int or v not in (31, 62, 93, 124) for v in self.led_ranges_ma)):
            raise ValueError("Three immutable LED ranges from 31/62/93/124 mA are required")
        if (type(self.pa) is not tuple or len(self.pa) != 3 or
                any(type(v) is not int or not 0 <= v <= 255 for v in self.pa)):
            raise ValueError("Three immutable LED PA integers from 0 to 255 are required")
        for name, maximum in (("adc1", 3), ("adc2", 3), ("tint", 3), ("sample_rate_code", 19),
                              ("average_code", 7), ("settle_code", 3), ("burst_rate_code", 3)):
            value = getattr(self, name)
            if type(value) is not int or not 0 <= value <= maximum:
                raise ValueError(f"{name} must be an integer from 0 to {maximum}")
        for name in ("pd1_bias", "pd2_bias"):
            if type(getattr(self, name)) is not int or getattr(self, name) not in (1, 5, 6, 7):
                raise ValueError(f"{name} must be one of 1/5/6/7")
        for name in ("alc_disabled", "add_offset", "filter_fdm", "low_power", "burst_enabled"):
            if type(getattr(self, name)) is not bool: raise ValueError(name + " must be a boolean")

    def to_hex(self):
        flags = (int(self.alc_disabled) | int(self.add_offset) << 1 | int(self.filter_fdm) << 2 |
                 int(self.low_power) << 3 | int(self.burst_enabled) << 4)
        return bytes((*(v // 31 - 1 for v in self.led_ranges_ma), *self.pa, self.adc1, self.adc2,
                      self.tint, self.sample_rate_code, self.average_code, self.settle_code,
                      self.pd1_bias, self.pd2_bias, flags, self.burst_rate_code)).hex().upper()

    @property
    def output_rate_ratio(self):
        return ((BURST_RATES[self.burst_rate_code], 1) if self.burst_enabled else
                (SAMPLE_RATE_MILLIHZ[self.sample_rate_code], 1000 * (1 << self.average_code)))

    @property
    def output_rate_hz(self):
        num, den = self.output_rate_ratio
        return num / den

    @property
    def adc_ranges_na(self):
        return tuple((4096, 8192, 16384, 32768)[code] for code in (self.adc1, self.adc2))

    @property
    def integration_time_us(self): return (14.8, 29.4, 58.7, 117.3)[self.tint]

    @property
    def nominal_led_currents_ma(self):
        return tuple(r * value / 255 for r, value in zip(self.led_ranges_ma, self.pa))

    @property
    def offset_counts(self):
        return (4096 if 6 <= self.sample_rate_code <= 9 else 8192) if self.add_offset else 0

    def validate_for_mode(self, mode):
        if mode not in ("wear", "dark", "led1", "led2", "led3"): raise ValueError("Unknown capture mode")
        exposures = 3 if mode == "wear" else 1
        table = DUAL_MAXIMUM_SPS if 6 <= self.sample_rate_code <= 9 else SINGLE_MAXIMUM_SPS
        if NOMINAL_SPS[self.sample_rate_code] > table[exposures - 1][self.tint]:
            raise ValueError("Unsupported sample rate / exposure count / integration time")
        if self.low_power and NOMINAL_SPS[self.sample_rate_code] > 128:
            raise ValueError("Low-power mode requires core sample rate <=128 SPS")
        if (self.burst_enabled and self.average_code >
                BURST_MAXIMUM_AVERAGE[self.sample_rate_code][self.burst_rate_code]):
            raise ValueError("Unsupported burst rate / core sample rate / averaging combination")
        num, den = self.output_rate_ratio
        if num * exposures * 2 > 2048 * den:
            raise ValueError("USB text budget is 2048 rows/s; reduce output rate or increase averaging")


@dataclass(frozen=True)
class Settings:
    mode: str = "wear"
    seconds: int = 10
    parameters: AcquisitionParameters | FullAcquisitionParameters | None = None

    def __post_init__(self):
        if self.mode not in ("wear", "dark", "led1", "led2", "led3"):
            raise ValueError("Unknown capture mode")
        if type(self.seconds) is not int or not 1 <= self.seconds <= 60:
            raise ValueError("Duration must be 1..60 seconds")
        if self.parameters is not None and type(self.parameters) not in (AcquisitionParameters, FullAcquisitionParameters):
            raise ValueError("Capture parameters must be an immutable AcquisitionParameters snapshot")
        if type(self.parameters) is FullAcquisitionParameters: self.parameters.validate_for_mode(self.mode)

    @property
    def led(self):
        return 4 if self.mode == "wear" else 0 if self.mode == "dark" else int(self.mode[-1])

    @property
    def command(self):
        if self.is_full: return f"acq2 {self.led} {self.seconds} {self.parameters.to_hex()}"
        if self.parameters is not None:
            p = self.parameters
            values = (self.led, self.seconds, p.led_range_ma, *p.pa, p.adc1, p.adc2, p.tint, int(p.add_offset))
            return "acq " + " ".join(map(str, values))
        if self.mode == "wear": return f"wear {self.seconds}"
        if self.mode == "dark": return f"dark {self.seconds}"
        return f"stream {self.led} {self.seconds}"

    @property
    def applied_parameters(self):
        if self.parameters is None: return None
        return replace(self.parameters,
                       pa=tuple(value if self.led == 4 or self.led == led else 0
                                for led, value in enumerate(self.parameters.pa, 1)),
                       add_offset=self.mode == "dark" or self.parameters.add_offset)

    @property
    def expected_metadata(self):
        p = self.applied_parameters
        if p is None: return ()
        if self.is_full:
            num, den = p.output_rate_ratio
            return (f"FULL_CONFIG protocol=2 mode={self.led}", f"FULL_CONFIG data={p.to_hex()}",
                    f"FULL_CONFIG rate_num={num} rate_den={den} offset={p.offset_counts}",
                    "FULL_CONFIG verified=yes")
        return (f"ACQ_CONFIG protocol=1 mode={self.led} sps=25 avg=1 slots={3 if self.led == 4 else 1}",
                f"ACQ_CONFIG range_mA={p.led_range_ma} pa={','.join(map(str, p.pa))} adc={p.adc1},{p.adc2} tint={p.tint}",
                f"ACQ_CONFIG alc=on offset_counts={p.offset_counts} verified=yes")

    @property
    def expected_registers(self):
        p = self.applied_parameters
        if p is None: return {}
        registers = {0x02: 0x2A, 0x03: 0, 0x09: 0x10, 0x0A: 0, 0x0D: 4, 0x10: 0,
                0x11: (0x40 if p.add_offset else 0) | p.adc2 << 4 | p.adc1 << 2 | p.tint,
                0x12: 0, 0x13: 0xC0, 0x15: 0x11,
                0x20: 0x21 if self.led == 4 else self.led or 1, 0x21: 3 if self.led == 4 else 0,
                0x22: 0, 0x23: p.pa[0], 0x24: p.pa[1], 0x25: p.pa[2], 0x26: 0,
                0x27: 0, 0x28: 0, 0x29: 0, 0x2A: 0, 0x2B: 0}
        if self.is_full:
            registers.update({0x0D: 4 if p.low_power else 0,
                              0x11: registers[0x11] | (0x80 if p.alc_disabled else 0),
                              0x12: p.sample_rate_code << 3 | p.average_code,
                              0x13: p.settle_code << 6 | (0x20 if p.filter_fdm else 0) |
                                    p.burst_rate_code << 1 | int(p.burst_enabled),
                              0x15: p.pd2_bias << 4 | p.pd1_bias,
                              0x2A: sum((r // 31 - 1) << (2 * i) for i, r in enumerate(p.led_ranges_ma))})
        else: registers[0x2A] = 0x15 if p.led_range_ma == 62 else 0
        return registers

    @property
    def is_full(self): return type(self.parameters) is FullAcquisitionParameters

    @property
    def output_rate_ratio(self): return self.parameters.output_rate_ratio if self.is_full else (25, 1)

    @property
    def output_rate_hz(self):
        num, den = self.output_rate_ratio
        return num / den

    @property
    def sync_timeout_ms(self):
        num, den = self.output_rate_ratio
        return max(100, (2000 * den + num - 1) // num + 100) if self.is_full else 100

    @property
    def startup_allowance_seconds(self): return self.sync_timeout_ms / 1000 if self.is_full else 0

    @property
    def endpoint_completion_grace_ms(self):
        if not self.is_full: return 0
        rate = NOMINAL_SPS[self.parameters.sample_rate_code]
        return (1000 + rate - 1) // rate + 20

    @property
    def terminal_diagnostic_allowance_ms(self): return 100 if self.is_full else 0

    @property
    def endpoint_policy(self):
        return ("no_new_frame_at_deadline_finish_existing_frame_with_bounded_tail" if self.is_full else
                "legacy_deadline_drain")

    @property
    def sample_count_bounds(self):
        expected = self.seconds * self.output_rate_hz
        return ((max(1, math.floor(expected * 0.98) - 1), math.ceil(expected * 1.02) + 1) if self.is_full else
                (self.seconds * 25 - 1, self.seconds * 25 + 1))

    @property
    def count_policy(self): return "nominal_internal_clock_2pct_plus_1_frame" if self.is_full else "nominal_25fps_plus_minus_1_frame"


def is_die_temperature(line):
    return line == "DIE_TEMP" or line.startswith(("DIE_TEMP ", "DIE_TEMP\t"))


def parse_die_temperature(line, duration_ms):
    match = re.fullmatch(r"DIE_TEMP elapsed_ms=(0|[1-9][0-9]{0,4}) c16=(0|-?[1-9][0-9]{0,3})", line)
    if match is None or int(match[1]) > duration_ms:
        return None
    c16 = int(match[2])
    return c16 if -2048 <= c16 <= 2047 else None


def decode_device_line(raw, allow_temperature):
    line = raw.decode("ascii", errors="surrogateescape" if allow_temperature else "strict")
    if allow_temperature and is_die_temperature(line):
        return line  # Preserve malformed optional telemetry without admitting it as a sample.
    if not line.isascii(): raw.decode("ascii", errors="strict")
    if "\r" in line: raise ValueError("Unexpected carriage return")
    return line


class LineDecoder:
    def __init__(self):
        self.tail = b""
        self.allow_temperature = False

    def feed(self, data):
        self.tail += data
        lines = []
        while b"\n" in self.tail:
            raw, self.tail = self.tail.split(b"\n", 1)
            if len(raw) > 4096: raise ValueError("Oversized device line")
            line = decode_device_line(raw.rstrip(b"\r"), self.allow_temperature)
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


class DeviceCaptureFailure(ValueError):
    def __init__(self, line):
        self.device_line = line
        super().__init__("Device aborted capture: " + line)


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
        if self.settings.is_full and is_die_temperature(line):
            return None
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
        if line.startswith(("FAIL ", "CANCEL ")):
            raise DeviceCaptureFailure(line)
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
        if self.settings.is_full:
            duration = self.settings.seconds * 1000
            if not len(self.samples) % cycle_size and elapsed >= duration:
                raise ValueError("Full acquisition started a new frame at or after its deadline")
            if elapsed > duration + self.settings.endpoint_completion_grace_ms:
                raise ValueError("Full acquisition row exceeds the bounded existing-frame tail")
        if value > 524287 or elapsed < self.last_elapsed:
            raise ValueError("ADC range or elapsed order violation")
        self.last_elapsed = elapsed
        sample = Sample(len(self.samples) // cycle_size, elapsed, led, nm, tag, channel, value)
        self.samples.append(sample)
        return sample

    def validate(self, *, tail, off_verified):
        if tail or not off_verified: raise ValueError("Complete tail and verified OFF are required")
        if self.settings.parameters is not None:
            return self._validate_acquisition()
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

    def _validate_acquisition(self):
        # Reparse cleanup-appended lines too, closing the original row window
        # independently of the worker's live parsing state.
        replay = CaptureSession(self.settings)
        for line in self.lines: replay.consume(line)
        if (replay.samples != self.samples or replay.done != self.done or
                not self.done or not self.samples):
            raise ValueError("Original CSV and parsed samples do not close")
        header = replay.start_index
        completions = [i for i, line in enumerate(self.lines) if re.match(r"(?:PASS|WARN|FAIL) capture\b", line)]
        if len(completions) != 1: raise ValueError("Exactly one completion is required")
        completion = completions[0]
        if completion - header - 1 != len(self.samples):
            raise ValueError("Original CSV row window does not close")
        for index, line in enumerate(self.lines):
            if not header < index < completion and re.match(r"\s*[+-]?[0-9].*,", line):
                raise ValueError("CSV outside the original capture window")
        initial = max(i for i, line in enumerate(self.lines[:header]) if line.startswith("DIAGv1 "))
        config_prefix, register_prefix = (("FULL_CONFIG", "FULL_REG") if self.settings.is_full else
                                           ("ACQ_CONFIG", "ACQ_REG"))
        metadata = [(i, line) for i, line in enumerate(self.lines) if line.startswith(config_prefix)]
        if ([line for _, line in metadata] != list(self.settings.expected_metadata) or
                any(not initial < i < header for i, _ in metadata)):
            raise ValueError("Exact fresh applied configuration lines are required")
        incompatible = (("ACQ_CONFIG", "ACQ_REG", "WEAR_SYNC") if self.settings.is_full else
                        ("FULL_CONFIG", "FULL_REG", "FULL_SYNC"))
        if any(line.startswith(("WEAR_CONFIG", "DARK_CONFIG", "BENCH_CONFIG", "BENCH_REG") + incompatible)
               for line in self.lines):
            raise ValueError("Legacy configuration cannot qualify a custom capture")
        registers = [(i, line) for i, line in enumerate(self.lines) if line.startswith(register_prefix)]
        expected = [f"{register_prefix} addr=0x{addr:02X} value=0x{value:02X}"
                    for addr, value in self.settings.expected_registers.items()]
        if ([line for _, line in registers] != expected or
                any(not metadata[-1][0] < i < header for i, _ in registers)):
            raise ValueError("All 22 fresh ordered actual register readbacks must match")
        if any(not line.isascii() or len(line.encode("ascii")) + 1 > 63 for _, line in metadata + registers):
            raise ValueError("Acquisition evidence exceeds the bounded ASCII protocol")
        sync_prefix = "FULL_SYNC" if self.settings.is_full else "WEAR_SYNC"
        sync = [(i, line) for i, line in enumerate(self.lines) if line.startswith(sync_prefix)]
        if self.settings.mode == "wear" or self.settings.is_full:
            maximum = 5 if self.settings.mode == "wear" else 1
            if (len(sync) != 1 or not registers[-1][0] < sync[0][0] < header or
                    re.fullmatch(rf"{sync_prefix} discarded=[0-{maximum}]", sync[0][1]) is None):
                raise ValueError("Fresh bounded wear synchronization is required")
        elif sync:
            raise ValueError("Single-slot capture must not contain wear synchronization")

        def unsigned(info, key):
            if re.fullmatch(r"[0-9]+", info.get(key, "")) is None:
                raise ValueError("Missing or invalid acquisition diagnostic: " + key)
            return int(info[key])

        def hexbyte(value):
            if re.fullmatch(r"0x[0-9A-Fa-f]{2}", value) is None:
                raise ValueError("Invalid AFE status byte")
            return int(value, 16)

        prior_statuses = [i for i, line in enumerate(self.lines[:initial]) if line.startswith("status=")]
        if not prior_statuses: raise ValueError("Fresh powered pre-capture status is required")
        prior_status = self.lines[prior_statuses[-1]:header]
        require_status(prior_status, True)
        prior_afe = [fields(line, "AFE_STATUS ") for line in prior_status
                     if line.startswith("AFE_STATUS ")]
        if (len(prior_afe) != 2 or "final" not in prior_afe[-2] or "alc_ovf" not in prior_afe[-1] or
                unsigned(prior_afe[-2], "run") != unsigned(prior_afe[-1], "run")):
            raise ValueError("Fresh pre-capture AFE run baseline is required")
        # AFE and DIAG counters are independent. configureLed increments AFE
        # exactly once per capture, so a stale cached AFE pair cannot qualify.
        afe_run = unsigned(prior_afe[-2], "run") + 1
        count = len(self.samples) // 2
        if self.done != (count, count):
            raise ValueError("PASS counts do not close with original CSV")
        starts = [i for i, line in enumerate(self.lines) if i > completion and line.startswith("status=")]
        if not starts or any(line.startswith(("DIAGv1 ", "DIAG capture ", "AFE_STATUS "))
                             for line in self.lines[completion + 1:starts[0]]):
            raise ValueError("Fresh post-completion status evidence is required")
        frozen_capture = frozen_afe = None
        for number, start in enumerate(starts):
            stop = starts[number + 1] if number + 1 < len(starts) else len(self.lines)
            block = self.lines[start:stop]
            require_status(block, False)
            powers = [line for line in block if line.startswith("power tca=")]
            for power in powers: require_status([block[0], power], False)
            diags = [fields(line, "DIAGv1 ") for line in block if line.startswith("DIAGv1 ")]
            if (len(diags) != 1 or diags[0].get("run") != self.run or
                    diags[0].get("failure") != "none" or diags[0].get("terminal") != "stream_complete"):
                raise ValueError("Every final DIAG must preserve the same healthy capture run")
            captures = [fields(line, "DIAG capture ") for line in block if line.startswith("DIAG capture ")]
            if len(captures) != 1: raise ValueError("One final capture diagnostic per status is required")
            capture = captures[0]
            expected_capture = {"led": self.settings.led, "duration_ms": self.settings.seconds * 1000,
                                "count1": count, "count2": count, "tx_accepted": len(self.samples)}
            if any(unsigned(capture, key) != value for key, value in expected_capture.items()):
                raise ValueError("Final capture diagnostic counts/settings mismatch")
            elapsed = unsigned(capture, "elapsed_ms")
            if elapsed < max(self.settings.seconds * 1000, self.last_elapsed):
                raise ValueError("Capture deadline did not complete")
            if (self.settings.is_full and elapsed > self.settings.seconds * 1000 +
                    self.settings.endpoint_completion_grace_ms + self.settings.terminal_diagnostic_allowance_ms):
                raise ValueError("Full terminal diagnostic exceeds declared endpoint and cleanup allowances")
            if frozen_capture is not None and capture != frozen_capture:
                raise ValueError("Frozen capture diagnostic changed during cleanup")
            frozen_capture = capture
            afe = [fields(line, "AFE_STATUS ") for line in block if line.startswith("AFE_STATUS ")]
            if len(afe) != 2 or any(unsigned(info, "run") != afe_run for info in afe):
                raise ValueError("Final AFE pair must belong to this fresh acquisition")
            analog, alarms = afe
            if (set(analog) != {"run", "final", "polls", "status1_or", "status2_or", "alarm_mask"} or
                    set(alarms) != {"run", "alc_ovf", "led_comp", "vdd_oor"} or analog["final"] != "1" or
                    unsigned(analog, "polls") == 0 or hexbyte(analog["status1_or"]) & 0x2A or
                    hexbyte(analog["alarm_mask"]) != 0 or
                    any(unsigned(alarms, key) for key in ("alc_ovf", "led_comp", "vdd_oor"))):
                raise ValueError("Final AFE summary is incomplete or reports analog alarms")
            hexbyte(analog["status2_or"])
            if frozen_afe is not None and afe != frozen_afe:
                raise ValueError("Frozen AFE summary changed during cleanup")
            frozen_afe = afe
        cycle_size = 6 if self.settings.mode == "wear" else 2
        frames = len(self.samples) // cycle_size
        low, high = self.settings.sample_count_bounds
        return {"run_id": int(self.run), "afe_run_id": afe_run, "frames": frames,
                "csv_rows": len(self.samples), "actual_count1": count, "actual_count2": count,
                "nominal_frames": self.settings.seconds * self.settings.output_rate_hz,
                "output_rate_ratio": list(self.settings.output_rate_ratio),
                "sample_count_bounds": [low, high], "sample_count_policy": self.settings.count_policy,
                "sample_count_acceptance_pass": low <= frames <= high,
                "endpoint_policy": self.settings.endpoint_policy,
                "endpoint_completion_grace_ms": self.settings.endpoint_completion_grace_ms,
                "terminal_diagnostic_allowance_ms": self.settings.terminal_diagnostic_allowance_ms,
                "terminal_elapsed_ms": int(frozen_capture["elapsed_ms"]),
                "afe": dict(frozen_afe[0], **frozen_afe[1]),
                "verified_configuration": {"metadata": [line for _, line in metadata],
                    "registers": {fields(line, register_prefix + " ")["addr"]: fields(line, register_prefix + " ")["value"]
                                  for _, line in registers}},
                "timestamp_semantics": "FIFO read elapsed; not conversion time"}


class EvidenceWriter:
    def __init__(self, folder, settings, simulated=False):
        folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
        self.prefix = folder / (("SIMULATED-" if simulated else "") +
                               datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8])
        self.settings, self.simulated = settings, simulated
        self._raw = self.prefix.with_suffix(".raw.bin").open("xb")
        self._log = self.prefix.with_suffix(".device.log").open("x", encoding="ascii", errors="surrogateescape", newline="\n")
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
        log_lines = self.prefix.with_suffix(".device.log").read_bytes().split(b"\n")[:-1]
        report = dict(report, raw_log_match=raw_lines == log_lines,
                      simulated=self.simulated, mode=self.settings.mode,
                      seconds=self.settings.seconds, acquisition="experimental raw; no clinical interpretation",
                      wavelength_mapping="user provided: LED1=660nm LED2=770nm LED3=850nm; not spectrally verified",
                      led_current=("PA0 / pilot0; LED-off" if self.settings.mode == "dark" else
                                   "PA8 / nominal31mA range; physical current not measured"),
                      offset_counts=8192 if self.settings.mode == "dark" else 0,
                      timestamp_semantics="firmware FIFO-read elapsed, not exact conversion time")
        if self.settings.parameters is not None:
            requested, applied = self.settings.parameters, self.settings.applied_parameters
            requested_record, applied_record = asdict(requested), asdict(applied)
            requested_record["pa"], applied_record["pa"] = list(requested.pa), list(applied.pa)
            try:
                replay = CaptureSession(self.settings)
                for line in log_lines: replay.consume(decode_device_line(line, self.settings.is_full))
                expected_rows = [["frame_index", "elapsed_ms", "led", "wavelength_nm", "tag", "ppg", "value"]]
                expected_rows += [[str(sample.frame_index), str(sample.elapsed_ms), str(sample.led),
                                   str(sample.wavelength_nm), f"0x{sample.tag:02X}", str(sample.ppg), str(sample.value)]
                                  for sample in replay.samples]
                with self.prefix.with_suffix(".csv").open(encoding="ascii", newline="") as csv_file:
                    csv_log_match = list(csv.reader(csv_file, strict=True)) == expected_rows
            except (ValueError, csv.Error, UnicodeError):
                csv_log_match = False
            verified_configuration = (None if self.simulated else
                                      report.get("validation", {}).get("verified_configuration"))
            report.update(requested_parameters=requested_record,
                          expected_applied_parameters=applied_record,
                          expected_nominal_led_currents_ma=list(applied.nominal_led_currents_ma),
                          expected_pd_ranges_nA=list(applied.adc_ranges_na),
                          expected_tint_us=applied.integration_time_us,
                          expected_offset_counts=applied.offset_counts,
                          applied_parameters=applied_record if verified_configuration else None,
                          verified_configuration=verified_configuration,
                          csv_log_match=csv_log_match,
                          led_current=("Nominal DAC-code estimate; physical LED current not measured"
                                       if verified_configuration else None),
                          nominal_led_currents_ma=list(applied.nominal_led_currents_ma) if verified_configuration else None,
                          pd_ranges_nA=list(applied.adc_ranges_na) if verified_configuration else None,
                          tint_us=applied.integration_time_us if verified_configuration else None,
                          offset_counts=applied.offset_counts if verified_configuration else None,
                          physical_led_current_measured=False)
            if self.settings.is_full:
                requested_record["led_ranges_ma"] = list(requested.led_ranges_ma)
                applied_record["led_ranges_ma"] = list(applied.led_ranges_ma)
                report.update(expected_output_rate_ratio=list(applied.output_rate_ratio),
                              expected_output_rate_hz=applied.output_rate_hz,
                              output_rate_ratio=list(applied.output_rate_ratio) if verified_configuration else None,
                              output_rate_hz=applied.output_rate_hz if verified_configuration else None,
                              sample_count_policy=self.settings.count_policy,
                              sample_count_bounds=list(self.settings.sample_count_bounds),
                              endpoint_policy=self.settings.endpoint_policy,
                              endpoint_completion_grace_ms=self.settings.endpoint_completion_grace_ms,
                              terminal_diagnostic_allowance_ms=self.settings.terminal_diagnostic_allowance_ms,
                              usb_text_row_budget_per_second=2048)
            if not csv_log_match or not verified_configuration: report["complete"] = False
        if not report["raw_log_match"]: report["complete"] = False
        self.prefix.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return report
