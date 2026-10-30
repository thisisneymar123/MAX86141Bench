# 2026-10-30 Raw Recorder Preview Software Validation

Scope: three-wavelength on-body raw acquisition software, not clinical output.
**No new firmware flashing, physical device connection or human test was run.**
The new wear path has no HIL PASS. Existing v1/v2 bench results do not qualify
this new path or establish human-contact electrical/optical/thermal safety.

## Provenance

Base GitHub main331f204081d26bdf4c4fb0f59040fbe11977da5a, verified86 source
blobs in a new isolated directory. Git HTTPS failed trust validation; TLS
verification was not disabled. Authenticated GitHub API archive content was
checked against every tree blob SHA before modification. No historical local
source tree was overwritten. This local directory is a source snapshot, not a
successful Git checkout.

## Implementation And Review

- `wear [1..60]` defaults10s, three sequential LED slots, twoPPG channels,
  nominal25 frames/s, PA0x08/range31mA, no automatic gain or exposure increase.
- Official Rev5 page18 confirms six-word order01,07,02,08,03,09; page70 permits
  the three-exposure117.3us configuration. Page69 default-clock rate is24.995sps;
  software does not claim exact25Hz or reconstruct conversion timestamps.
- Pre-capture synchronization allows at most5 legal words/100ms before tag01;
  formal capture rejects missing, extra, wrong-order and partial frames.
- Legacy single-LED/dark/probe and USB/FAULT/output/CS/shutdown guards retained.
- A fresh-context read-only integration review found no remaining Critical or
  Important blocking issues. Earlier review found two host integrity defects:
  raw/log mismatch could be reflected only in a copied JSON result, and cleanup
  extraCSV could evade sample closure. Both fixed with RED/GREEN regressions.
- Additional regression covers queued STOP not being cleared before capture,
  and metadata correctly recording PA0/offset8192 in dark mode.
- Shutdown exceptions now clear the port reference and always notify the GUI
  with OFF unverified rather than leaving it waiting indefinitely. Two failing
  regressions reproduced the problem before the fix. Chinese display mapping
  is tested independently from unchanged protocol/CSV strings.

## Actually Executed

| Check | Result |
| --- | --- |
| Complete project Python suite, GCC onPATH |75/75 passed, no skips |
| Native C++ suite |98/98 passed |
| Pure host protocol/worker/Chinese mapping tests |28/28 passed |
| ESP32-S3 PlatformIO build |SUCCESS; RAM21376B, program323953B |
| Source Tk GUI demo |2s complete300 synthetic rows; no serial; exit0 |
| Windows frozen EXE demo |2s complete300 synthetic rows; no serial; exit0 |
| Chinese GUI layout inspection |both plots, controls, stats, output and log visible |

Firmware image size324320B, SHA256
`3d55a188c3e2d67b21759111d947d715696043c7fa795b9ecd81f90695a61e04`.
This is a build hash, not a board readback hash. Windows EXE built with Python
3.14.4/PyInstaller6.22.3/Tk8.6 and smoke-tested on this Windows11 machine only.
Demo records remain visibly SIMULATED, complete=false for real-hardware
qualification, no verified real power state. Local screenshots are QA evidence,
not hardware recordings, and are not uploaded as raw acquisition data.

## Remaining Gates

1. Qualified assessment of human-contact insulation, isolation, optical/thermal
   exposure and enclosure. An acknowledgement dialog is not safety approval.
2. Deliberate C8-only app backup/flash/full readback before testing new firmware.
3. Bench wear2s then wear60s, six-tag/frame/raw/log/tx closure and finalOFF;
   abnormal tag, stop/close, USB and power fault testing on hardware.
4. Only after safety and bench gates: supervised on-body raw acquisition,
   contact stability and longer-term drift evaluation. No physiological
   concentration or blood-oxygen accuracy is asserted by this preview.

Source CI is additional evidence only; its current status is shown on the PR.
Raw captures, binary backups, NVS and human identifiers are not committed.
