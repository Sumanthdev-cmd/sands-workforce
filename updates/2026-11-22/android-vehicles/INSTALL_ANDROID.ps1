param([string]$AndroidPath)
$ErrorActionPreference='Stop'
try {
 if (-not $AndroidPath) {
  Add-Type -AssemblyName System.Windows.Forms
  $picker=New-Object System.Windows.Forms.FolderBrowserDialog
  $known=Join-Path $env:USERPROFILE 'Desktop\Admin_app\SandS_Android_Payroll_Preview_Fix\SandS_Android_Payroll_Preview_Fix\SandSWorkforceAndroid'
  if (Test-Path -LiteralPath $known) {$picker.SelectedPath=$known}
  $picker.Description='Select your existing Android project folder containing app and BUILD_PILOT.ps1 (usually SandSWorkforceAndroid)'
  if ($picker.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) {throw 'No Android folder selected.'}
  $AndroidPath=$picker.SelectedPath
 }
 if (-not (Test-Path -LiteralPath (Join-Path $AndroidPath 'app\src\main\java\in\sandssoftware\workforce\MainActivity.java'))) {throw 'Choose the Android project folder containing app, not the outer ZIP folder.'}
 $gradle=Get-Content -LiteralPath (Join-Path $AndroidPath 'app\build.gradle') -Raw
 if ($gradle -notmatch '1\.3\.1') {throw 'Select the existing 1.3.1 Payroll Preview Fix project, not the older Recovery project.'}
 $builder=Join-Path $AndroidPath 'BUILD_PILOT.ps1'
 if (-not (Test-Path -LiteralPath $builder)) {throw 'Existing BUILD_PILOT.ps1 is missing. Send your current Android source for review.'}
 $python=Get-Command python.exe -ErrorAction Stop
 & $python.Source (Join-Path $PSScriptRoot 'update_vehicles.py') $AndroidPath
 if ($LASTEXITCODE -ne 0) {throw 'Moving vehicles update stopped. Keep the error above.'}
 Write-Host 'Building with your existing Firebase configuration and signing setup...'
 & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $builder
 if ($LASTEXITCODE -ne 0) {throw 'APK build stopped. Source backup is in design-backups. Send the error above.'}
 Write-Host 'APK built. Install app\build\outputs\apk\debug\app-debug.apk over your existing pilot app.'
 Write-Host 'Do not uninstall or clear app data. If signing differs, stop and retain the original signing key.'
} catch {Write-Host $_.Exception.Message -ForegroundColor Red;exit 1}
