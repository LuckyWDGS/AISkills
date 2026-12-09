[CmdletBinding()]param()
$ErrorActionPreference='Stop'
if(!([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){throw 'Run this rollback as Windows administrator'}
foreach($n in 'ClaudeNetworkGuard-Watch','ClaudeNetworkGuard-Guest','ClaudeNetworkGuard-Routes') {
    $task=Get-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue
    if($task){Stop-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue;Unregister-ScheduledTask -TaskName $n -Confirm:$false}
}
$r=@(Get-NetFirewallRule -PolicyStore PersistentStore -Group 'ClaudeNetworkGuard.Host.v1' -ErrorAction SilentlyContinue)
foreach($rule in $r){$rule | Remove-NetFirewallRule}
$dns=Get-DnsClientNrptRule | Where-Object {$_.DisplayName -eq 'ClaudeNetworkGuard DNS v1' -and $_.Comment -eq 'ClaudeNetworkGuard local AI DNS'}
foreach($rule in $dns){Remove-DnsClientNrptRule -Name $rule.Name -Force}
$stamp=Join-Path (Join-Path $env:ProgramFiles 'ClaudeNetworkGuard') 'user-policy.json'
if(Test-Path -LiteralPath $stamp){
    $owner=Get-Content -Raw -LiteralPath $stamp | ConvertFrom-Json
    $key="Registry::HKEY_USERS\$($owner.sid)\Software\Policies\Claude"
    if((Get-ItemPropertyValue -LiteralPath $key -Name egressProxyUrl -ErrorAction SilentlyContinue) -eq $owner.url){
        Remove-ItemProperty -LiteralPath $key -Name egressProxyUrl
    }
}
# Explicitly stop only the realtime sessions opened by this monitor.
foreach($session in 'ClaudeNetworkWatch','ClaudeNetworkWatch-Test'){& logman stop $session -ets 2>$null | Out-Null}
'Removed ClaudeNetworkGuard tasks and firewall rules. Local logs remain available.'
