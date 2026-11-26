[CmdletBinding()]param([switch]$WatchRecovery)
$ErrorActionPreference='Stop'
$root=Join-Path $env:ProgramFiles 'ClaudeNetworkGuard'
$exe='E:\Apps\FlClash\FlClash.exe'
$coreExe='E:\Apps\FlClash\FlClashCore.exe'
$result=[ordered]@{utc=[datetime]::UtcNow.ToString('o')}
if(Get-Process -Name Claude -ErrorAction SilentlyContinue){throw 'An active Claude session is in use.'}
$hostState=Get-Content -LiteralPath (Join-Path $root 'Logs/status.json') -Raw | ConvertFrom-Json
$guestState=Get-Content -LiteralPath (Join-Path $root 'Logs/guest-state.json') -Raw|ConvertFrom-Json
$knownService=@(Get-Process -Name cowork-svc -ErrorAction SilentlyContinue|Select-Object -ExpandProperty Id)
if((Get-Date).ToUniversalTime()-([datetime]$hostState.utc).ToUniversalTime() -gt [timespan]::FromSeconds(40) -or @($hostState.trackedPids |Where-Object {$_ -notin $knownService}).Count -or $guestState.states -notcontains 'compute-service-inactive'){throw 'Live children or guest coverage prevents this outage test.'}
$client=@(Get-Process -Name FlClash|Where-Object {$_.Path -eq $exe -and $_.SessionId -eq [Diagnostics.Process]::GetCurrentProcess().SessionId})
$core=@(Get-Process -Name FlClashCore|Where-Object {$_.Path -eq $coreExe})
if($client.Count -ne 1 -or $core.Count -ne 1){throw 'FlClash process identity changed.'}
function CanConnect([int]$port){
    $tcp=[Net.Sockets.TcpClient]::new()
    try{$tcp.Connect('127.0.0.1',$port);return $true}catch{return $false}finally{$tcp.Dispose()}
}
if(!(CanConnect 17891)){throw 'The AI entrance was already unavailable.'}
try{
    Stop-Process -Id $client[0].Id -ErrorAction Stop
    if(!$client[0].WaitForExit(4000)){throw 'GUI did not exit.'}
    if(!$core[0].WaitForExit(1800)){
        if($core[0].Path -ne $coreExe){throw 'Core identity changed.'}
        Stop-Process -Id $core[0].Id -ErrorAction Stop
        if(!$core[0].WaitForExit(4000)){throw 'Core did not exit.'}
    }
    $result.aiEntranceClosed=!(CanConnect 17891)
    $result.ordinaryEntranceClosed=!(CanConnect 7890)
    $hostname='guard-'+[guid]::NewGuid().ToString('N')+'.claude.ai'
    $lookup=@(Resolve-DnsName $hostname -Type A -DnsOnly -NoHostsFile -QuickTimeout -ErrorAction SilentlyContinue|Where-Object {$_.IPAddress})
    $result.aiDnsFailed=$lookup.Count -eq 0
    $route=@(Find-NetRoute -RemoteIPAddress 223.5.5.5 | Where-Object {$_.InterfaceAlias} | Select-Object -First 1)
    $physical=@(Get-NetAdapter -Physical|Select-Object -ExpandProperty Name)
    $result.domesticRoutePhysical=($route.Count -gt 0 -and $route[0].InterfaceAlias -in $physical)
    $os=Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'
    $result.systemStillPointsAtDeadProxy=([bool]$os.ProxyEnable -and $os.ProxyServer -eq '127.0.0.1:7890')
    if($WatchRecovery){
        $until=(Get-Date).AddSeconds(25)
        do{
            Start-Sleep -Milliseconds 400
            $up=(CanConnect 17891) -and (CanConnect 7890) -and (CanConnect 9090)
        }while(!$up -and (Get-Date) -lt $until)
        $result.automaticallyRestored=$up
        $result.secondsSinceStart=[math]::Round(([DateTime]::UtcNow-([datetime]$result.utc).ToUniversalTime()).TotalSeconds,1)
    }
}catch{$result.error=$_.Exception.Message}
finally{
    if(!(Get-Process -Name FlClash -ErrorAction SilentlyContinue)){Start-Process -FilePath $exe -WorkingDirectory ([IO.Path]::GetDirectoryName($exe)) -WindowStyle Hidden}
    $until=(Get-Date).AddSeconds(22)
    do{Start-Sleep -Milliseconds 400;$up=(CanConnect 17891) -and (CanConnect 7890) -and (CanConnect 9090)}while(!$up -and (Get-Date) -lt $until)
    $result.restored=$up
    $name=if($WatchRecovery){'core-recovery-test.json'}else{'outage-test.json'}
    [IO.File]::WriteAllText((Join-Path $root $name),($result|ConvertTo-Json))
}
if(!$result.restored -or !$result.aiEntranceClosed -or !$result.aiDnsFailed -or $result.error -or ($WatchRecovery -and !$result.automaticallyRestored)){exit 1}
