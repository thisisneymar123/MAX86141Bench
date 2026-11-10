# Dual Current Acquisition Implementation Plan

Goal: Add an explicit dual-current three-wavelength acquisition mode for selecting
near PD1 at low current and far PD2 at high current without discarding raw data.

Architecture: Six hardware exposures repeat at nominal 25 Hz. The existing
three physical drivers pulse twice, using independent PA1-3 and PA4-6 settings.
Use a separate HDR wire protocol and evidence model; retain every legacy mode.

Constraints: No flashing, powered test, GitHub upload, or automatic current
increase in this development turn. Preserve FAULT, analog alarms, USB, bounded
duration, strict tags/counts, original bytes, and ordered OFF verification.
Human-contact safety and physiological signal quality are not certified.

## Tasks

- Test first: exact bounded `hdr SECONDS HEX20` parser and USB/busy guards.
- Implement independently tested six-exposure configuration, fresh readbacks,
  twelve-word synchronization, deadlines, and safe shutdown in the runner.
- Implement a separate immutable host parameter model, validator, evidence
  writer, and low-PD1/high-PD2 display selection. Keep all twelve words on disk.
- Add Chinese per-phase settings and explicit off-body confirmation; default
  currents remain conservative, without automatic tuning or fallback.
- Test the firmware/host contract with actual runner-produced fake-SPI output,
  run all legacy suites, build firmware and EXE, and inspect simulated GUI.
- Package a local development bundle on Desktop with hashes and limitations.

## Review Focus

Malformed settings never reach writes. Phase/tag order cannot be relabeled.
Partial endpoints cannot pass. Saturated unselected high-current PD1 samples
remain raw. ADC clipping is not an AFE alarm; actual analog alarms still stop.
No temperature/current SPI writes during the HDR stream: Rev5 warns that
register writes restart the measurement FSM. No external mux is fitted.

Source: ADI MAX86140/MAX86141 Rev5, Tables 2/3, Fig9 (physical drivers/mux timing),
and the register-write warning on printed page 27.
