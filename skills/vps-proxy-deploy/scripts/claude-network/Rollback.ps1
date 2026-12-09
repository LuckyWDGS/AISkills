[CmdletBinding()]param()
$ErrorActionPreference='Stop'
$admin=([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if($admin){throw 'Start this script as the desktop user. It requests UAC for the protected Windows rules.'}
$root=Join-Path $env:ProgramFiles 'ClaudeNetworkGuard'
$userRoot=Join-Path $env:LOCALAPPDATA 'ClaudeNetworkGuard'
. (Join-Path $userRoot 'UserRuntime.ps1')
$py=Get-GuardPython
$windowsPS=Join-Path $env:WINDIR 'System32/WindowsPowerShell/v1.0/powershell.exe'
function RunAdmin([string]$script,[string]$params=''){
    $argsLine='-NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File "'+(Join-Path $root $script)+'" '+$params
    $p=Start-Process -FilePath $windowsPS -ArgumentList $argsLine -Verb RunAs -WindowStyle Hidden -PassThru
    $p.WaitForExit()
    if($p.ExitCode){throw "Protected step failed: $script"}
}
RunAdmin 'Remove.ps1'
Push-Location -LiteralPath $userRoot
try{
    & $py.Trim() -B (Join-Path $userRoot 'FlClashPolicy.py') remove
    if($LASTEXITCODE){throw 'Local profile rollback failed.'}
    & $py.Trim() -B (Join-Path $userRoot 'LocalController.py') remove
    if($LASTEXITCODE){throw 'Local controller rollback failed.'}
}finally{Pop-Location}
if((Get-Process -Name FlClash -ErrorAction SilentlyContinue) -and !(Get-Process -Name Claude -ErrorAction SilentlyContinue)){
    RunAdmin 'Reload-FlClash.ps1' '-ExpectedPath "E:\Apps\FlClash\FlClash.exe"'
}else{'The local FlClash changes take effect on its next restart.'}
'Removed Windows and local FlClash policies. Recorded logs remain available.'
