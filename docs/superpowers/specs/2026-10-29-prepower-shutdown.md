# Pre-Power Shutdown Request

The user approved a narrowly scoped C8 firmware fix on 2026-10-29, followed
by stability and FIFO/optical tests. The separate ECG board ending 1B:80
must not be accessed.

## Evidence And Cause

A successful probe leaves the vendor device initialized. Transport teardown
does not clear that state. A later beginTransport runs while only P03/3V3D
is enabled, before P02/5V supplies the sensor's 1V8 regulator. Its shutdown
operation consequently changes from the initial raw request into a checked
readback against an unpowered device.

## Approaches

- Selected and approved: explicitly distinguish a pre-power RequestOnly
  operation from the normal VerifyReadback operation.
- Rejected: clear vendor initialization globally, which could make later
  safety-critical shutdowns silently unverified.
- Deferred: retain the firmware and stop at GPIO ID checks, which cannot
  establish readiness for FIFO or optical tests.

## Required Behavior

- Only beginTransport may explicitly select RequestOnly. That path performs
  the raw shutdown write, without any device read or read-modify-write, and
  identifies the request as unverified.
- VerifyReadback remains the default. Preserve the existing uninitialized
  raw fallback and all identified-device shutdown readback checks.
- Full-power probe, prompts, capture, stop, and powered cleanup retain their
  existing default calls. Do not change rail order, FAULT checks, CS guards,
  GPIO mapping, measurement timeouts, vendor files, LED settings, or temperature.
- Add focused regression contracts and verify repeated probes on C8 before
  proceeding to FIFO. The user confirmed LED and PD assembly is complete.
- Preserve source/old firmware backups; inspect the actual target and flash
  layout before uploading. Do not erase flash or modify eFuses.
