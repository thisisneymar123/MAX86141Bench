"""Pure offline validation of one diagnostic stream session.

Success establishes line/count/termination integrity, not precise clock rate,
optical, or board qualification. Raw-byte/log equality is checked by the caller.
"""

import csv
import re


HEADER = "elapsed_ms,led,wavelength_nm,tag,ppg,value"
WAVELENGTHS = {1: 660, 2: 770, 3: 850}
PASS_PATTERN = re.compile(
    r"PASS capture count1=([0-9]+) count2=([0-9]+) issues=0x([0-9A-Fa-f]{4})"
)


def _fields(line, prefix):
    fields = {}
    for token in line[len(prefix):].split():
        key, separator, value = token.partition("=")
        if not separator or not value or key in fields:
            raise ValueError("Malformed or duplicate diagnostic/status field")
        fields[key] = value
    return fields


def _unsigned(fields, key):
    value = fields.get(key, "")
    if re.fullmatch(r"[0-9]+", value) is None:
        raise ValueError("Missing or invalid integer field: " + key)
    return int(value)


def _csv_row(line):
    try:
        fields = next(csv.reader([line], strict=True))
    except csv.Error as exc:
        raise ValueError("Malformed CSV row") from exc
    if len(fields) != 6:
        raise ValueError("Each original capture row must have six CSV columns")
    numbers = {}
    for key, value in zip(("elapsed", "led", "nm", "tag", "ppg", "value"), fields):
        numbers[key] = value
    for key in ("elapsed", "led", "nm", "ppg", "value"):
        numbers[key] = _unsigned(numbers, key)
    return numbers


def validate_capture(device_lines, led, seconds) -> dict:
    return _validate_capture(device_lines, led, seconds)


def validate_dark_capture(device_lines, seconds) -> dict:
    """Require verified LED-off metadata plus the ordinary stream safety checks."""
    if isinstance(device_lines, (str, bytes)):
        raise ValueError("device_lines must contain individual text lines")
    lines = list(device_lines)
    result = _validate_capture(lines, 0, seconds, dark=True)
    lines = [line.rstrip("\r\n") for line in lines]
    header = lines.index(HEADER)
    initial = max(i for i, line in enumerate(lines[:header]) if line.startswith("DIAGv1 "))
    expected = [
        "DARK_CONFIG mode=led_off alc=on offset_counts=8192",
        "DARK_CONFIG led1_6_pa=0 pilot_pa=0 verified=yes",
        "DARK_CONFIG range_nA=16384 sps=25 tint_us=117.3",
    ]
    metadata = [(i, line) for i, line in enumerate(lines) if line.startswith("DARK_CONFIG ")]
    if ([line for _, line in metadata] != expected or
            any(not initial < i < header for i, _ in metadata)):
        raise ValueError("Fresh verified LED-off configuration is required before capture")
    return result


def _validate_capture(device_lines, led, seconds, dark=False) -> dict:
    """Validate a complete, host-prefix-free session or raise ValueError.

    The last pre-header DIAG identifies the fresh capture run. The final DIAG
    must belong to that run, even when boot run 0 and cleanup statuses occur.
    Repeated software elapsed values are retained as distinct FIFO samples.
    sample_count_acceptance_pass allows one endpoint sample per channel; it is
    a window-count policy, not a measurement of the sensor clock's accuracy.
    """
    if type(led) is not int or led not in ((0,) if dark else WAVELENGTHS):
        raise ValueError("LED must be 1, 2, or 3")
    if type(seconds) is not int or not 1 <= seconds <= 60:
        raise ValueError("Duration must be an integer from 1 to 60 seconds")
    if isinstance(device_lines, (str, bytes)):
        raise ValueError("device_lines must contain individual text lines")
    try:
        lines = list(device_lines)
    except TypeError as exc:
        raise ValueError("device_lines must be iterable") from exc
    if any(not isinstance(line, str) for line in lines):
        raise ValueError("Every device line must be text")
    lines = [line.rstrip("\r\n") for line in lines]
    if any("\n" in line or "\r" in line for line in lines):
        raise ValueError("Each element must contain only one device line")

    headers = [i for i, line in enumerate(lines) if line == HEADER]
    completions = [i for i, line in enumerate(lines)
                   if re.match(r"(?:PASS|WARN|FAIL) capture\b", line)]
    if len(headers) != 1 or len(completions) != 1:
        raise ValueError("Exactly one capture header and completion are required")
    start, end = headers[0], completions[0]
    if end <= start:
        raise ValueError("Capture completion must follow its header")
    completion = PASS_PATTERN.fullmatch(lines[end])
    if completion is None or int(completion[3], 16) != 0:
        raise ValueError("Capture must report PASS with issues=0x0000")

    counts = {1: 0, 2: 0}
    previous_elapsed = -1
    expected_channel = 1
    for line in lines[start + 1:end]:
        row = _csv_row(line)
        if row["led"] != led or row["nm"] != (0 if dark else WAVELENGTHS[led]):
            raise ValueError("CSV LED/wavelength does not match the requested capture")
        channel = row["ppg"]
        tag = "0x01" if channel == 1 else "0x07" if channel == 2 else None
        if channel != expected_channel or row["tag"] != tag:
            raise ValueError("CSV tags/channels must map correctly and alternate")
        if row["value"] > 524287 or row["elapsed"] < previous_elapsed:
            raise ValueError("CSV value is out of range or elapsed decreases")
        previous_elapsed = row["elapsed"]
        counts[channel] += 1
        expected_channel = 3 - channel
    if not counts[1] or expected_channel != 1:
        raise ValueError("Capture must contain complete nonempty PPG pairs")
    if (int(completion[1]), int(completion[2])) != (counts[1], counts[2]):
        raise ValueError("PASS counts do not match every original CSV row")

    for i, line in enumerate(lines):
        if start < i < end or i == start:
            continue
        if line.startswith("elapsed_ms,") or (
                "," in line and re.match(r"\s*[+-]?[0-9]", line)):
            raise ValueError("CSV/header outside the single capture window")

    snapshots = []
    powers = []
    for i, line in enumerate(lines):
        if line.startswith("DIAGv1 "):
            snapshots.append({"index": i, "fields": _fields(line, "DIAGv1 "),
                              "capture": None})
        elif line.startswith("DIAG capture "):
            if not snapshots or snapshots[-1]["capture"] is not None:
                raise ValueError("Unassociated or duplicate DIAG capture")
            snapshots[-1]["capture"] = _fields(line, "DIAG capture ")
        elif line.startswith("power "):
            powers.append((i, _fields(line, "power ")))

    before = [snapshot for snapshot in snapshots if snapshot["index"] < start]
    if not before or not snapshots:
        raise ValueError("Fresh pre-capture and final DIAG snapshots are required")
    initial = before[-1]["fields"]
    run_id = _unsigned(initial, "run")
    if not run_id or initial.get("failure") != "none" or initial.get("terminal") != "none":
        raise ValueError("Capture run must begin with cleared diagnostic state")
    final = snapshots[-1]
    fields = final["fields"]
    if (final["index"] <= end or _unsigned(fields, "run") != run_id or
            fields.get("failure") != "none" or
            fields.get("terminal") != "stream_complete"):
        raise ValueError("Final DIAG must complete the same run without failure")
    capture = final["capture"]
    if capture is None:
        raise ValueError("Final DIAG capture snapshot is missing")
    duration_ms = seconds * 1000
    elapsed_ms = _unsigned(capture, "elapsed_ms")
    if (_unsigned(capture, "led") != led or
            _unsigned(capture, "duration_ms") != duration_ms or
            elapsed_ms < duration_ms or elapsed_ms < previous_elapsed):
        raise ValueError("Final DIAG configuration/duration does not match capture")
    if (_unsigned(capture, "count1") != counts[1] or
            _unsigned(capture, "count2") != counts[2] or
            _unsigned(capture, "tx_accepted") != counts[1] + counts[2]):
        raise ValueError("Final DIAG counts/tx_accepted do not close with CSV")
    if not powers or powers[-1][0] <= end:
        raise ValueError("A post-capture power status is required")
    power = powers[-1][1]
    required_power = {"3V3D": "OFF", "5V": "OFF", "off_verified": "yes",
                      "fault_latched": "no"}
    if any(power.get(key) != value for key, value in required_power.items()):
        raise ValueError("Final power status must confirm verified OFF without fault")

    nominal = seconds * 25
    delta1 = counts[1] - nominal
    delta2 = counts[2] - nominal
    return {
        "run_id": run_id,
        "terminal_elapsed_ms": elapsed_ms,
        "actual_count1": counts[1],
        "actual_count2": counts[2],
        "nominal_per_channel": nominal,
        "nominal_count_match": counts[1] == nominal and counts[2] == nominal,
        "sample_count_acceptance_pass": abs(delta1) <= 1 and abs(delta2) <= 1,
        "delta1": delta1,
        "delta2": delta2,
    }
