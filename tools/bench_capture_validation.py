"""Strict, hardware-free validation for the explicit three-slot bench protocol.

Never rewrites raw ADC values or impersonates the legacy wear protocol. Current
units below are code-equivalent estimates, not measured or isolated PD current.
"""

import csv
import re
import statistics


HEADER = "elapsed_ms,led,wavelength_nm,tag,ppg,value"
PROFILES = ("base", "offset", "pd2low")
CYCLE = ((1, 660, 0x01, 1), (1, 660, 0x07, 2), (2, 770, 0x02, 1),
         (2, 770, 0x08, 2), (3, 850, 0x03, 1), (3, 850, 0x09, 2))
BASE_REGISTERS = {
    0x02: 0x2A, 0x03: 0, 0x09: 0x10, 0x0A: 0, 0x0D: 4, 0x10: 0,
    0x11: 0x2B, 0x12: 0, 0x13: 0xC0, 0x15: 0x11, 0x20: 0x21, 0x21: 3,
    0x22: 0, 0x23: 8, 0x24: 8, 0x25: 8, 0x26: 0, 0x27: 0,
    0x28: 0, 0x29: 0, 0x2A: 0x15, 0x2B: 0,
}


def fields(line, prefix):
    result = {}
    for token in line[len(prefix):].split():
        key, sep, value = token.partition("=")
        if not sep or not value or key in result:
            raise ValueError("Malformed or duplicate field in " + prefix.strip())
        result[key] = value
    return result


def unsigned(mapping, key):
    value = mapping.get(key, "")
    if re.fullmatch(r"[0-9]+", value) is None:
        raise ValueError("Missing or invalid unsigned field: " + key)
    return int(value)


def hexbyte(value):
    if re.fullmatch(r"0x[0-9A-Fa-f]{2}", value) is None:
        raise ValueError("Missing or invalid hexadecimal byte")
    return int(value, 16)


def capture_settings(profile, seconds):
    if profile not in PROFILES:
        raise ValueError("Bench profile must be base, offset, or pd2low")
    if type(seconds) is not int or seconds not in (2, 60):
        raise ValueError("Host bench windows must be exactly 2 or 60 seconds")
    return {"profile": profile, "seconds": seconds, "command": f"bench {profile} {seconds}",
            "offset_counts": 0 if profile == "base" else 8192,
            "pd1_range_nA": 16384, "pd2_range_nA": 4096 if profile == "pd2low" else 16384,
            "nominal_led_range_mA": 62, "led_pa": 8, "nominal_led_peak_mA": 1.95,
            "physical_led_current_measured": False, "alc": "on", "sps": 25,
            "timestamp_semantics": "FIFO read elapsed; not conversion time"}


def expected_registers(profile):
    if profile not in PROFILES:
        raise ValueError("Unknown bench profile")
    expected = dict(BASE_REGISTERS)
    expected[0x11] = {"base": 0x2B, "offset": 0x6B, "pd2low": 0x4B}[profile]
    return expected


def _samples(lines, start, end):
    rows = []
    previous_elapsed = -1
    for line in lines[start + 1:end]:
        try:
            columns = next(csv.reader([line], strict=True))
        except csv.Error as exc:
            raise ValueError("Malformed original CSV") from exc
        if len(columns) != 6 or any(re.fullmatch(r"[0-9]+", columns[i]) is None
                                    for i in (0, 1, 2, 4, 5)):
            raise ValueError("Each original CSV row must have six valid columns")
        elapsed, led, nm, pd, value = (int(columns[i]) for i in (0, 1, 2, 4, 5))
        tag = hexbyte(columns[3])
        if (led, nm, tag, pd) != CYCLE[len(rows) % 6]:
            raise ValueError("CSV must retain six-word LED/PD/tag order")
        if value > 524287 or elapsed < previous_elapsed:
            raise ValueError("CSV ADC range or elapsed order violation")
        previous_elapsed = elapsed
        rows.append((elapsed, led, pd, value))
    if not rows or len(rows) % 6:
        raise ValueError("Nonempty complete six-word frames are required")
    return rows


def _statistics(rows, settings):
    result = {}
    offset = settings["offset_counts"]
    for led in (1, 2, 3):
        for pd in (1, 2):
            values = [value for _, row_led, row_pd, value in rows if (row_led, row_pd) == (led, pd)]
            scale = 7.8125 if pd == 2 and settings["profile"] == "pd2low" else 31.25
            mean, low, high = statistics.mean(values), min(values), max(values)
            sd = statistics.stdev(values) if len(values) > 1 else 0.0
            result[f"led{led}_pd{pd}"] = {
                "count": len(values), "raw_mean": mean, "raw_min": low, "raw_max": high,
                "raw_range_counts": high - low, "sd_counts": sd,
                "corrected_mean_counts": mean - offset, "corrected_min_counts": low - offset,
                "corrected_max_counts": high - offset, "corrected_range_counts": high - low,
                "corrected_sd_counts": sd, "zero": values.count(0), "full": values.count(524287),
                "pA_per_code": scale, "equivalent_raw_mean_pA": mean * scale,
                "equivalent_raw_min_pA": low * scale, "equivalent_raw_max_pA": high * scale,
                "equivalent_corrected_mean_pA": (mean - offset) * scale,
                "equivalent_corrected_min_pA": (low - offset) * scale,
                "equivalent_corrected_max_pA": (high - offset) * scale,
                "equivalent_sd_pA": sd * scale,
            }
    return result


def summarize_bench_capture(device_lines, profile, seconds):
    """Describe intact original rows even when analog/termination gates reject.

    This deliberately does not qualify the acquisition. Malformed, missing, or
    partial frame data are not filtered into a seemingly complete analysis.
    """
    settings = capture_settings(profile, seconds)
    lines = list(device_lines)
    headers = [i for i, line in enumerate(lines) if line == HEADER]
    endings = [i for i, line in enumerate(lines) if re.match(r"(?:PASS|WARN|FAIL) capture\b", line)]
    if len(headers) != 1 or len(endings) != 1 or endings[0] <= headers[0]:
        raise ValueError("Complete original row window is required for analysis")
    return _statistics(_samples(lines, headers[0], endings[0]), settings)


def _status_blocks(lines, end, run, afe_run, count, row_count, seconds):
    starts = [i for i, line in enumerate(lines) if i > end and line.startswith("status=")]
    if not starts or any(line.startswith(("DIAGv1 ", "DIAG capture ", "AFE_STATUS "))
                         for line in lines[end + 1:starts[0]]):
        raise ValueError("Fresh post-completion status evidence is required")
    captures, summaries = [], []
    required_power = {"3V3D": "OFF", "5V": "OFF", "off_verified": "yes", "fault_latched": "no"}
    for number, start in enumerate(starts):
        stop = starts[number + 1] if number + 1 < len(starts) else len(lines)
        block = lines[start:stop]
        if "workflow=idle" not in block[0].split():
            raise ValueError("Every post-capture status must be idle")
        powers = [fields(line, "power ") for line in block if line.startswith("power ")]
        if not powers or any(power.get(key) != value for power in powers for key, value in required_power.items()):
            raise ValueError("Every post-capture status must verify OFF without FAULT")
        diags = [fields(line, "DIAGv1 ") for line in block if line.startswith("DIAGv1 ")]
        if (len(diags) != 1 or unsigned(diags[0], "run") != run or diags[0].get("failure") != "none" or
                diags[0].get("terminal") != "stream_complete"):
            raise ValueError("Every post-capture DIAG must preserve the same healthy stream_complete run")
        sources = [fields(line, "DIAG source ") for line in block if line.startswith("DIAG source ")]
        if (len(sources) != 1 or any(sources[0].get(key) != value for key, value in
                                   {"kind": "stream_complete", "site": "pollStream", "cmd": "bench"}.items())):
            raise ValueError("Post-capture DIAG source must preserve the bench completion snapshot")
        unsigned(sources[0], "at_ms")
        capture = [fields(line, "DIAG capture ") for line in block if line.startswith("DIAG capture ")]
        if len(capture) != 1:
            raise ValueError("Exactly one capture snapshot per fresh status is required")
        capture = capture[0]
        for key, value in {"led": 4, "duration_ms": seconds * 1000, "count1": count,
                           "count2": count, "tx_accepted": row_count}.items():
            if unsigned(capture, key) != value:
                raise ValueError("Post-capture DIAG does not close with original CSV: " + key)
        if captures and capture != captures[0]:
            raise ValueError("Frozen capture diagnostic changed during cleanup")
        captures.append(capture)
        # Firmware emits this cached pair before DIAG, within the same status.
        pair = [fields(line, "AFE_STATUS ") for line in block if line.startswith("AFE_STATUS ")]
        if len(pair) != 2 or any(unsigned(info, "run") != afe_run for info in pair):
            raise ValueError("Fresh same-bench-run final AFE summary is required")
        analog, alarms = pair
        if (set(analog) != {"run", "final", "polls", "status1_or", "status2_or", "alarm_mask"} or
                set(alarms) != {"run", "alc_ovf", "led_comp", "vdd_oor"} or
                analog["final"] != "1" or unsigned(analog, "polls") == 0 or
                hexbyte(analog["status1_or"]) & 0x2A or hexbyte(analog["alarm_mask"]) != 0 or
                any(unsigned(alarms, key) for key in ("alc_ovf", "led_comp", "vdd_oor"))):
            raise ValueError("Final AFE summary is incomplete or reports analog alarms")
        hexbyte(analog["status2_or"])
        if summaries and pair != summaries[0]:
            raise ValueError("Final cached AFE summaries changed during OFF cleanup")
        summaries.append(pair)
    return captures[0], summaries[0][0], summaries[0][1]


def validate_bench_capture(device_lines, profile, seconds, *, tail, off_verified):
    """Require fresh metadata, actual readbacks, row/count closure and analog OFF.

    At most one whole frame of endpoint count difference is accepted. Terminal
    elapsed may exceed the requested window by at most 250ms for poll/drain
    latency; this is not a claim of sensor-clock accuracy. Full scale always
    blocks progression. Base-profile zero codes alone permit only the planned
    fixed-current offset comparison, never a qualified signal claim. This
    exception still requires firmware PASS/zero issues; rail WARN is rejected.
    """
    settings = capture_settings(profile, seconds)
    if tail or not off_verified:
        raise ValueError("Zero raw-line tail and freshly verified OFF are required")
    if isinstance(device_lines, (str, bytes)):
        raise ValueError("Individual device text lines are required")
    lines = list(device_lines)
    if any(not isinstance(line, str) or "\n" in line.rstrip("\r\n") or
           "\r" in line.rstrip("\r\n") for line in lines):
        raise ValueError("One ASCII text line per element is required")
    lines = [line.rstrip("\r\n") for line in lines]
    headers = [i for i, line in enumerate(lines) if line == HEADER]
    completions = [i for i, line in enumerate(lines) if re.match(r"(?:PASS|WARN|FAIL) capture\b", line)]
    if len(headers) != 1 or len(completions) != 1 or completions[0] <= headers[0]:
        raise ValueError("Exactly one capture header and subsequent completion are required")
    start, end = headers[0], completions[0]
    done = re.fullmatch(r"PASS capture count1=([0-9]+) count2=([0-9]+) issues=0x0000", lines[end])
    if done is None:
        raise ValueError("Bench capture must finish PASS with zero issues")
    rows = _samples(lines, start, end)
    for i, line in enumerate(lines):
        if start <= i < end:
            continue
        if line.startswith("elapsed_ms,") or re.match(r"\s*[+-]?[0-9].*,", line):
            raise ValueError("CSV/header outside the original capture window")

    diags = [(i, fields(line, "DIAGv1 ")) for i, line in enumerate(lines) if line.startswith("DIAGv1 ")]
    before = [(i, info) for i, info in diags if i < start]
    if not before:
        raise ValueError("Fresh pre-capture DIAG is required")
    initial_index, initial = before[-1]
    run = unsigned(initial, "run")
    if not run or initial.get("failure") != "none" or initial.get("terminal") != "none":
        raise ValueError("Bench must start in a fresh healthy diagnostic run")
    metadata = [(i, fields(line, "BENCH_CONFIG ")) for i, line in enumerate(lines)
                if line.startswith("BENCH_CONFIG ")]
    if len(metadata) != 3 or any(not initial_index < i < start for i, _ in metadata):
        raise ValueError("Exactly three fresh BENCH_CONFIG lines are required")
    afe_run = unsigned(metadata[0][1], "run")
    expected = [
        {"protocol": "1", "run": str(afe_run), "profile": profile, "leds": "1,2,3", "pa": "8", "range_mA": "62"},
        {"pd1_range_nA": "16384", "pd2_range_nA": str(settings["pd2_range_nA"]),
         "offset_counts": str(settings["offset_counts"]), "alc": "on"},
        {"sps": "25", "ppg": "2", "slots": "3", "tint_us": "117.3", "tags": "01,07,02,08,03,09"},
    ]
    if not afe_run or [info for _, info in metadata] != expected:
        raise ValueError("BENCH_CONFIG does not match the requested profile")
    registers = {}
    for i, line in enumerate(lines):
        if not line.startswith("BENCH_REG "):
            continue
        info = fields(line, "BENCH_REG ")
        if set(info) != {"addr", "value"} or not metadata[-1][0] < i < start:
            raise ValueError("Fresh actual bench register readbacks are required")
        address, value = hexbyte(info["addr"]), hexbyte(info["value"])
        if address in registers:
            raise ValueError("Duplicate bench register readback")
        registers[address] = value
    if registers != expected_registers(profile):
        raise ValueError("Actual bench register readbacks are missing or mismatched")
    sync = [(i, line) for i, line in enumerate(lines) if line.startswith("WEAR_SYNC ")]
    if (len(sync) != 1 or not metadata[-1][0] < sync[0][0] < start or
            re.fullmatch(r"WEAR_SYNC discarded=[0-5]", sync[0][1]) is None):
        raise ValueError("Fresh bounded frame synchronization is required")

    frames = len(rows) // 6
    count = frames * 3
    if (int(done[1]), int(done[2])) != (count, count):
        raise ValueError("PASS counts do not close with every original CSV row")
    capture, analog, alarms = _status_blocks(lines, end, run, afe_run, count, len(rows), seconds)
    elapsed = unsigned(capture, "elapsed_ms")
    if (not seconds * 1000 <= elapsed <= seconds * 1000 + 250 or rows[-1][0] > elapsed or
            rows[0][0] > 100 or rows[-1][0] < seconds * 1000 - 100):
        raise ValueError("Capture deadline/timestamps do not match the bounded window")
    if abs(frames - seconds * 25) > 1:
        raise ValueError("Frame count exceeds the declared +/-1 endpoint policy")
    channels = _statistics(rows, settings)
    zero = any(info["zero"] for info in channels.values())
    full = any(info["full"] for info in channels.values())
    clipped = zero or full
    # Offset A/B characterizes base zero-censoring without changing LED current.
    baseline_warning = profile == "base" and zero and not full
    progression = not full and (not zero or baseline_warning)
    return {"run_id": run, "afe_run_id": afe_run, "frames": frames, "csv_rows": len(rows),
            "actual_count1": count, "actual_count2": count, "nominal_frames": seconds * 25,
            "delta_frames": frames - seconds * 25, "sample_count_acceptance_pass": True,
            "terminal_elapsed_ms": elapsed, "afe": dict(analog, **alarms),
            "registers": {f"0x{addr:02X}": f"0x{value:02X}" for addr, value in registers.items()},
            "channels": channels, "clipping_detected": clipped, "progression_allowed": progression,
            "quality_qualified": not clipped, "baseline_zero_diagnostic_warning": baseline_warning,
            "progression_scope": ("fixed_current_offset_comparison_only" if baseline_warning else
                                  "manual_next_step" if progression else "blocked"),
            "quality_warning": ("Base zero codes are an unqualified diagnostic baseline; only the planned "
                                "bounded fixed-current offset comparison may follow" if baseline_warning else None),
            "physical_current_measured": False,
            "analysis_units": "Signed offset subtraction; code-equivalent pA inferred, not measured or isolated PD current",
            "timestamp_semantics": settings["timestamp_semantics"]}
