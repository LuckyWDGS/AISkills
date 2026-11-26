[CmdletBinding()]param([Parameter(Mandatory)][string]$Build,[Parameter(Mandatory)][string]$UserSid)
$ErrorActionPreference='Stop'
if(!([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){throw 'Requires Windows UAC elevation'}
if($UserSid -notmatch '^S-1-5-21-(\d+-){3}\d+$'){throw 'Invalid user SID'}
$root=Join-Path ([Environment]::GetFolderPath('ProgramFiles')) 'ClaudeNetworkGuard'
$group='ClaudeNetworkGuard.Host.v1'
$watchTask='ClaudeNetworkGuard-Watch'
$guestTask='ClaudeNetworkGuard-Guest'
$windowsPS=Join-Path $env:WINDIR 'System32/WindowsPowerShell/v1.0/powershell.exe'
if(Test-Path -LiteralPath $root){throw 'Existing deployment detected. Keep it intact; use its rollback before reinstalling.'}
foreach($task in @($watchTask,$guestTask)){if(Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue){throw 'Task name in use'}}
if(Get-NetFirewallRule -Group $group -ErrorAction SilentlyContinue){throw 'Firewall group already in use'}
$null=New-Item -ItemType Directory -Path $root
$icacls=Join-Path $env:WINDIR 'System32/icacls.exe'
& $icacls $root /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)(F)' '*S-1-5-32-544:(OI)(CI)(F)' ("*"+$UserSid+':(OI)(CI)(RX)') | Out-Null
if($LASTEXITCODE){throw 'Could not secure installation directory'}
& $icacls $root /setowner '*S-1-5-32-544' | Out-Null
if($LASTEXITCODE){throw 'Could not set administrator ownership'}
$logs=Join-Path $root 'Logs'
$null=New-Item -ItemType Directory -Path $logs
$phase='copy'
function Report([string]$text){Add-Content -LiteralPath (Join-Path $root 'install.log') -Value ([DateTime]::UtcNow.ToString('o')+' '+$text)}
try {
    $manifest=Get-Content -LiteralPath (Join-Path $Build 'manifest.json') -Raw | ConvertFrom-Json
    foreach($file in $manifest) {
        $rel=$file.name
        if($rel -notmatch '^[a-zA-Z0-9._/ -]+$' -or $rel -match '\.\.' -or [IO.Path]::IsPathRooted($rel)){throw 'Invalid build manifest path'}
        $source=Join-Path $Build $rel
        $destination=Join-Path $root $rel
        $null=New-Item -ItemType Directory -Path ([IO.Path]::GetDirectoryName($destination)) -Force
        [IO.File]::Copy($source,$destination,$false)
        if((Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash -ne $file.sha256){throw 'Build hash mismatch'}
    }
    $phase='firewall'
    $pkg=Get-AppxPackage -User $UserSid -Name 'AnthropicPBC.Claude' | Select-Object -First 1
    if(!$pkg -or $pkg.PackageFamilyName -ne 'AnthropicPBC.Claude_fnn82j28hfe8t'){throw 'Unexpected Claude package identity'}
    $tun=@(Get-NetIPAddress -InterfaceAlias 'FlClash' -AddressFamily IPv4 | Where-Object {$_.AddressState -eq 'Preferred'})
    if($tun.Count -ne 1 -or $tun[0].IPAddress -ne '198.18.0.1'){throw 'Check FlClash tunnel address before installing the exception'}
    $nic=Get-NetAdapter -Name 'FlClash'
    if($nic.InterfaceDescription -notlike '*Meta*'){throw 'Unexpected tunnel interface'}
    # Permit local-source loopback and the verified TUN source. Every other
    # IPv4/IPv6 source is blocked, including on adapters attached in the future.
    $outside=@('0.0.0.0-126.255.255.255','128.0.0.0-198.18.0.0','198.18.0.2-255.255.255.255','::2-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff')
    $base=@{Group=$group;Direction='Outbound';Action='Block';Enabled='True';Profile='Any';Protocol='Any';PolicyStore='PersistentStore'}
    $physical=@(Get-NetAdapter -Physical | Select-Object -ExpandProperty Name)
    function Add-Identity([string]$Name,[hashtable]$Identity) {
        New-NetFirewallRule @base @Identity -Name ("ClaudeNetworkGuard-Source-"+$Name) -DisplayName ("Claude network guard - "+$Name+" by source") -LocalAddress $outside | Out-Null
        if($physical.Count){New-NetFirewallRule @base @Identity -Name ("ClaudeNetworkGuard-NIC-"+$Name) -DisplayName ("Claude network guard - "+$Name+" physical interfaces") -InterfaceAlias $physical | Out-Null}
    }
    $applications=@(Get-ChildItem -LiteralPath (Join-Path $pkg.InstallLocation 'app') -Recurse -File -Filter '*.exe')
    $i=0
    foreach($file in $applications){$i++; Add-Identity ("app"+$i) @{Program=$file.FullName}}
    Add-Identity 'Cowork-service' @{Service='CoworkVMServiceStore'}
    # Full-trust MSIX programs may also need the path rules above.
    $stable=$false
    try {Add-Identity 'package' @{PackageFamilyName=$pkg.PackageFamilyName}; $stable=$true}
    catch {Report ('Package-family rule unavailable: '+$_.Exception.Message)}
    $phase='tasks'
    $exe=Join-Path $root 'ClaudeNetWatch.exe'
    $settings=New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 50 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
    $principal=New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
    $watchAction=New-ScheduledTaskAction -Execute $exe -Argument ('watch "'+$logs+'"') -WorkingDirectory $root
    $null=Register-ScheduledTask -TaskName $watchTask -Action $watchAction -Trigger (New-ScheduledTaskTrigger -AtStartup) -Principal $principal -Settings $settings
    $guestAction=New-ScheduledTaskAction -Execute $windowsPS -Argument ('-NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -WindowStyle Hidden -File "'+(Join-Path $root 'GuestInventory.ps1')+'"') -WorkingDirectory $root
    $minute=New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 1)
    $null=Register-ScheduledTask -TaskName $guestTask -Action $guestAction -Trigger $minute -Principal $principal -Settings $settings
    Start-ScheduledTask -TaskName $guestTask
    Start-ScheduledTask -TaskName $watchTask
    $phase='self-test'
    $deadline=(Get-Date).AddSeconds(20)
    $statusFile=Join-Path $logs 'status.json'
    while(!(Test-Path -LiteralPath $statusFile) -and (Get-Date) -lt $deadline){Start-Sleep -Milliseconds 400}
    if(!(Test-Path -LiteralPath $statusFile)){throw 'ETW monitor produced no heartbeat'}
    & (Join-Path $root 'Test-Guard.ps1')
    $rules=@(Get-NetFirewallRule -PolicyStore ActiveStore -Group $group -ErrorAction Stop)
    Report ("installed version="+$pkg.Version+" paths="+$i+" packageFamily="+$stable+" activeRules="+$rules.Count)
    [IO.File]::WriteAllText((Join-Path $root 'installed.ok'),[datetime]::UtcNow.ToString('o'))
} catch {
    Report ($phase+': '+$_.Exception.Message+' at line '+$_.InvocationInfo.ScriptLineNumber)
    # Keep each installed safeguard while the failure is diagnosed. The exact
    # rollback is copied before deployment and only removes our named objects.
    exit 1
}
