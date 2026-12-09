[CmdletBinding()]param([Parameter(Mandatory)][string]$Pythonw,[Parameter(Mandatory)][string]$UserFolder,[Parameter(Mandatory)][string]$Sid)
$ErrorActionPreference='Stop'
$identity=[Security.Principal.WindowsIdentity]::GetCurrent()
if($identity.User.Value -ne $Sid){throw 'Run as the original desktop user with UAC.'}
$root=Join-Path $env:ProgramFiles 'ClaudeNetworkGuard'
$stamp=Join-Path $root 'user-policy.json'
$key='HKCU:\Software\Policies\Claude'
$machine='HKLM:\Software\Policies\Claude'
$url='http://127.0.0.1:17891'
$taskName='ClaudeNetworkGuard-Routes'
if(!(Test-Path -LiteralPath $stamp)){
    foreach($k in @($machine,$key)){
        if(Test-Path -LiteralPath $k){
            foreach($n in 'egressProxyUrl','egressProxyPacUrl'){
                if($null -ne (Get-Item -LiteralPath $k).GetValue($n,$null)){throw 'An existing managed proxy policy requires manual review.'}
            }
        }
    }
    if(Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue){throw 'Task name is already in use.'}
    $owned=[ordered]@{sid=$Sid;keyCreated=(!(Test-Path -LiteralPath $key));url=$url}
    [IO.File]::WriteAllText($stamp,($owned|ConvertTo-Json))
}
$proof=Get-Content -Raw -LiteralPath $stamp|ConvertFrom-Json
if($proof.sid -ne $Sid -or $proof.url -ne $url){throw 'Ownership check failed.'}
if(!(Test-Path -LiteralPath $key)){New-Item -Path $key -Force|Out-Null}
New-ItemProperty -LiteralPath $key -Name egressProxyUrl -Value $url -PropertyType String -Force|Out-Null
$principal=New-ScheduledTaskPrincipal -UserId $identity.Name -LogonType Interactive -RunLevel Limited
$launch=Join-Path $UserFolder 'UserRuntime.ps1'
if(!(Test-Path -LiteralPath $launch) -or !(Test-Path -LiteralPath $Pythonw)){throw 'The user-mode launcher or interpreter is unavailable.'}
$psExe=Join-Path $env:WINDIR 'System32/WindowsPowerShell/v1.0/powershell.exe'
$action=New-ScheduledTaskAction -Execute $psExe -Argument ('-NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -WindowStyle Hidden -File "'+$launch+'" -Watch') -WorkingDirectory $UserFolder
$settings=New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 20 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
$trigger=New-ScheduledTaskTrigger -AtLogOn -User $identity.Name
if((Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue).State -eq 'Running'){
    Stop-ScheduledTask -TaskName $taskName
    Start-Sleep -Seconds 1
}
$null=Register-ScheduledTask -TaskName $taskName -Principal $principal -Trigger $trigger -Action $action -Settings $settings -Force
Start-ScheduledTask -TaskName $taskName
