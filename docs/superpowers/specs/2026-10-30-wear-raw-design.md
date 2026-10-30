# Wearable Raw Acquisition Design

User scope: on-body NIRS raw acquisition, not a board-only tester. No SpO2,
HbO/HbR, clinical interpretation or safety certification is provided.

## Contract

- Extend current main331f2040, preserving probe, dark and single-LED commands.
- Add `wear [seconds]`, default10, range1..60; explicit fresh probe required.
- Three sequential exposures LED1/2/3 (user mapping660/770/850nm), dual PPG,
  nominal25 frames/s, PA0x08 and31mA range per selected exposure. Never drive
  the three LEDs simultaneously. Keep ALC/integration/range as existing mode.
- Retain the existing six-column CSV format. In wear mode each complete frame
  contains tags01,07,02,08,03,09 in exposure/channel order, with LED1,1,2,2,3,3.
  Validate this order against the datasheet; reject wrong/missing/extra tags.
- Emit `WEAR_CONFIG` identifying protocol1 and fixed settings before CSV.
  Existing PASS capture counts and DIAG counts aggregate each PPG across LEDs;
  a host derives frame count only from complete six-row cycles. Diagnostic LED4
  identifies the new mode, not a fourth physical LED.
- Elapsed is firmware FIFO-read time, not a precise conversion timestamp.
  Host retains frame index, original elapsed, tag, channel, wavelength and ADC.
- No auto-restart, no exposure deadline extension, no automatic current/gain
  changes. USB100ms, FAULT, FIFO, output, shutdown and probe guards remain.

## Desktop Host

Python3/Tkinter + pyserial, Windows-first with portable serial enumeration.
Only open USB303A:1001 serial80456B2C1BC8, never the ECG board. A worker owns the
port and saves raw bytes before parsing; Tk remains responsive. Connect/status,
fresh probe then bounded capture, wear/singleLED/dark modes, STOP, verified OFF,
six trace display and raw/log/CSV/metadata exports. A simulator must be explicit
and cannot label real hardware verified. Disconnect/window close must request
stop and fresh OFF confirmation, otherwise prominently retain OFF_UNVERIFIED.
No patient identifiers or network telemetry. No automatic physical deployment.

## Safety And Evidence

Experimental raw acquisition software, not a certified human-use device.
Prior bench passes do not prove electrical/optical/thermal human-contact safety.
Require insulated enclosure and a safe isolated power arrangement before any
human connection; do not use on broken skin or view LEDs directly. No on-body
test or firmware flash is performed in this implementation turn.
