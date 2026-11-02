# macOS Standalone Recorder

Mac app version `0.3.1`, build `20261102.1`, is a local packaging build of the
Chinese v3 engineering-preview host. Source base is
`6958ddb13e78614d4c31d1722f410c984ab94dcd`, whose tree matches the published
`7cf8351` release source, plus the local macOS packaging/native-Quit changes.
The repository's historical `VERSION=20261030-v2` is not this app's version.

Matching firmware release: `20261030-v3-preview1`; expected application SHA256:
`3d55a188c3e2d67b21759111d947d715696043c7fa795b9ecd81f90695a61e04`.
This is artifact identity, not proof of flashing or hardware/optical validation.
No firmware is bundled. `Contents/Resources/build-info.json` records source
commit/status, per-file hashes, arm64, Python/Tcl/Tk and installed build dependencies.

The later `20261102-v1` AFE firmware retains these legacy GUI modes/settings.
The companion app remains the original0.3.1 artifact; its embedded v3 build
provenance is historical, not the new C8 firmware identity. New62mA-range bench
profiles are explicit CLI commands described in `BENCH_ZH.md`, not GUI defaults.

## Use

Double-click `MAX86141 Raw Recorder.app` in Finder. The Apple Silicon bundle
contains Python, Tcl/Tk, pyserial and Pillow; no Python installation or Terminal
command is needed on the target Mac. Keep the entire `.app` together when copying.

Ordinary launch stays disconnected: it does not discover/open serial ports,
connect C8 or begin capture. Select `连接 C8` explicitly. The existing Chinese
controls, exact C8 identity restriction and raw-data/safety checks are unchanged.
Window close and macOS Quit/Command-Q both request the existing ordered worker
shutdown and wait for its result. If OFF cannot be verified, follow the displayed
warning and remove MAX power; closing the application is not proof of OFF.

Default capture output remains `~/Documents/MAX86141 captures`, not inside the app.
The demo is synthetic and is not evidence of electrical, optical or human-contact
safety. The app does not install or flash firmware.

This local build is ad-hoc signed, not Apple Developer ID signed or notarized.
It was built for this Apple Silicon Mac; Intel and older macOS releases are not
validated. Gatekeeper may treat a downloaded copy differently from a locally
built copy. Do not disable system security settings to open an untrusted app.

## Rebuild

Build on Apple Silicon macOS with Python.org Framework Python 3.14.6 and Tk 9.
Use a dedicated virtual environment; do not install build tools globally.
Run from the repository root, replacing the three external paths as needed:

```sh
/Library/Frameworks/Python.framework/Versions/3.14/bin/python3 -m venv /tmp/max86141-macos-build
/tmp/max86141-macos-build/bin/python -m pip install -r packaging/requirements-macos.txt
/tmp/max86141-macos-build/bin/python -m unittest discover -s host/tests -v
/tmp/max86141-macos-build/bin/python packaging/build_macos.py --output /tmp/max86141-macos-output
```

The helper resolves source paths independently of the working directory and
refuses to place generated output inside the checkout. `--dry-run` prints its
PyInstaller argument list without writing files. PyInstaller and all runtime and
build dependencies are pinned in `requirements-macos.txt`; a rebuild is not a
claim of bit-for-bit reproducibility across different macOS/toolchain versions.
No `--argv-emulation` is used, to avoid interfering with Tk's event handling.

Output is `dist/MAX86141 Raw Recorder.app` under the chosen output directory.
The helper ad-hoc signs the final bundle and verifies nested signatures. It
retains Python/Tcl/Tk and dependency license notices in `Contents/Resources`
(including a vendored pyserial 3.5 license because its wheel omits that file).
`licenses/Python` contains both `LICENSE.txt` and the Framework distribution's
full `license.rst.txt` with incorporated-code and OpenSSL notices.
The unchanged `wear_host.py` package-import entry point is shared with Windows.

## Offline Verification

Run the bundle executable from an unrelated working directory:

```sh
cd /tmp
"/tmp/max86141-macos-output/dist/MAX86141 Raw Recorder.app/Contents/MacOS/MAX86141 Raw Recorder" --demo --auto-start --seconds 2 --quit-after 5
codesign --verify --deep --strict "/tmp/max86141-macos-output/dist/MAX86141 Raw Recorder.app"
lipo -archs "/tmp/max86141-macos-output/dist/MAX86141 Raw Recorder.app/Contents/MacOS/MAX86141 Raw Recorder"
```

Expected: a Chinese window marked `模拟数据`, six synthetic curves, clean exit
and `SIMULATED-` evidence files; demo metadata must not claim hardware completion
or verified OFF. The optional demo-only `--screenshot /absolute/path.png` may
require macOS Screen Recording permission; its failure is not a hardware result.
Also verify a normal Finder launch stays disconnected before connecting a board.

The pyserial license is from
[pyserial v3.5](https://github.com/pyserial/pyserial/blob/v3.5/LICENSE.txt).
Build/signing options follow the
[PyInstaller manual](https://pyinstaller.org/en/stable/usage.html).
