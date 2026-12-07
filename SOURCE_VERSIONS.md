# Source Versions

## MAX86141 Driver

- Source: https://github.com/thisisneymar123/MAX86141-Arduino
- Commit: `20dae5f36ca0be785b5f72fd16540e117f8d9378`
- License: MIT, retained unchanged in `lib/MAX86141/LICENSE`.
- Vendored files: `src/MAX86141.cpp`, `src/MAX86141.h`,
  `src/MAX86141Registers.h`, `library.properties`, and `LICENSE`.
- Retrieved from commit-addressed raw GitHub URLs; each original file's Git blob
  SHA-1 was checked against the GitHub tree for this baseline commit.
- **2026-12-07 local extensions:** the header and implementation now add explicit
  caller-owned shared-SPI initialization and bounded FIFO reads. They are no
  longer unmodified upstream files. See [patch provenance](lib/MAX86141/PATCHES.md)
  and [joint-board boundaries](docs/joint-acquisition.md). Existing APIs retain
  their behavior; retaining upstream library metadata `1.0.0` is not an identity
  for these local additions. License, register definitions and metadata are unchanged.

The following table records the **original upstream import**, not the current
patched header/implementation hashes:

| File | Original upstream Git Blob SHA-1 |
| --- | --- |
| src/MAX86141.cpp | e940bc54b6e7965e3eb567c737650b78ecaf6e7b |
| src/MAX86141.h | daa0c327a9ae517c72c694e87b213897973e45a5 |
| src/MAX86141Registers.h | 76e4c4a13c5fddfe1e7890fcd742e7dfc369db72 |
| library.properties | 48080b077fd7ab96f21d92cd7e7a10518c5a0edf |
| LICENSE | b6e9b87bf4c8cc29037f7b383a7f14968fb1d5b8 |

## Platform and Framework

- PlatformIO platform: `platformio/espressif32@6.13.0`.
- Arduino framework: Arduino-ESP32 `2.0.17`.
- PlatformIO framework package: `framework-arduinoespressif32`,
  upstream platform constraint `~3.20017.0`.
- Version source: https://github.com/platformio/platform-espressif32/blob/v6.13.0/platform.json
- Target: ESP32-S3-DevKitC-1 with N16R8 overrides: 16 MB QIO flash at
  80 MHz and 8 MB OPI PSRAM (`qio_opi`). These are build assumptions, not a
  hardware capacity measurement.

The native environment intentionally builds only the future portable
`test_logic.cpp` and `command_parser.cpp`, not Arduino/hardware sources.
