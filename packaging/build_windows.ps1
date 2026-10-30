param([string]$Python = "python")
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $Root
try {
    & $Python -m PyInstaller --version
    if ($LASTEXITCODE -ne 0) { throw "Install PyInstaller in a Python environment with Tkinter and pyserial." }
    & $Python -m PyInstaller --noconfirm --clean --onefile --windowed `
        --name MAX86141RawRecorder --distpath outputs/dist `
        --workpath outputs/pyinstaller --specpath outputs `
        --paths . --hidden-import serial.tools.list_ports_windows wear_host.py
    if ($LASTEXITCODE -ne 0) { throw "Recorder build failed." }
} finally {
    Pop-Location
}
