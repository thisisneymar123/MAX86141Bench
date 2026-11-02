# macOS Delivery, 2026-11-02

User requested a double-clickable Desktop Mac recorder and matching C8 flash.

## App Delivered

Desktop MAX86141 Raw Recorder.app, version0.3.1/build20261102.1, arm64.
Standalone Python3.14.6/Tcl9/Tk9/PyInstaller6.22.3, pyserial3.5/Pillow12.2.0.
Base source6958ddb (tree-identical to release7cf8351c), plus local packaging
and native Quit routing through existing shutdown. Protocol/current/firmware
safety source unchanged. Historical VERSION=v2 is not the Mac app version.
Bundle provenance records local changes and matching v3 firmware hash.
Includes Python incorporated-code and other third-party license notices.
Ad-hoc signed, deep strict verification passed after Desktop copy; not notarized.
No security settings weakened. No Intel/older-macOS compatibility claim.

## Actual Verification

- Host baseline28/28; final34/34 including packaging/native Quit callback.
- Full source69/75: six existing ToolSafetyContract setUp failures due missing
  PowerShell; no full-project-green claim.
- Independent packaging review GO after supplementary Python notice fix and
  RED/GREEN regression. License copied byte-identically from Framework Python.
- Complete frozen demo2s:300 synthetic rows, demo_complete=true, complete=false,
  off_verified=false/hardware_validated=false, exit0.
- Desktop LaunchServices demo10s exported1500 synthetic rows and exited cleanly.
- Final Desktop screenshot demo10s with early close8s exited0; Chinese controls,
  both plots and three colored synthetic traces visibly rendered.
- CUA native getApp timed out for recorder and Finder; inventory worked.
  Mouse double-click/actual Command-Q UI automation not claimed; callback unit
  tests, lifecycle smoke and LaunchServices startup are distinct evidence.

Local evidence: outputs/MAX86141_macOS_20261102, including logs, screenshot,
bundles, provenance and synthetic captures. Demo never opens serial.

## Deployment Completed After Physical Confirmation

Unique live target C8, USB303A:1001/80:45:6B:2C:1B:C8, usbmodem101.
User confirmed intended MAX/U12 role, no human/probes/jumpers. Current hello is
ECG_LAB_V1 / PPG_U11_RESET47 / rld250_bench, not historical MAX firmware.
Only stop/status sent. ECG reported idle/masks1,2 off; these do not establish
MAX masks4,8 OFF. Serial closed, explicitly MAX OFF unconfirmed.

User subsequently confirmed USB removed, MAX/U12 physically disconnected,
then USB-only reconnect. Fresh esptool flash_id verified the same C8 MAC,
ESP32-S3rev0.2/16MB. Official partition parser and independent MD5/OTA review
confirmed app0 0x10000+0x640000; seq1/stateffffffff/CRC4743989a selects app0.
The other valid OTA entry has seq0 and loses to seq1; no OTA edit needed.

Full current app0 backed up locally:6553600B,
SHA2566743d7544f9aeced083051e8baa572c071ba8ea97dfa3c111cbe6b67273d9863.
Old image checksum/hash validated independently. After independent pre-write GO,
only app0 at0x10000 was written with flash_mode/freq/size all kept. Esptool
write hash verified; full324320B readback byte-identical to published app:
3d55a188c3e2d67b21759111d947d715696043c7fa795b9ecd81f90695a61e04.
Partition table and OTA data byte-identical before/after. No bootloader,
partition table, OTA, NVS or eFuse writes; no NVS reads, no full erase.
No other ECG board operation. Old C8 ECG application backup remains local.

Sensor-disconnected startup/help confirmed new wear command and both enables
OFF/off_verified=yes/no FAULT. A genuine run0 checked_output/capacity event at
boot150ms (available67/requested115/written0) triggered safe cleanup; retained
in raw status logs. Not a fault-free-boot or hardware validation claim.

User next directly confirmed USB-off/MAX-U12 reconnect/USB reconnect. Initial
connected helper timed out waiting for the final help line, after wear line
was received; it had not sent probe and safely stopped/OFF/closed. Help output
capacity/truncation is preserved, not mislabeled a failed sensor probe. The
scratch helper's probe mode was separated from its optional help-capability
mode; production firmware was not changed or reflashed to hide this event.

The first actual protected probe then passed: three IDs0x25, reset/configuration
PASS; fresh powered DIAG run1 failure=none terminal=none, no FAULT. Immediately
stop/status: both enables OFF/off_verified=yes/fault_latched=no; run1
failure=none terminal=cancel (explicit stop). Serial closed and lsof clear.
Temperature0.0000C validity remains unconfirmed; no optical/capture commands or
CSV rows. MAX remains physically on U12, control enables OFF.

Evidence: local outputs/MAX_C8_deployment_20261102, deployment-result.json,
flash/backup/readback/status logs and full old app0. Independent review verified
deployment integrity/safe idle; connected probe log has separate fresh-run
verification. This is deployment plus limited communication PASS, not wear,
optical, sampling, human-contact safety or whole-board qualification.

At the end of this initial delivery stage no commit, push or new release had
been made; the original Desktop source/release was unchanged. This paragraph
is historical, not the later publication status. Subsequent AFE firmware and
off-body comparisons are recorded in HIL_AFE_BENCH_2026-11-02.md; the unchanged
Mac0.3.1 bundle remains a compatible legacy-mode companion, not a GUI for the
new62mA bench profiles. Check the matching PR/Release for publication evidence.
