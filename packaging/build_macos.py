"""Build the standalone Apple Silicon recorder from a dedicated Python venv."""

import argparse
import hashlib
from importlib import metadata
import json
from pathlib import Path
import plistlib
import subprocess
import sys
import sysconfig


ROOT = Path(__file__).resolve().parents[1]
APP_NAME = "MAX86141 Raw Recorder"
FIRMWARE_RELEASE = "20261030-v3-preview1"
FIRMWARE_SHA256 = "3d55a188c3e2d67b21759111d947d715696043c7fa795b9ecd81f90695a61e04"


def finalize_bundle(app, build_info):
    plist_path = app / "Contents" / "Info.plist"
    with plist_path.open("rb") as stream:
        info = plistlib.load(stream)
    info.update(CFBundleDisplayName=APP_NAME, CFBundleShortVersionString="0.3.1",
                CFBundleVersion="20261102.1", NSHighResolutionCapable=True,
                MAX86141SourceVersion=FIRMWARE_RELEASE + " + local macOS packaging",
                MAX86141MatchingFirmwareRelease=FIRMWARE_RELEASE,
                MAX86141MatchingFirmwareSHA256=FIRMWARE_SHA256)
    with plist_path.open("wb") as stream:
        plistlib.dump(info, stream)
    resources = app / "Contents" / "Resources"
    resources.mkdir(parents=True, exist_ok=True)
    (resources / "build-info.json").write_text(json.dumps(build_info, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path,
                        help="Build directory outside the source checkout")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print the PyInstaller command without writing or building")
    args = parser.parse_args()
    output = args.output.expanduser().resolve()
    if output == ROOT or ROOT in output.parents:
        parser.error("Build output must be outside the source checkout")
    command = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--onedir", "--windowed", "--name", APP_NAME,
        "--osx-bundle-identifier", "com.thisisneymar123.max86141.recorder",
        "--target-architecture", "arm64",
        "--distpath", str(output / "dist"),
        "--workpath", str(output / "work"),
        "--specpath", str(output / "spec"),
        "--paths", str(ROOT),
        "--hidden-import", "serial.tools.list_ports_osx",
        "--hidden-import", "PIL.ImageGrab",
        "--add-data", f"{ROOT / 'packaging' / 'licenses'}:licenses",
        "--add-data", f"{ROOT / 'packaging' / 'MACOS.md'}:documentation",
    ]
    # Keep dependency notices, including the bootloader exception, in the bundle.
    for name in ("pyserial", "Pillow", "PyInstaller"):
        command.extend(["--copy-metadata", name])
    python_license = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
    command.extend(["--add-data", f"{python_license}:licenses/Python"])
    python_notices = (Path(sys.base_prefix) / "Resources" / "English.lproj" /
                      "Documentation" / "_sources" / "license.rst.txt")
    command.extend(["--add-data", f"{python_notices}:licenses/Python"])
    for name in ("Tcl", "Tk"):
        resources = Path(sys.base_prefix) / "Frameworks" / f"{name}.framework" / "Resources"
        command.extend(["--add-data", f"{resources / 'license.terms'}:licenses/{name}"])
    command.append(str(ROOT / "wear_host.py"))
    if args.dry_run:
        print(json.dumps(command))
        return
    if sys.platform != "darwin":
        parser.error("The macOS bundle must be built on macOS")
    pins = {"PyInstaller": "6.22.3", "pyserial": "3.5", "Pillow": "12.2.0"}
    for name, version in pins.items():
        if metadata.version(name) != version:
            parser.error(f"Install packaging/requirements-macos.txt: {name} must be {version}")
    output.mkdir(parents=True, exist_ok=True)
    subprocess.run(command, cwd=ROOT, check=True)
    app = output / "dist" / f"{APP_NAME}.app"
    import _tkinter
    source_paths = [ROOT / "wear_host.py", *sorted((ROOT / "host").glob("*.py")),
                    Path(__file__).resolve(), ROOT / "packaging" / "requirements-macos.txt"]
    build_info = {
        "app_version": "0.3.1", "app_build": "20261102.1",
        "source_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "source_status": subprocess.check_output(["git", "status", "--short"], cwd=ROOT, text=True).splitlines(),
        "packaging_local_changes": True,
        "source_file_sha256": {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                               for path in source_paths},
        "legacy_project_version_not_app_version": (ROOT / "VERSION").read_text().strip(),
        "python": sys.version, "target_architecture": "arm64",
        "tcl_version": _tkinter.TCL_VERSION, "tk_version": _tkinter.TK_VERSION,
        "dependencies": {dist.metadata["Name"]: dist.version for dist in metadata.distributions()},
        "matching_firmware_release": FIRMWARE_RELEASE,
        "matching_firmware_sha256_expected": FIRMWARE_SHA256,
        "firmware_bundled_or_flashed": False, "hardware_validated": False,
    }
    finalize_bundle(app, build_info)
    # Only the top-level metadata changed; nested binaries retain PyInstaller signatures.
    subprocess.run(["codesign", "--force", "--sign", "-", str(app)], check=True)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(app)], check=True)
    print(app)


if __name__ == "__main__":
    main()
