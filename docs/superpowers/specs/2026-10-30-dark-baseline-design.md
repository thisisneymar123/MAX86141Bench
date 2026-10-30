# LED-Off Dark Baseline

The user explicitly approved this scope on 2026-10-30: update only C8,
add a bounded dark command with all LED/pilot currents zero and verified,
retain both PD channels and every existing protection, then capture 2s
before 60s. The prepared enclosure stays fixed. ECG80 is excluded.

## Approach

Keep the existing stream command unchanged. Add `dark [seconds]` (default
10, range 1..60) to the same nonblocking runner and USB deadline protection.
An external-register script would bypass the existing acquisition gates;
an all-None sequence produces no valid exposures. Neither is used.

Use slot1 Led1 with ALL six current registers and pilot zero; remaining
slots None. Keep dual PPG, single-pulse 25sps, averaging1, 117.3us, CDM,
16uA ADC ranges and existing PD bias. Explicitly retain ALC enabled and
enable ADD_OFFSET. Verify configuration before acquiring. Raw FIFO values
are retained; dark rows use led=0,wavelength_nm=0 and tags0x01/0x07.
Report offset8192 and acquisition settings separately. Offline corrected
values are signed raw-8192, never clamped at zero. This measures LED-off
AFE residual/noise, not isolated physical PD dark current.

## Boundaries

Base is GitHub main b0ca58b716f152a90a36a045ec3e75d0f47869d5, retaining
the 100ms ordinary-stream USB guard. No vendor, pin, rail-order, temperature,
FAULT, CS, output-backpressure, or existing LED-current-limit changes.
Fresh healthy probe is required; dark never marks optical test PASS.
Only app0@0x10000 may be flashed after old identity/layout verification,
backup, review and software tests. No erase-all, NVS or eFuse operations.
Finish every physical window with OFF verification and port closure.
Record invalid/incomplete captures as such; never fill missing samples.

## Verification

Parser boundary tests, dark-configuration regression, real runner boundary
tests where feasible, USB-guard rejection tests, full Python/native/build,
independent review, old/new application readback hashes, then 2s and 60s
captures with raw/count/tag/diagnostic/OFF closure. Six local PowerShell
setup failures are a known environment gap, not passing tests.
