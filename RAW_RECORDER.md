# MAX86141 Raw Recorder Preview

This preview extends the engineering bench firmware with `wear [seconds]` and
a Windows-first desktop raw recorder. It does not estimate SpO2, HbO/HbR,
oxygenation, diagnosis or calibrated optical power. Previous bench passes do
not establish human-contact electrical, thermal, optical or biocompatibility
safety. No on-body test has been performed for this new mode.

## Before Human Contact

This is experimental software for a custom prototype, not a medically qualified
device. Human connection requires an independently evaluated enclosed and
insulated sensor/mainboard, suitable skin-contact materials and a safe isolated
power/data arrangement. A USB-connected computer, supply protection chips and
successful firmware tests are not proof of patient isolation. Do not connect
a person to exposed circuitry or an unqualified mains-connected arrangement.
Use qualified supervision; stop on discomfort/heating, do not use on broken
skin and do not look directly into the LEDs. Software cannot verify these
conditions or certify the setup safe. The confirmation dialog is not a safety
test or approval.

## Firmware

Build the existing `max86141_test` PlatformIO environment. Do not upload from
the historical Desktop/max86141 source tree. The new mode requires the new
preview application; the already-tested v1/v2 application does not support it.
No automatic flashing is included in the GUI. Before a deliberate deployment,
identify only C8 (MAC80:45:6B:2C:1B:C8), verify power OFF and back up its app0;
leave the ECG board, bootloader, partitions, NVS and eFuses untouched. Follow
the established app-only backup/write/readback procedure rather than a full
flash erase. A compiled binary is not evidence the board is running it.

`wear 10` records three sequential LED exposures per nominal25Hz frame with two
PPG channels. Default10 seconds; allowed1..60. LED1/2/3 wavelength labels660,
770,850nm come from the user's board mapping, not spectral calibration. PA0x08
and31mA range retain the bench setting (about0.97mA nominal peak per LED, not
measured current). No simultaneous three-LED exposure, auto gain/current
change, auto restart, or acquisition deadline extension is introduced.

FIFO order per frame: `01,07,02,08,03,09` (LED1 PPG1/2, LED2 PPG1/2, LED3
PPG1/2). CSV stays `elapsed_ms,led,wavelength_nm,tag,ppg,value`. Elapsed denotes
FIFO software read time, not exact ADC conversion timing; repeated elapsed
values are retained. The host adds a frame index without synthesizing samples.
After settling/flush, a bounded pre-acquisition synchronization may discard up
to5 legal partial-frame words before the first01; it reports `WEAR_SYNC` before
CSV and starts the fixed acquisition clock once. Formal capture never skips a
wrong tag or repairs a partial frame. Synchronization exceeding100ms fails.
The firmware's PASS capture count1/count2 each aggregate all three LED slots.
DIAG led4 denotes the wear mode, not a physical fourth LED. Zero/saturation
statistics are quality indicators, not physiological results.

`probe`, `dark`, `stream`, `stop` and `status` remain available. Dark raw values
include8192 offset; preserve raw and use signed raw-8192 only when interpreting
that mode. Wear and normal LED-on modes use offset0. A new healthy probe is
required after every power removal. Existing USB100ms, FAULT, FIFO/tag/order,
output-capacity, CS, shutdown readback and bounded-window guards remain active.

## Desktop Host

Use the packaged Windows executable or run `python -m host.app` from the source
root after installing `host/requirements.txt`. Python needs Tkinter (standard
Windows Python installer includes it). PlatformIO's private Python may lack Tk.
The Windows executable is unsigned; only this build machine's demo was tested.
The host opens only USB303A:1001 with C8's full serial identity; it does not
operate the ECG board. Human setup confirmation is required for real capture.

The recorder offers wear, single-LED and LED-off windows, live raw plots and
bounded capture with STOP. It saves raw serial bytes, full device lines, original
CSV plus derived frame/channel information and metadata in a new timestamped
session directory. No personal identifiers or network telemetry are required.
Treat all exported data as sensitive. Do not commit human recordings to GitHub.

Closing/disconnecting requests STOP and verifies fresh OFF. If communication
fails, OFF remains unverified; a closed serial port is not proof of power OFF.
No automatic resumption occurs after a disconnect. Any incomplete, malformed,
faulted or count-inconsistent capture remains incomplete rather than PASS.

`python -m host.app --demo` is a software-only simulator. It never opens a
serial port and must remain visibly SIMULATED. Demo screenshots/test fixtures
cannot be used as on-body or hardware validation.

## Acceptance And Remaining Work

The host requires formal completion, correct original row/tag order, matching
diagnostic run/counts, nominal frame count within one endpoint frame and fresh
verified OFF before marking a real capture complete. This is a raw-data window
criterion, not physiological accuracy or precise sampling-clock calibration.

Before on-body use, complete hardware safety qualification and bench retest of
new wear2s/wear60s (register readback, full six-tag cycles, raw/log/tx closure,
FAULT/USB/output failure, stop/close and final OFF). Test contact stability and
temperature separately. Fixed-enclosure LED-off results from the old firmware
do not validate this new three-exposure path. See the implementation validation
record for what was actually run in this release.

Reference: [MAX86140/MAX86141 Rev5](https://www.analog.com/media/en/technical-documentation/data-sheets/max86140-max86141.pdf),
FIFO progression on page18 and three-exposure sample-rate limits on page70.
