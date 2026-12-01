param([string]$KeyFile)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

try {
    if ([string]::IsNullOrWhiteSpace($PSScriptRoot)) {
        throw 'Run the saved INSTALL_SERVER.ps1 file; do not paste its contents into PowerShell.'
    }
    $serverScript = Join-Path $PSScriptRoot 'server-update.zip'
    $manifestPath = Join-Path $PSScriptRoot 'SHA256.json'
    if (-not (Test-Path -LiteralPath $serverScript) -or -not (Test-Path -LiteralPath $manifestPath)) {
        throw 'Extract the complete ZIP before running START_INSTALL.cmd.'
    }
    $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    $expectedHash = $manifest.server_update_zip
    $actualHash = (Get-FileHash -LiteralPath $serverScript -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actualHash -ne $expectedHash) { throw 'Installer checksum mismatch. Extract a fresh copy.' }
    $ssh = (Get-Command ssh.exe -ErrorAction Stop).Source
    $scp = (Get-Command scp.exe -ErrorAction Stop).Source
    if ([string]::IsNullOrWhiteSpace($KeyFile)) {
        Add-Type -AssemblyName System.Windows.Forms
        $picker = New-Object System.Windows.Forms.OpenFileDialog
        $picker.Title = 'Select your existing Mumbai Lightsail SSH private key (.pem)'
        $picker.Filter = 'SSH private key (*.pem;*.key)|*.pem;*.key|All files (*.*)|*.*'
        $picker.InitialDirectory = Join-Path $env:USERPROFILE 'Downloads'
        if ($picker.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) { throw 'No SSH key selected.' }
        $KeyFile = $picker.FileName
        $picker.Dispose()
    }
    $KeyFile = (Resolve-Path -LiteralPath $KeyFile).Path
    if (-not (Test-Path -LiteralPath $KeyFile -PathType Leaf)) { throw 'SSH private key file not found.' }
    $target = 'ubuntu@13.202.57.142'
    $remoteScript = '/home/ubuntu/sands_payroll_mobile_layout.zip'
    Write-Host 'Uploading the mobile payroll layout fix...'
    & $scp -i $KeyFile -o ConnectTimeout=15 $serverScript "${target}:$remoteScript"
    if ($LASTEXITCODE -ne 0) { throw 'Upload failed. No hosting change was started.' }
    $remoteHashOutput = & $ssh -i $KeyFile -o ConnectTimeout=15 $target "sha256sum $remoteScript"
    if ($LASTEXITCODE -ne 0) { throw 'Unable to verify the uploaded installer.' }
    $remoteHash = (($remoteHashOutput -join "`n").Trim() -split '\s+')[0]
    if ($remoteHash -ne $expectedHash) { throw 'Server installer checksum mismatch; stopped.' }
    Write-Host 'Installing the verified mobile payroll layout fix...'
    & $ssh -i $KeyFile -o ConnectTimeout=15 -o ServerAliveInterval=30 -o ServerAliveCountMax=3 $target "python3 -m zipfile -e $remoteScript /home/ubuntu/sands_payroll_mobile_layout_v2 && python3 -u /home/ubuntu/sands_payroll_mobile_layout_v2/install.py"
    if ($LASTEXITCODE -ne 0) { throw 'The update did not finish successfully. Keep the error and backup path above.' }
    Write-Host ''
    Write-Host 'Installation completed. Open https://app.sandssoftware.in/login and press Ctrl+F5.'
    Write-Host 'Refresh the mobile Workspace and open Payroll. Swipe inside wide tables to see every column and action.'
    Write-Host 'No APK rebuild is required for these server and website changes.'
    exit 0
} catch {
    Write-Host ''
    Write-Host ('UPDATE STOPPED: ' + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
