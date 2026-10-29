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
- This copied project is not a Git repository; retain backups rather than creating a repository or worktree.

## Review Focus

- An already-initialized driver must not trigger a pre-1V8 register read.
- Both beginTransport entry paths must explicitly request, never confirm, shutdown.
- Default/full-power shutdown readback must still fail closed.
- Raw requests must target only NIRS CS and must not read registers.
- A failed hardware cycle must cancel remaining stability/optical tests.

### Task 1: Regression And Narrow Fix

**Files:** include/max86141_runner.h, src/max86141_runner.cpp, tests/test_project_contract.py.
**Interface:** finishShutdown(Print &, ShutdownVerification = VerifyReadback), private requestShutdown().

- [ ] Add two regression contracts for bootstrap policy and verified defaults.
- [ ] Run the new tests and observe their expected failures.
- [ ] Implement the explicit policy and shared raw-write helper.
- [ ] Run the contracts, full Python suite, native suite, and ESP32 build.
- [ ] Review the complete source diff independently before flashing.

### Task 2: C8 Deployment And Hardware Verification

- [ ] Confirm target, back up and inspect current flash layout/application.
- [ ] Flash only the app region if the existing layout and binary identity match.
- [ ] Re-enumerate C8; verify three probe/OFF cycles, stopping on failure.
- [ ] If stable, perform a bounded low-current FIFO capture, then user-assisted optical stages.
- [ ] Finish with stop/status OFF confirmation, close the port, and report unresolved items separately.
