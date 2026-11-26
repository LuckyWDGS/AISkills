[CmdletBinding()]param([Parameter(Mandatory)][string]$Build,[Parameter(Mandatory)][string]$Digest)
$ErrorActionPreference='Stop'
$root=Join-Path $env:ProgramFiles 'ClaudeNetworkGuard'
$watch='ClaudeNetworkGuard-Watch'
$guest='ClaudeNetworkGuard-Guest'
if(!([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){throw 'Requires Windows UAC elevation'}
$stage=Join-Path $root ('repair-'+[guid]::NewGuid().ToString('N'))
$null=New-Item -ItemType Directory -Path $stage
$log=Join-Path $root 'repair.log'
function Entry([string]$message){Add-Content -LiteralPath $log -Value ([datetime]::UtcNow.ToString('o')+' '+$message)}
try{
    $mf=Join-Path $stage 'repair.json'
    [IO.File]::Copy((Join-Path $Build 'repair.json'),$mf)
    if((Get-FileHash -LiteralPath $mf).Hash -ne $Digest){throw 'Repair manifest has changed.'}
    $files=Get-Content -LiteralPath $mf -Raw|ConvertFrom-Json
    $allowed=@('ClaudeNetWatch.dll','Test-Guard.ps1','GuestInventory.ps1','Remove.ps1','Reload-FlClash.ps1')
    if($files.Count -ne $allowed.Count){throw 'Invalid repair manifest.'}
    foreach($name in $allowed){
        $entry=@($files|Where-Object {$_.name -ceq $name})
        if($entry.Count -ne 1){throw 'Missing repair component.'}
        $safe=Join-Path $stage $name
        [IO.File]::Copy((Join-Path $Build $name),$safe)
        if((Get-FileHash -LiteralPath $safe).Hash -ne $entry[0].sha256){throw 'Repair component digest mismatch.'}
    }
    $liveExe=Join-Path $root 'ClaudeNetWatch.exe'
    $action=(Get-ScheduledTask -TaskName $watch).Actions
    if($action.Execute -ne $liveExe){throw 'Unexpected task action.'}
    Stop-ScheduledTask -TaskName $watch
    Stop-ScheduledTask -TaskName $guest
    $until=(Get-Date).AddSeconds(12)
    do{
        $active=@(Get-Process -Name 'ClaudeNetWatch' -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq $liveExe})
        if($active.Count){Start-Sleep -Milliseconds 300}
    }while($active.Count -and (Get-Date) -lt $until)
    if($active.Count){throw 'An installed observer is still running.'}
    foreach($name in 'ClaudeNetworkWatch','ClaudeNetworkWatch-Test'){& "$env:WINDIR\System32\logman.exe" stop $name -ets 2>&1 | Out-Null}
    foreach($name in $allowed){
        $dest=Join-Path $root $name
        if([IO.File]::Exists($dest)){[IO.File]::Replace((Join-Path $stage $name),$dest,(Join-Path $stage ($name+'.prev')))}
        else{[IO.File]::Move((Join-Path $stage $name),$dest)}
    }
    $when=[datetime]::UtcNow.AddSeconds(-1)
    Start-ScheduledTask -TaskName $guest
    Start-ScheduledTask -TaskName $watch
    $until=(Get-Date).AddSeconds(18)
    $status=Join-Path $root 'Logs/status.json'
    do{
        Start-Sleep -Milliseconds 350
        $heartbeat=(Get-Content -Raw -LiteralPath $status|ConvertFrom-Json)
    }while(([datetime]$heartbeat.started).ToUniversalTime() -lt $when -and (Get-Date) -lt $until)
    if(([datetime]$heartbeat.started).ToUniversalTime() -lt $when){throw 'The new monitor did not publish a heartbeat.'}
    Entry 'New monitor started.'
    & (Join-Path $root 'Test-Guard.ps1')
    [IO.File]::WriteAllText((Join-Path $root 'installed.ok'),[datetime]::UtcNow.ToString('o'))
    Entry 'Synthetic test passed.'
}catch{
    Entry ($_.Exception.Message+' line '+$_.InvocationInfo.ScriptLineNumber)
    exit 1
}finally{
    if((Get-ScheduledTask -TaskName $watch).State -eq 'Ready'){Start-ScheduledTask -TaskName $watch}
}
