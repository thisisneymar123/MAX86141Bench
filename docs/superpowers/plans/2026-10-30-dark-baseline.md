# Dark Baseline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans. Track steps below.

**Goal:** Safely capture bounded LED-off dual-PD baseline on C8.
**Architecture:** Add an independent dark command while sharing stream timing,
FIFO, diagnostics and cleanup. Zero-current verified slot1 retains sampling.
**Tech Stack:** Arduino ESP32-S3, PlatformIO, Python unittest, native Unity.
**Spec:** ../specs/2026-10-30-dark-baseline-design.md

## Global Constraints

- C8 serial80:45:6B:2C:1B:C8 only; ECG80 excluded.
- Preserve b0ca58b USB100ms, FAULT, output, CS and ordered OFF protections.
- All six LED/pilot currents zero in dark, ADD_OFFSET8192, ALC on.
- No vendor/temperature/pin/partition/NVS/eFuse changes or raised LED limits.
- Physical captures2s then60s only after verified application deployment.

## Review Focus

- Malformed durations, invalid LED selection and concurrent powered commands.
- LED/pilot configuration readback failure must prevent acquisition.
- Dark rows cannot masquerade as LED1 optical samples or pure PD current.
- Pending/latched USB protection must cover the new active command.
- Failed capture/cleanup or wrong board must stop subsequent hardware work.

### Task 1: Command Contract

Files: include/command_parser.h, src/command_parser.cpp, test/test_logic/test_main.cpp.
Interface: CommandType::DARK, duration defaults10 and accepts1..60.

- [x] Add parser tests and observe RED before production edits.
- [x] Implement DARK while preserving stream1..3 and malformed rejection.
- [x] Run native parser suite and existing contracts.

### Task 2: Runner And Main Integration

Files: include/max86141_runner.h, src/max86141_runner.cpp, src/main.cpp,
tests/test_dark_capture_contract.py and test boundary fixtures as needed.
Interface: startDarkStream(uint16_t seconds, Print &out), shared async stream.

- [x] Add failing tests for zero currents, offset/ALC, row identity and gates.
- [x] Add explicit dark configuration and safe stream entry; retain all guards.
- [x] Run full Python/native/build and independently review before flashing.

### Task 3: C8 Deployment And Measurement

- [x] Confirm OFF/identity; back up current app and verify expected hash/layout.
- [x] Flash application only and compare full readback with new binary.
- [x] Fresh healthy probe, dark2s capture and OFF/serial closure; validate data.
- [x] Only if healthy, fresh probe and dark60s with OFF/closure and raw audit.
- [x] Summarize raw/corrected means, SD, range, zero/full and time drift.
- [x] Update HIL/version docs and submit source/tests/docs PR; exclude raw/NVS.

Submitted as PR2 after independent firmware/host review and live raw-data audits.
CI, merge and any release publication remain separate GitHub state; this
checkbox confirms submission, not a published Release or whole-board qualification.
