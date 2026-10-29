[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('Build', 'Devices', 'Upload', 'Monitor')]
    [string]$Task,
    [string]$Port
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Resolve-Pio {
    $command = Get-Command pio -CommandType Application -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($command) { return $command.Source }
    $fallback = Join-Path $env:USERPROFILE '.platformio\penv\Scripts\pio.exe'
    if (Test-Path -LiteralPath $fallback -PathType Leaf) { return $fallback }
    throw 'PlatformIO not found on PATH or in the user PlatformIO environment.'
}

function Invoke-Pio {
    param([string[]]$PioArguments)
    & $script:Pio @PioArguments
    if ($LASTEXITCODE -ne 0) {
        throw "PlatformIO failed with exit code $LASTEXITCODE."
    }
}

function Get-Devices {
    $json = & $script:Pio device list --json-output
    if ($LASTEXITCODE -ne 0) { throw 'PlatformIO device enumeration failed.' }
    $devices = ConvertFrom-Json -InputObject ($json -join "`n")
    foreach ($device in @($devices)) {
        if ($null -eq $device) { continue }
        $fields = @{}
        foreach ($name in @('port', 'description', 'hwid')) {
            $property = $device.PSObject.Properties[$name]
            $fields[$name] = if ($property) { [string]$property.Value } else { '' }
        }
        $identity = "$($fields.description) $($fields.hwid)"
        $bluetooth = $identity -match '(?i)Bluetooth|BTHENUM'
        $usb = $identity -match '(?i)\bUSB\b|VID[:_=&-]?[0-9A-F]{4}'
        [PSCustomObject]@{
            Port = $fields.port
            Description = $fields.description
            HardwareId = $fields.hwid
            Safe = (-not $bluetooth) -and $usb
            Safety = if ($bluetooth) { 'unsafe: Bluetooth/BTHENUM' }
                     elseif (-not $usb) { 'unsafe: no USB/VID evidence' }
                     else { 'USB candidate' }
        }
    }
}

function Assert-SafePort {
    if ([string]::IsNullOrWhiteSpace($Port) -or $Port -notmatch '^COM[1-9][0-9]*$') {
        throw 'Upload and Monitor require an explicit exact COM port, for example -Port COM7.'
    }
    $matches = @(Get-Devices | Where-Object { $_.Port -ieq $Port })
    if ($matches.Count -ne 1) { throw "Port $Port is not uniquely present in current enumeration." }
    if (-not $matches[0].Safe) { throw "Port $Port is unsafe: $($matches[0].Safety)." }
}

$projectRoot = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $projectRoot
try {
    $script:Pio = Resolve-Pio
    switch ($Task) {
        'Build' { Invoke-Pio -PioArguments @('run', '-e', 'max86141_test') }
        'Devices' { Get-Devices | Format-Table Port, Description, HardwareId, Safety -AutoSize }
        'Upload' {
            Assert-SafePort
            Invoke-Pio -PioArguments @('run', '-e', 'max86141_test')
            # A build can take long enough for a USB device to disappear or change.
            Assert-SafePort
            Invoke-Pio -PioArguments @('run', '-e', 'max86141_test', '--target', 'upload', '--upload-port', $Port)
        }
        'Monitor' {
            Assert-SafePort
            Invoke-Pio -PioArguments @('device', 'monitor', '-e', 'max86141_test', '--port', $Port)
        }
    }
}
catch {
    Write-Error -Message $_.Exception.Message -ErrorAction Continue
    exit 1
}
finally {
    Pop-Location
}
