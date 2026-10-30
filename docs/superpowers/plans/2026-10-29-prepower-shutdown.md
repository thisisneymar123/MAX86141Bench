# Pre-Power Shutdown Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox syntax for tracking.

**Goal:** Make repeat probes independent of stale vendor initialization while preserving shutdown verification.
**Architecture:** A private ShutdownVerification enum selects raw RequestOnly solely at transport bootstrap; normal calls default to VerifyReadback. A shared raw-write helper avoids duplicated transactions.
**Tech Stack:** Arduino ESP32-S3, PlatformIO, Python unittest contracts, native Unity tests.
**Spec:** ../specs/2026-10-29-prepower-shutdown.md

## Global Constraints

- Operate only on USB serial 80:45:6B:2C:1B:C8; never open ECG board 80:45:6B:2C:1B:80.
- Preserve FAULT, safe OFF confirmation, CS guards, rail order, and existing LED limits.
- No vendor-driver or temperature changes; no full erase, eFuse, or partition-layout change.
- Initial constraint: the copied project had no Git repository. This was
  superseded by the user's subsequent explicit GitHub versioning request;
  a private repository and pre-fix baseline now exist. Backups remain local.

## Review Focus

- An already-initialized driver must not trigger a pre-1V8 register read.
- Both beginTransport entry paths must explicitly request, never confirm, shutdown.
- Default/full-power shutdown readback must still fail closed.
- Raw requests must target only NIRS CS and must not read registers.
- A failed hardware cycle must cancel remaining stability/optical tests.

### Task 1: Regression And Narrow Fix

**Files:** include/max86141_runner.h, src/max86141_runner.cpp, tests/test_project_contract.py.
**Interface:** finishShutdown(Print &, ShutdownVerification = VerifyReadback), private requestShutdown().

- [x] Add two regression contracts for bootstrap policy and verified defaults.
- [x] Run the new tests and observe their expected failures.
- [x] Implement the explicit policy and shared raw-write helper.
- [x] Run contracts20/20, fullPython26 (6 missing-PowerShell setup failures), native77/77, and ESP32 build.
- [x] Review the complete source diff independently before flashing.

### Task 2: C8 Deployment And Hardware Verification

- [x] Confirm target, back up and inspect current flash layout/application.
- [x] Flash only the app region after layout/old identity match; verify full application readback.
- [x] Re-enumerate C8; verify three probe/OFF cycles, stopping on failure.
- [x] Perform bounded low-current FIFO captures for LED1/2/3,50samples/channel each.
- [ ] Complete user-assisted D1/R/D2 optical stages; physical setup confirmation is pending.
- [x] Finish current tests with stop/status OFF and close the port; report optical and temperature as unverified.

### Task 3: User-Requested GitHub Versioning

- [x] Preserve a pre-fix source baseline and create private MAX86141Bench.
- [x] Add VERSION20261029-v1, CHANGELOG, release notes, handoff snapshot, and CI.
- [x] Independently review publication claims and staged privacy boundaries.
- [ ] Merge the reviewed PR after checks, create the immutable tag/prerelease,
  and attach only the new compiled application, SHA256, and build manifest.
