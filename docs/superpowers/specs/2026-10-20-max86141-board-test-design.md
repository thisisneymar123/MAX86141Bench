# MAX86141 Standalone Board Test Design

Date: 2026-10-20

## Goal

Create a portable PlatformIO test project in `C:\Users\Stark\Desktop\max86141`
for an ESP32-S3-WROOM-1U-N16R8 main board connected to the MAX86141 board by
the existing GH1.25 cable. The project must build on another Windows computer,
identify electrical and communication failures clearly, and produce enough
raw evidence to decide whether the MAX86141 board is usable.

The test is an engineering bring-up tool, not a medical measurement device.

## Confirmed Hardware Contract

The GH1.25 pin order, supply wiring, and maximum voltages have been checked by
the user. The firmware uses these main-board signals:

| Signal | ESP32-S3 GPIO | MAX86141 signal |
| --- | ---: | --- |
| PPG_CS | 10 | CSB |
| SENSOR_MOSI | 11 | SDI |
| SENSOR_SCLK | 12 | SCLK |
| SENSOR_MISO | 13 | SDO |
| PPG_INT | 14 | INT, diagnostic only |

The optical mapping is fixed:

| Driver | Wavelength |
| --- | --- |
| LED1 | 660 nm |
| LED2 | 770 nm |
| LED3 | 850 nm |

The board BOM contains a 1.8 V regulator and a four-channel level translator.
The test firmware must not control the unconfirmed main-board `LDO_EN` signal.
It must not assume that software can measure the 1.8 V or VLED rails.

## Project Form

Use a standalone PlatformIO Arduino project targeting
`esp32-s3-devkitc-1`. Vendor the MAX86141 Arduino library at Git commit
`20dae5f36ca0be785b5f72fd16540e117f8d9378`, including its MIT license, so the
project does not fetch application source code while building on the second
computer. Pin the Espressif PlatformIO platform version for reproducibility.
Override the base board definition for the real N16R8 module: 16 MB QIO flash
at 80 MHz and 8 MB OPI PSRAM. The test does not depend on PSRAM, but the build
must not silently describe the hardware as an N8 module.

Use the ESP32-S3 native USB Serial/JTAG console on GPIO19/GPIO20 at 115200 baud,
with `ARDUINO_USB_MODE=1` and `ARDUINO_USB_CDC_ON_BOOT=1`. Document that the COM
port can change after reset or first upload. Do not hard-code an upload port;
the second computer must enumerate its actual USB port at runtime.

## Test Flow

### Boot and Passive Probe

1. Put every known device-select output on the shared sensor SPI bus in the
   inactive state before starting SPI: PPG_CS GPIO10, ECG_CS GPIO15, and
   NIRS_CS GPIO17 are all driven high.
2. Start SPI explicitly on GPIO 11/13/12 with CS on GPIO 10, mode 0, MSB first,
   and a conservative 1 MHz clock.
3. Read and print the raw `PART_ID` three times. Require `0x25`; report `0x24`
   specifically as MAX86140 and show any other byte in hexadecimal.
4. Perform a soft reset and require the reset bit to self-clear within 20 ms.
5. Read the reset-state registers used by the test and report mismatches.
6. Read die temperature with a 100 ms timeout as a diagnostic. A value outside
   -40 C to 125 C is `WARN`, not a communication failure, and does not hide a
   successful identity check.

Configure PPG_INT GPIO14 as plain `INPUT`, without an ESP32 internal pull-up.
Its electrical state is printed for diagnostics but does not participate in a
PASS result because the pull-up source is outside the confirmed firmware
contract.

No LED is energized during this phase.

### Commanded Optical Test

The serial command `test` starts one bounded optical run. The command prevents
automatic LED activity at boot and gives the operator time to confirm rails and
wiring.

For LED1, LED2, and LED3 in turn:

1. Enter shutdown before changing configuration.
2. Select only the current LED, use both PPG channels, 25 samples/s, 117.3 us
   integration, 12 us LED settling, the 31 mA range, and PA code `0x08`
   (approximately 0.96 mA).
3. Verify all writable configuration fields by masked readback, flush FIFO,
   then start acquisition.
4. Wait 250 ms for settling, then acquire for 2 seconds while polling FIFO every
   10 ms. Require at least 25 valid samples from each photodiode.
5. Require paired tags for PPG1 and PPG2 for the active LED slot, reject invalid
   tags, record FIFO overflow, and track count/minimum/maximum/mean/span plus
   zero and full-scale counts for both photodiodes.
6. Print raw rows as CSV with time, LED wavelength, tag, PPG channel, and value.
7. Return the device to shutdown before switching LEDs and after the final test.

The default `test` command is an interactive three-stage optical check for every
wavelength. The device remains in shutdown while waiting, and each prompt has a
30-second timeout:

1. Cover the optical window with an opaque object, enter `next`, and capture
   dark sample D1.
2. Place matte white paper 10 mm (+/-2 mm) from the optical window, enter
   `next`, and capture reflected sample R.
3. Cover the window again, enter `next`, and capture dark sample D2.

For each PPG channel, calculate the D1/D2 repeat difference, reflected-to-dark
difference, and noise. Report `RESPONSE_DETECTED` only when the reflected mean
differs from the average dark mean by at least the greater of 128 ADC counts and
five times the larger dark-stage standard deviation. A missing response is a
`WARN`/`USER_CHECK`, not by itself proof that the PCB is faulty. Both PPG
channels must report a response before that wavelength's optical result becomes
`PASS`.

The commands `probe`, `test`, `next`, `stream <1|2|3> [seconds]`, `stop`,
`status`, and `help` are supported. Streaming defaults to 10 seconds and is
hard-limited to 60 seconds. It uses a nonblocking loop that checks `stop` and
serial state on every iteration. Timeout, disconnect, parse error, FIFO error,
and every normal exit all request MAX86141 shutdown.

## Result Policy

Use explicit `PASS`, `WARN`, `FAIL`, and `USER_CHECK` results:

- `PASS`: the named digital transaction or bounded data check succeeded.
- `WARN`: data was acquired but a nonfatal anomaly was observed, such as no
  detected change under the prescribed optical stimulus or an implausible die
  temperature.
- `FAIL`: wrong part ID, reset timeout, configuration readback mismatch, FIFO
  overflow, invalid tag sequence, too few valid samples, or SPI communication
  failure.
- `USER_CHECK`: a physical observation is still required. The operator must
  cover/uncover or change reflectance near both photodiodes and confirm a
  repeatable response. Lack of visible light from 770 nm or 850 nm is not a
  failure criterion.

For the 19-bit values, zero is `0` and full scale is `0x7FFFF`. If at least 95%
of a reflected-stage window is zero or full scale, report `WARN` and recommend
checking optical placement, supply, ADC range, and LED routing; do not turn that
observation alone into a board-level `FAIL`.

The final summary reports communication, reset/configuration, FIFO integrity,
and each wavelength separately. It must never collapse an unperformed optical
check into `PASS`.

## Safety and Failure Handling

- Never write high-current example values such as PA `0xFF`.
- Keep only one LED enabled at a time during the default test.
- Enter shutdown after any configuration, FIFO, or command error.
- Do not toggle `LDO_EN`, format storage, erase flash, modify eFuses, or perform
  OTA operations.
- Treat raw `0x00` or `0xFF` part IDs as likely wiring, power, CS, or MISO
  faults and print that diagnosis without claiming a confirmed cause.
- Print the required rail checks in the README: MAX86141 VDD_ANA/VDD_DIG must
  be 1.7-2.0 V and VLED must be 3.1-5.5 V.

## Files

The completed project will contain:

- `platformio.ini`: pinned ESP32-S3 Arduino build configuration.
- `src/main.cpp`: serial command interface and test orchestration.
- `src/test_logic.*`: hardware-independent result and sample validation.
- `lib/MAX86141/`: pinned driver source, metadata, and MIT license.
- `test/`: native tests for result classification, expected FIFO tags,
  saturation/zero detection, and summary behavior.
- `README.md`: Chinese wiring, rail checks, build/upload/monitor instructions,
  command reference, and interpretation guide for another computer.
- `SOURCE_VERSIONS.md`: upstream URL, commit, license, and toolchain versions.
- `tools/platformio.ps1`: build/device/upload/monitor helper. It parses
  `pio device list --json-output`, rejects Bluetooth/BTHENUM ports, requires an
  exact enumerated USB port for upload/monitor, and always builds before upload.

The supplied BOM and data-sheet PDF remain unchanged.

## Verification

Implementation follows test-driven development for hardware-independent logic.
`platformio.ini` includes an `[env:native]` environment, and `test_logic.*` has
no Arduino dependency so a host C++11 compiler can run it. Write each native
test, run `pio test -e native`, observe the expected failure, implement the
minimum logic, then rerun the full native suite. The README lists a native C++
compiler as an optional developer prerequisite; firmware build and on-board use
do not require the native test environment. Afterward:

1. Build the ESP32-S3 firmware with the pinned PlatformIO environment.
2. Verify the produced firmware and record its SHA-256.
3. Re-enumerate serial ports and refuse Bluetooth-only ports.
4. If a real ESP32 USB port is available, upload only after a successful build,
   capture the boot log, and run `probe` followed by the commanded optical test.
5. If no board is attached, report build verification separately from pending
   hardware validation.

On the second computer, the definitive usability decision comes from its live
serial log and the required physical reflectance test, not from compilation
alone.
