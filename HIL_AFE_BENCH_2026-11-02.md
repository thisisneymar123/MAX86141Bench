# AFE Bench Evidence, 2026-11-02

Engineering prerelease `20261102-v1`. User approved off-body fixed-bench
comparisons and explicitly selected62mA LED range with PA8 (~1.95mA nominal
peak, NOT62mA actual output). No human acquisition in this session. The target
was unspecified when immutable tag20261102-v1 was created. In a later reply
to the scene question, the operator confirmed fixed white paper for reflection
comparison. This post-tag documentation addendum records operator testimony,
not independently verified positioning or calibrated reflection. Do not label
the windows strict darkness. Physical current/temperature/optical power unmeasured.

## Implementation And Verification

- Explicit bench profiles base/offset/pd2low; legacy GUI wear/dark/singleLED
  current settings remain unchanged. See BENCH_ZH.md for the parameter matrix.
- Actual critical-register snapshots:22 addresses; analog fault enables0x2A,
  LED range1=0x15, PA1/2/3=8. Config1=0x2B/0x6B/0x4B by profile.
- Read-clear status0x00/01 is latched/counted across baseline, settling,
  synchronization, acquisition and final pre-shutdown read. ALC_OVF/LED_COMPB/
  VDD_OOR invalidate the capture; cached status after OFF performs no SPI.
  Rev5p59 requires LED_COMPB_EN; polling alone with interrupts disabled is not
  treated as compliance evidence. No physical INT wiring change.
- Real runner/vendor boundary tests cover profile isolation, actual readbacks,
  read-clear faults at multiple phases, repeated counts, enabled compliance,
  output failure, deadline and safe shutdown. Native104/104 and host34/34 pass.
- Latest full Python114:108pass,6 existing PowerShell-prerequisite failures on
  this Mac. Explicit portable subset108/108 excludes those six; final focused bench
  contracts39/39pass. GitHub Windows/full-suite status must be checked separately.
- First remote CI passed Windows114 source/PowerShell contracts and Ubuntu
  native/build checks, but the new host import/help fixture inherited CP1252
  for its Chinese help pipe. Reproduced locally with PYTHONIOENCODING=cp1252;
  corrected the fixture to explicit UTF-8 child mode and decoding, without
  skipping Windows or changing production GUI/firmware/bundle bytes. Default
  CP1252 redirected-help compatibility is not claimed. Final CI is checked
  on the follow-up commit; PR history retains the initial failed run.
- Independent pre-write review GO after actual AFE-before-DIAG fixture/order
  correction and lsof-error/cu+tty ownership gate correction. Diagnostics use
  first-terminal latching; cleanup does not rewrite stream_complete to cancel.
- Strict PASS/zeroissues and closure requirements retained. Base zero-only
  exception permits only warned/unqualified fixed-current offset diagnosis;
  any firmwareWARN/full code or zeros persisting with offset stop progression.
  This policy was recorded before any live result; no post-result threshold edits.

## C8 Application-Only Deployment

Unique USB303A:1001 / MAC80:45:6B:2C:1B:C8, ESP32-S3rev0.2/16MB.
Fresh preflight both enablesOFF/off_verifiedyes, serial unowned. Prior USB
disconnect diagnostics from an earlier run were preserved, not called a new
capture failure. Sensor confirmed off-body/probes removed/GUI disconnected.

Fresh partitionMD5 valid, app0@0x10000+0x640000, app1@0x650000+0x640000;
OTAseq1/stateffffffff/CRC4743989a selectsapp0. Seq0/CRCffffffff is also valid
but loses toseq1. No OTA edit. Full old app0 backup6553600B SHA256:
`860f8e5c44962f7200237ee1b54fadc85468d735b0eb68bf809eba8e01be0011`.
Its first324320 bytes match prior v3 application3d55a188...5a61e04.

New app327008B SHA256:
`19a9ff45727dcd2f52dd77cad9c45c20647d67ce46497152dc5b82f41354cde3`.
Esptool single app0 write with flash settings kept, write-hash verified; complete
new image readback byte-identical. Partition table and OTA bytes unchanged.
No bootloader/partition/OTA/NVS/eFuse writes, no NVS reads, no full erase.
Other ECG board not operated. Backups/readbacks remain private and unuploaded.

## Window Results

All three2s windows completed with51 complete frames,306CSV rows,153 aggregated
samples perPPG (51 per wavelength/PD), elapsed2003ms; delta+1 frame is within
the declared endpoint policy, not exact-clock qualification. AFEpolls462 per
window, ORstatus1/2=0, all alarm counts0. Actual register snapshots matched
each requested profile. Zero/full codes0; final bothOFF/noFAULT/portclosed.

All three60s windows completed: run4/5/6 for base/offset/pd2low, each1500
complete frames/9000CSV rows/4500 samples perPPG (1500 per wavelength/PD),
elapsed60004ms, AFEpolls12062. ORstatus1/2 and alarm masks/counts are all0.
Actual22-register snapshots match the profile, no raw zero/full codes, no
reported FIFO/tag/USB failures, strict capture PASS/zeroissues and same-run
stream_complete diagnostics. All terminal and cleanup status blocks verify
both enablesOFF/noFAULT; the host closed the serial port. These are enable
readbacks, not a new analog rail-voltage measurement.
Independent offline review verified byte/log/CSV/chunk closure, all statistics,
same-run terminal evidence and actual register snapshots for all six windows.
Raw byte counts for60s base/offset/pd2low:226789/228303/232853.

### 60s Code-Equivalent Results

Means subtract the configured offset before conversion. SD is sample SD of
the complete unfiltered window, not isolated electronic noise. Units below
are inferred code-equivalent nA/pA, NOT measured or pure PD current. PD1
always31.25pA/code; PD2 base/offset31.25, pd2low7.8125pA/code.

| Channel | base mean nA / SD pA | offset mean nA / SD pA | pd2low mean nA / SD pA |
| --- | --- | --- | --- |
| LED1/PD1 | 10458.459604 / 851.247 | 10449.860583 / 798.884 | 10452.950417 / 792.207 |
| LED1/PD2 | 26.165437 / 268.800 | 26.179792 / 250.181 | 26.091448 / 239.123 |
| LED2/PD1 | 3597.470938 / 336.038 | 3597.554813 / 343.759 | 3598.789021 / 345.071 |
| LED2/PD2 | 37.904833 / 260.138 | 37.909833 / 241.539 | 37.784661 / 241.637 |
| LED3/PD1 | 2665.777354 / 757.053 | 2668.328979 / 392.825 | 2670.561438 / 328.661 |
| LED3/PD2 | 32.561625 / 252.851 | 32.585396 / 234.104 | 32.439339 / 239.894 |

PD2 raw means base837.294/1212.954667/1041.972 become
offset9029.753333/9405.114667/9234.732667: about8192 codes added, while
corrected means remain similar. With lower PD2 range, corrected counts become
3339.705333/4836.436667/4152.235333, approximately4x, but current-equivalent
means stay similar. PD2 SD stays roughly0.24nA, not a4x noise/SNR improvement.
Lower-range versus offset PD2 SD changes are-4.42%/+0.04%/+2.47% by LED:
there is no consistent noise improvement established by these single windows.
This supports expected bias/range behavior; it does not identify the cause
of missing on-body pulsation or prove a defective PD.

### Within-Window Change

Last250 minus first250 samples per channel (about10s each at nominal25Hz):

| Channel | base delta pA | offset delta pA | pd2low delta pA |
| --- | --- | --- | --- |
| LED1/PD1 | +802.375 | +217.125 | -37.625 |
| LED1/PD2 | -18.875 | -15.250 | +21.656 |
| LED2/PD1 | -191.875 | +64.250 | -44.250 |
| LED2/PD2 | +10.875 | +21.625 | +5.688 |
| LED3/PD1 | +1881.500 | +367.250 | +49.125 |
| LED3/PD2 | +46.250 | +4.375 | -4.344 |

These nonzero changes are not a zero-drift qualification. Sequential profiles
confound time/scene/temperature with configuration; no randomized repeat or
instrumented scene control was performed, so smaller late-window changes
cannot be attributed uniquely to offset/range. FIFO-read elapsed timestamps
are not conversion timestamps; fixed250-sample endpoint blocks avoid claiming
an exact10s conversion-time window. No prespecified precision acceptance limit.

## Limits And Privacy

No source-target positioning/control instrument was observed by the agent.
Compare configurations only under the operator-reported fixed-white-paper
scene assumption; target type was clarified after capture/tag creation.
Raw counts across offsets/ADC ranges are not directly comparable. Use signed
raw-offset and each PD's code scale, explicitly code-equivalent, not measured
or isolated PD dark current. Range changes do not by themselves improve SNR
or establish a physiological waveform. No human-contact/medical qualification.
The prior0.0000C temperature validity and startup/help output-capacity event
remain separate known issues; no unrelated firmware change hides those events.

Local-only evidence directory: outputs/MAX_C8_afe_bench_20261102 outside the
source checkout. Raw runtime data and firmware backups are not release assets.
