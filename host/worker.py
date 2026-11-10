"""Single-owner serial worker; no serial port is opened at module import."""

import math
import os
import queue
import threading
import time

from .core import (CaptureSession, DeviceCaptureFailure, EvidenceWriter, HEADER, LineDecoder, Settings,
                   CYCLE, WAVELENGTHS, WEAR_METADATA, is_die_temperature, parse_die_temperature,
                   require_probe, require_status, select_target)
from .hdr import (CYCLE as HDR_CYCLE, HEADER as HDR_HEADER, HDR_CAPABILITY,
                  HdrEvidenceWriter, HdrSession, HdrSettings)


DIE_TEMPERATURE_CAPABILITY = "CAPABILITIES die_temp=1"


class Stopped(Exception): pass


class SerialWorker:
    def __init__(self, events):
        self.events = events
        self.commands = queue.Queue()
        self.stop_requested = threading.Event()
        self.close_requested = threading.Event()
        self.thread = None
        self.port = None
        self.decoder = LineDecoder()
        self.writer = None
        self.session = None
        self.parse_enabled = False
        self.temperature_requested = False
        self.off_verified = False
        self.simulated = False

    def start_thread(self):
        self.thread = threading.Thread(target=self.run, name="C8 serial owner", daemon=True)
        self.thread.start()

    def submit(self, action, **kwargs):
        if action == "capture": self.stop_requested.clear()
        self.commands.put((action, kwargs))
    def stop(self): self.stop_requested.set()
    def close(self): self.close_requested.set(); self.stop_requested.set()
    def event(self, kind, data=None): self.events.put((kind, data))

    @staticmethod
    def target():
        from serial.tools import list_ports
        return select_target(list_ports.comports())

    def _send(self, command):
        data = (command + "\n").encode("ascii")
        if self.port is None or not self.port.is_open: raise RuntimeError("Serial port is closed")
        if self.port.write(data) != len(data): raise RuntimeError("Incomplete command write")
        self.event("log", "HOST> " + command)

    def _pump(self):
        data = self.port.read(min(max(self.port.in_waiting, 1), 4096))
        if self.writer: self.writer.raw(data)
        records = self.decoder.feed(data)
        parse_error = None
        for line in records:
            if self.writer: self.writer.line(line)
            if self.session:
                if self.parse_enabled:
                    try: sample = self.session.consume(line)
                    except Exception as exc:
                        self.parse_enabled = False
                        parse_error = exc
                        sample = None
                    if sample is not None:
                        if self.writer: self.writer.sample(sample)
                        self.event("sample", sample)
                    elif self.parse_enabled and self.temperature_requested:
                        self._temperature_event(self.session, line)
                else: self.session.lines.append(line)
            if not line[:1].isdigit():
                self.event("log", line if line.isascii() else line.encode("ascii", errors="backslashreplace").decode("ascii"))
        if parse_error is not None: raise parse_error
        return records

    def _temperature_event(self, session, line):
        if line == HEADER:
            self.event("temperature_monitoring")
        elif session.started and session.done is None and is_die_temperature(line):
            self.event("temperature", parse_die_temperature(line, session.settings.seconds * 1000))

    def _query(self, command, end, timeout=4, cancellable=False):
        if cancellable and self.stop_requested.is_set(): raise Stopped("Stopped by user")
        self._send(command)
        deadline = time.monotonic() + timeout
        lines = []
        while time.monotonic() < deadline:
            if cancellable and self.stop_requested.is_set(): raise Stopped("Stopped by user")
            batch = self._pump(); lines.extend(batch)
            if any(end(line) for line in batch): return lines
            if cancellable and any(s.startswith(("FAIL ", "CANCEL ")) for s in batch):
                raise RuntimeError("Device rejected command")
        raise TimeoutError("Timed out waiting for " + command)

    def _status(self):
        return self._query("status", lambda line: line.startswith("SUMMARY LED3 "))

    def _safe_off(self):
        self.off_verified = False
        try: self._query("stop", lambda line: line.startswith("CANCEL stop command"), timeout=3)
        except Exception as exc: self.event("log", "Stop acknowledgement: " + str(exc))
        try:
            lines = self._query("status", lambda line: line.startswith("SUMMARY LED3 "), timeout=4)
            require_status(lines, False)
            self.off_verified = True
        except Exception as exc: self.event("log", "OFF confirmation: " + str(exc))
        self.event("off", self.off_verified)
        return self.off_verified

    def _connect(self):
        if self.port is not None: raise RuntimeError("Already connected")
        target = self.target()
        import serial
        kwargs = {"exclusive": True} if os.name != "nt" else {}
        port = serial.Serial(port=None, baudrate=115200, timeout=0.05, write_timeout=0.5, **kwargs)
        port.dtr = True; port.rts = False; port.port = target.device
        port.open()
        self.port = port
        self.decoder = LineDecoder()
        if not self._safe_off():
            self._disconnect()
            raise RuntimeError("Initial OFF could not be confirmed; remove MAX power")
        self.event("connected", target.device + " / " + target.serial_number)

    def _disconnect(self):
        try:
            if self.port is not None:
                try:
                    self._safe_off()
                finally:
                    self.port.close()
        except Exception:
            self.off_verified = False
            self.event("off", False)
            raise
        finally:
            self.port = None
            self.event("disconnected", self.off_verified)

    def _capture(self, settings, folder):
        if self.port is None: raise RuntimeError("Connect C8 first")
        self.off_verified = False
        self.event("off", False)
        self.event("state", "PROBING")
        hdr = isinstance(settings, HdrSettings)
        self.writer = (HdrEvidenceWriter if hdr else EvidenceWriter)(folder, settings)
        self.session = (HdrSession if hdr else CaptureSession)(settings)
        self.parse_enabled = True
        error = None
        report = {"complete": False, "hardware_validated": False}
        try:
            require_status(self._status(), False)
            probe = self._query("probe", lambda line: line == "PASS passive identity/reset/configuration",
                                timeout=12, cancellable=True)
            require_probe(probe)
            status = self._status()
            require_status(status, True)
            if hdr and HDR_CAPABILITY not in status:
                raise ValueError("Firmware does not advertise exact HDR capability; no fallback is allowed")
            if self.stop_requested.is_set() or self.close_requested.is_set():
                raise Stopped("Stopped by user")
            self.off_verified = False
            self.event("state", "ACQUIRING")
            self.temperature_requested = settings.is_full and DIE_TEMPERATURE_CAPABILITY in status
            self.decoder.allow_temperature = self.temperature_requested
            self._send(settings.command + (" temp" if self.temperature_requested else ""))
            deadline = (time.monotonic() + settings.seconds + settings.startup_allowance_seconds +
                        settings.endpoint_completion_grace_ms / 1000 + 7)
            while time.monotonic() < deadline:
                if self.stop_requested.is_set(): raise Stopped("Stopped by user")
                records = self._pump()
                if any(s.startswith(("FAIL ", "CANCEL ")) for s in records):
                    raise RuntimeError("Device aborted capture")
                if self.session.done is not None: break
            else: raise TimeoutError("Capture completion timeout")
        except DeviceCaptureFailure as exc:
            error = str(exc)
            report["device_failure"] = {"kind": exc.device_line.split(" ", 1)[0], "line": exc.device_line}
        except Exception as exc:
            error = str(exc)
        finally:
            self.parse_enabled = False
            self.event("state", "STOPPING")
            self._safe_off()
            self.temperature_requested = self.decoder.allow_temperature = False
            try:
                if error: raise ValueError(error)
                result = self.session.validate(tail=self.decoder.tail, off_verified=self.off_verified)
                if not result["sample_count_acceptance_pass"]:
                    raise ValueError("Sample count outside declared policy: " + settings.count_policy)
                report.update(complete=True, validation=result)
            except Exception as exc: error = str(exc)
            report.update(error=error, off_verified=self.off_verified,
                          tail_bytes=len(self.decoder.tail), sample_rows=len(self.session.samples),
                          target="80456B2C1BC8", hardware_validated=False)
            prefix = self.writer.prefix
            try:
                report = self.writer.finish(report)
            except Exception as exc:
                report.update(complete=False, error="Evidence save failed: " + str(exc))
            finally:
                self.writer = None; self.session = None
            self.event("result", dict(report, prefix=str(prefix)))
            self.event("state", "COMPLETE" if report["complete"] else "INCOMPLETE")

    def run(self):
        try:
            while not self.close_requested.is_set():
                try:
                    action, args = self.commands.get(timeout=0.1)
                    if action == "connect": self._connect()
                    elif action == "disconnect": self._disconnect()
                    elif action == "capture": self._capture(**args)
                except queue.Empty:
                    continue
                except Exception as exc:
                    self.event("error", str(exc))
        finally:
            try:
                if self.port is not None: self._disconnect()
            except Exception as exc:
                self.off_verified = False
                self.event("off", False)
                self.event("error", str(exc))
            finally:
                self.event("closed", self.off_verified)


class DemoWorker(SerialWorker):
    """Explicit synthetic transport; never imports pyserial or discovers ports."""
    def __init__(self, events):
        super().__init__(events); self.simulated = True; self.connected = False

    def _connect(self): self.connected = True; self.event("connected", "SIMULATED / no serial port")
    def _disconnect(self): self.connected = False; self.event("disconnected", False)

    def _capture(self, settings, folder):
        if isinstance(settings, HdrSettings): return self._capture_hdr(settings, folder)
        return self._capture_legacy(settings, folder)

    def _capture_hdr(self, settings, folder):
        self.event("state", "SIMULATED ACQUIRING")
        self.event("off", None)
        session = HdrSession(settings)
        writer = HdrEvidenceWriter(folder, settings, simulated=True)
        def emit(line):
            writer.raw((line + "\r\n").encode("ascii")); writer.line(line)
            sample = session.consume(line)
            if sample is not None:
                writer.sample(sample); self.event("sample", sample)
        emit("status=PASS passive identity/reset/configuration workflow=idle")
        emit("power tca=0x20 ready=yes 3V3D=ON 5V=ON off_verified=no fault_latched=no")
        emit(HDR_CAPABILITY)
        emit("AFE_STATUS run=2 final=0 polls=0 status1_or=0x00 status2_or=0x00 alarm_mask=0x00")
        emit("AFE_STATUS run=2 alc_ovf=0 led_comp=0 vdd_oor=0")
        emit("DIAGv1 run=1 failure=none terminal=none")
        for line in settings.expected_metadata: emit(line)
        for addr, value in settings.expected_registers.items():
            emit(f"HDR_REG addr=0x{addr:02X} value=0x{value:02X}")
        emit("HDR_SYNC discarded=0"); emit(HDR_HEADER)
        frames = 0
        target = math.ceil(settings.seconds * settings.output_rate_hz)
        for frame in range(target):
            if self.stop_requested.is_set() or self.close_requested.is_set(): break
            elapsed = frame / settings.output_rate_hz
            p = settings.parameters
            for slot, phase, led, nm, tag, pd in HDR_CYCLE:
                pa = (p.low_pa if phase == "low" else p.high_pa)[led - 1]
                led_range = p.low_range_ma if phase == "low" else p.high_range_ma
                scale = led_range * pa / (62 * 8)
                value = int(scale * (18000 + led * 2100 + pd * 1000 +
                                     (150 + led * 30) / pd * math.sin(elapsed * math.tau * 1.1 + led * .3)))
                value = min(524287, max(0, value))
                emit(f"{int(elapsed * 1000)},{slot},{phase},{led},{nm},0x{tag:02X},{pd},{value}")
            frames += 1
            remaining = min(1 / settings.output_rate_hz, max(0, settings.seconds - elapsed))
            while remaining > 0 and not self.stop_requested.is_set() and not self.close_requested.is_set():
                step = min(remaining, .05); time.sleep(step); remaining -= step
        complete = frames == target
        if complete:
            count = frames * 6
            emit(f"PASS capture count1={count} count2={count} issues=0x0000")
            emit("status=PASS capture workflow=idle")
            emit("power tca=0x20 ready=yes 3V3D=OFF 5V=OFF off_verified=yes fault_latched=no")
            emit("AFE_STATUS run=3 final=1 polls=400 status1_or=0x41 status2_or=0x01 alarm_mask=0x00")
            emit("AFE_STATUS run=3 alc_ovf=0 led_comp=0 vdd_oor=0")
            emit("DIAGv1 run=1 failure=none terminal=stream_complete")
            emit("DIAG safety digital=1 led=1 fault=0 overflow=0 invalid=0 acquisition_error=0")
            emit("DIAG source kind=stream_complete site=pollStream cmd=hdr at_ms=10000")
            emit(f"DIAG capture led=5 duration_ms={settings.seconds * 1000} elapsed_ms={settings.seconds * 1000 + 3} "
                 f"count1={count} count2={count} tx_accepted={len(session.samples)}")
        writer.finish({"complete": False, "demo_complete": complete, "off_verified": False,
                       "hardware_validated": False, "sample_rows": len(session.samples)})
        self.event("result", {"complete": False, "demo_complete": complete, "prefix": str(writer.prefix),
                              "simulated": True, "off_verified": False, "error": None})
        self.event("state", "SIMULATED COMPLETE" if complete else "SIMULATED STOPPED")
        self.event("off", None)

    def _capture_legacy(self, settings, folder):
        self.event("state", "SIMULATED ACQUIRING")
        self.event("off", None)
        session = CaptureSession(settings)
        writer = EvidenceWriter(folder, settings, simulated=True)
        def emit(line):
            writer.raw((line + "\r\n").encode("ascii")); writer.line(line)
            sample = session.consume(line)
            if sample is not None: writer.sample(sample); self.event("sample", sample)
            elif settings.is_full: self._temperature_event(session, line)
        emit("status=PASS passive identity/reset/configuration workflow=idle")
        emit("power tca=0x20 ready=yes 3V3D=ON 5V=ON off_verified=no fault_latched=no")
        emit("DIAGv1 run=1 failure=none terminal=none")
        if settings.parameters is not None:
            for line in settings.expected_metadata: emit(line)
            prefix = "FULL_REG" if settings.is_full else "ACQ_REG"
            for addr, value in settings.expected_registers.items():
                emit(f"{prefix} addr=0x{addr:02X} value=0x{value:02X}")
            if settings.is_full: emit("FULL_SYNC discarded=0")
            elif settings.mode == "wear": emit("WEAR_SYNC discarded=0")
        elif settings.mode == "wear":
            for line in WEAR_METADATA: emit(line)
            emit("WEAR_SYNC discarded=0")
        elif settings.mode == "dark":
            for line in ("DARK_CONFIG mode=led_off alc=on offset_counts=8192",
                         "DARK_CONFIG led1_6_pa=0 pilot_pa=0 verified=yes",
                         "DARK_CONFIG range_nA=16384 sps=25 tint_us=117.3"): emit(line)
        emit(HEADER)
        cycle = CYCLE if settings.mode == "wear" else ((settings.led, 1, 1), (settings.led, 2, 7))
        frames = 0
        next_temperature_ms = 1000
        target_frames = math.ceil(settings.seconds * settings.output_rate_hz)
        for frame in range(target_frames):
            if self.stop_requested.is_set() or self.close_requested.is_set(): break
            elapsed = frame / settings.output_rate_hz
            elapsed_ms = int(frame * 1000 / settings.output_rate_hz)
            if settings.is_full and frame == 0:
                emit("DIE_TEMP elapsed_ms=0 c16=524")
            for led, channel, tag in cycle:
                applied = settings.applied_parameters
                led_off = settings.mode == "dark" or applied is not None and applied.pa[led - 1] == 0
                offset = applied.offset_counts if applied is not None else (8192 if settings.mode == "dark" else 0)
                base = offset if led_off else offset + 18000 + led * 2100 + channel * 1000
                amplitude = 3 if led_off else (150 + led * 30) / channel
                value = int(base + amplitude * math.sin(frame / settings.output_rate_hz * math.tau * 1.1 + led * 0.3))
                value = min(524287, max(0, value))
                emit(f"{elapsed_ms},{led},{WAVELENGTHS[led]},0x{tag:02X},{channel},{value}")
            frames += 1
            interval = min(1 / settings.output_rate_hz, max(0, settings.seconds - elapsed))
            remaining = interval
            while remaining > 0 and not self.stop_requested.is_set() and not self.close_requested.is_set():
                step = min(remaining, 0.05)
                time.sleep(step)
                remaining -= step
                if (settings.is_full and not self.stop_requested.is_set() and not self.close_requested.is_set() and
                        next_temperature_ms < settings.seconds * 1000 and
                        next_temperature_ms <= round((elapsed + interval - remaining) * 1000)):
                    emit(f"DIE_TEMP elapsed_ms={next_temperature_ms} c16=524")
                    next_temperature_ms += 1000
        complete = frames == target_frames
        writer.finish({"complete": False, "demo_complete": complete, "off_verified": False,
                       "hardware_validated": False, "sample_rows": len(session.samples)})
        self.event("result", {"complete": False, "demo_complete": complete,
                              "prefix": str(writer.prefix), "simulated": True,
                              "off_verified": False, "error": None})
        self.event("state", "SIMULATED COMPLETE" if complete else "SIMULATED STOPPED")
        self.event("off", None)
