# macOS Recorder And C8 Deployment Implementation Plan

> **For agentic workers:** Use superpowers:subagent-driven-development for packaging and an independent read-only safety review. Root alone operates hardware.

**Goal:** Deliver a double-clickable standalone macOS recorder on this Mac's Desktop and deploy its matching published application firmware to the verified C8/MAX board.

**Architecture:** Keep the existing Python/Tk interface, protocol and safety checks. Freeze it with PyInstaller into an Apple Silicon `.app` with its own interpreter, Tk and serial dependencies. Reuse the unmodified v3-preview1 firmware application, not a fresh feature build.

**Tech Stack:** Python 3.14 with Tk, PyInstaller, pyserial; existing esptool 4.11 and PlatformIO partition parser.

**Spec:** User request in this chat, 2026-11-02: Mac version on Desktop, double-click launch, then flash firmware. User confirmed C8/MAX, U12, no human contact, no probes/jumpers.

## Global Constraints

- Source base: main `6958ddb13e78614d4c31d1722f410c984ab94dcd`; published tag source is tree-identical.
- Preserve existing recording modes, Chinese labels and all MAX/USB/FAULT/OFF protections. No automatic serial connection or acquisition at ordinary app launch.
- Board identity must be unique USB `303A:1001`, serial/MAC `80:45:6B:2C:1B:C8`; never operate ECG or other serial targets.
- Published firmware: 324320 bytes, SHA256 `3d55a188c3e2d67b21759111d947d715696043c7fa795b9ecd81f90695a61e04`.
- Back up application/partition/OTA selection locally before any write. Never read or write NVS, never modify bootloader, partition table, eFuses or other app slots; no full erase.
- Require verified MAX idle/OFF before bootloader access. If the verified C8 has incompatible firmware, require user-confirmed USB removal, physical MAX disconnection and USB-only reconnection instead; do not mistake another firmware's rail masks for MAX OFF. Validate active OTA selection and application bounds before writing app0 only at `0x10000`; abort if the observed layout differs.
- New wear mode remains an engineering preview, not medical or human-contact safety validation.
- Keep the original Desktop project and downloaded release/source snapshot unchanged.

## Review Focus

- Finder launch from arbitrary cwd must import `host` correctly and include serial/Tk resources.
- Normal launch must not open a serial port, auto-capture or mislabel simulated results.
- macOS Command-Q/window close must preserve the existing ordered shutdown path.
- Missing/busy/changed USB target must abort, not select a different board or kill an unrelated owner.
- Incomplete flash/readback/probe must not be reported as successful deployment or verified OFF.

### Task 1: Standalone macOS Application

**Files:** Create a minimal package entrypoint/build helper and focused packaging tests; add a macOS usage/build note. Keep generated environments, bundles and logs outside tracked source.

- [x] Run the existing host tests as baseline (28/28).
- [x] Add packaging contract tests, observe the expected failure, then implement the minimal entrypoint and bundle settings.
- [x] Build in a dedicated local venv using Framework Python with Tk; retain third-party licenses, including supplementary Python notices.
- [x] Run host tests and packaging tests (34/34). Verify metadata, arm64 and ad-hoc code signature.
- [x] Frozen demo rendered Chinese UI/two plots/three traces and exited cleanly; Desktop LaunchServices startup also exported simulated data.
- [ ] Actual Finder mouse double-click/Command-Q automation: CUA getApp timed out even for Finder. Native Quit callback tested; no native-UI verification claim.
- [x] Place a verified app copy on Desktop, without replacing any pre-existing user artifact.

### Task 2: Matching C8 Application Deployment

**Files:** Local-only backup, readback and serial evidence under a new dated output directory; no firmware-source changes.

- [x] Re-enumerate unique C8 and clear ownership. User-confirmed physical sensor-disconnect exception satisfied the incompatible-firmware OFF gate.
- [x] Read MAC/chip/flash, partitions/OTA/full old app0 only. Verify OTA CRC/slot/bounds and record hashes; independent pre-write GO.
- [x] Write published app0 only, keeping flash settings. Full324320B readback equals published image byte-for-byte/SHA256; partitions/OTA unchanged.
- [x] New OFF/wear capability confirmed. After direct user reconnection confirmation, first actual protected probe passed ID25x3/reset/config; fresh run1 failure none, final stop/OFF verified/serial closed.
- [x] No optical captures or human tests performed. Boot output-capacity event and pre-probe help timeout preserved separately, not hidden or relabeled sensor failures.

Observed preflight exception: the unique C8 currently runs `ECG_LAB_V1`, profile `rld250_bench`, not the previous MAX application. Only stop/status were sent. It reports idle/ECG rails off, but these masks do not verify U12/MAX OFF. Serial closed with MAX OFF explicitly unconfirmed; no flash occurred. User was asked to physically disconnect the sensor with C8 USB removed, then reconnect USB only. Back up the full active app0 partition because the old ECG image length is not the earlier MAX length.

### Task 3: Delivery Review

- [x] Independently review packaging changes and preflight evidence; packaging GO, flash conditional on physical disconnect and fresh layout/backup gates.
- [x] Recheck the Desktop app copy and downloaded firmware hash.
- [x] Record exact observed results/limitations in MACOS_DELIVERY_2026-11-02.md and Desktop usage note. No backup/recording committed or uploaded.

Current stop point: Mac app delivered; matching firmware flashed, full readback
verified and limited communication passed. User reconnected MAX/U12 with USB
off before the probe. Both enables OFF/no FAULT, serial closed. New wear/optical
bench tests remain outside this delivery. Actual mouse/Command-Q UI automation
is the one verification limitation above, not a blocked artifact/deployment.
