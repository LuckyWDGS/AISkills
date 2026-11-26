[CmdletBinding()]param([Parameter(Mandatory)][string[]]$Domains)
$ErrorActionPreference='Stop'
$label='ClaudeNetworkGuard DNS v1'
$names=@(foreach($h in (($Domains -join ',') -split ',')){
    if($h -notmatch '^[a-z0-9-]+(\.[a-z0-9-]+)+$'){throw 'Invalid DNS namespace.'}
    $h;'.'+$h
})
$existing=@(Get-DnsClientNrptRule)
if($existing|Where-Object {$_.DisplayName -eq $label}){throw 'The local DNS rule already exists.'}
foreach($other in $existing){if(@($other.Namespace | Where-Object {$_ -in $names}).Count){throw 'An existing DNS policy owns this namespace.'}}
$start=[DateTime]::UtcNow
Stop-ScheduledTask -TaskName 'ClaudeNetworkGuard-Routes'
Start-Sleep -Milliseconds 700
Start-ScheduledTask -TaskName 'ClaudeNetworkGuard-Routes'
$path=Join-Path $env:LOCALAPPDATA 'ClaudeNetworkGuard/Logs/route-status.json'
$until=(Get-Date).AddSeconds(15)
do{
    Start-Sleep -Milliseconds 350
    $status=Get-Content -LiteralPath $path -Raw|ConvertFrom-Json
}while(($status.localDns -ne 'ready' -or ([datetime]$status.utc).ToUniversalTime() -lt $start) -and (Get-Date) -lt $until)
if($status.localDns -ne 'ready'){throw 'The local DNS endpoint is unavailable.'}
$test=@(Resolve-DnsName api.anthropic.com -Server 127.0.0.2 -Type A -DnsOnly -NoHostsFile -ErrorAction Stop | Where-Object {$_.IPAddress -like '198.18.*' -or $_.IPAddress -like '198.19.*'})
if(!$test.Count){throw 'Local DNS did not return a FlClash fake IP.'}
$null=Add-DnsClientNrptRule -Namespace $names -NameServers '127.0.0.2' -DisplayName $label -Comment 'ClaudeNetworkGuard local AI DNS'
