[CmdletBinding()]param()
$ErrorActionPreference='Stop'
$root=Join-Path $env:ProgramFiles 'ClaudeNetworkGuard'
$exe=Join-Path $root 'ClaudeNetWatch.exe'
$test=Join-Path (Join-Path $root 'SelfTest') ([guid]::NewGuid().ToString('N'))
$null=New-Item -ItemType Directory -Path $test
$pilotRule='ClaudeNetworkGuard-Pilot-'+[guid]::NewGuid().ToString('N')
$observer=$null
$createdRule=$false
$result=[ordered]@{utc=[datetime]::UtcNow.ToString('o');passed=$false;folder=$test}
try {
    $observer=Start-Process $exe -ArgumentList ('watch "'+$test+'" "'+$exe+'"') -WindowStyle Hidden -PassThru
    $until=(Get-Date).AddSeconds(18)
    $status=Join-Path $test 'status.json'
    while(!(Test-Path -LiteralPath $status) -and !$observer.HasExited -and (Get-Date) -lt $until){Start-Sleep -Milliseconds 200}
    if(!(Test-Path -LiteralPath $status)){throw 'The test observer did not start.'}
    & $exe probe 7890
    if($LASTEXITCODE){throw 'The localhost test probe failed.'}
    Start-Sleep -Seconds 4
    $rows=@(Get-ChildItem -LiteralPath $test -Filter 'traffic-*.jsonl' | Get-Content | ForEach-Object {$_|ConvertFrom-Json})
    $rootIds=@($rows | Where-Object {$_.kind -eq 'process' -and $_.data.owner -eq 'test-root'} | ForEach-Object {$_.data.pid})
    $childIds=@($rows | Where-Object {$_.kind -eq 'process' -and $_.data.owner -eq 'test-child' -and $_.data.parent -in $rootIds} | ForEach-Object {$_.data.pid})
    $flows=@($rows | Where-Object {$_.kind -eq 'outbound'} | ForEach-Object {$_.data.flow})
    $result.tcp=@($flows | Where-Object {$_.Pid -in $rootIds -and $_.Proto -eq 'tcp' -and $_.Remote -eq '127.0.0.1' -and $_.Port -eq 7890}).Count
    $result.childUdp=@($flows | Where-Object {$_.Pid -in $childIds -and $_.Proto -eq 'udp' -and $_.Remote -eq '127.0.0.1' -and $_.Port -eq 9}).Count
    $result.dns=@($rows | Where-Object {$_.kind -eq 'dns' -and $_.data.pid -in $rootIds -and $_.data.host -like 'localhost*'}).Count
    if(!$result.tcp -or !$result.childUdp){throw 'Expected parent TCP and child UDP records are missing.'}
    $reference=Get-NetFirewallRule -PolicyStore ActiveStore -Name 'ClaudeNetworkGuard-Source-app1'
    $outside=@(($reference|Get-NetFirewallAddressFilter).LocalAddress)
    $gateway=(Get-NetIPConfiguration | Where-Object {$_.IPv4DefaultGateway -and $_.NetAdapter.HardwareInterface -eq $true} | Select-Object -First 1).IPv4DefaultGateway.NextHop
    if(!$gateway){throw 'No physical gateway for the local firewall test.'}
    $null=New-NetFirewallRule -Name $pilotRule -DisplayName $pilotRule -Program $exe -LocalAddress $outside -Direction Outbound -Action Block -Enabled True -Profile Any
    $createdRule=$true
    & $exe probe-deny $gateway | Out-Null
    $result.directDenied=($LASTEXITCODE -eq 0)
    if(!$result.directDenied){throw 'The direct TCP probe did not receive Windows AccessDenied.'}
    $nicRule=$pilotRule+'-NIC'
    $physical=@(Get-NetAdapter -Physical|Select-Object -ExpandProperty Name)
    $null=New-NetFirewallRule -Name $nicRule -DisplayName $nicRule -Program $exe -InterfaceAlias $physical -Direction Outbound -Action Block -Profile Any
    $udpSource=& $exe probe-deny-udp $gateway
    $udpError=$LASTEXITCODE
    $result.directUdp443Denied=($udpError -eq 0)
    if(!$result.directUdp443Denied){
        $xml=Join-Path $test 'udp-wfp.xml'
        Start-Sleep -Milliseconds 700
        & "$env:WINDIR\System32\netsh.exe" wfp show netevents ("file="+$xml) protocol=17 ("remoteaddr="+$gateway) remoteport=443 ("localport="+$udpSource) ("appid="+$exe) timewindow=30 | Out-Null
        if(Test-Path -LiteralPath $xml){
            [xml]$eventsXml=Get-Content -Raw -LiteralPath $xml
            $drops=@($eventsXml.netEvents.item | Where-Object {
                $_.type -in 'FWPM_NET_EVENT_TYPE_CLASSIFY_DROP','FWPM_NET_EVENT_TYPE_PUBLIC_CLASSIFY_DROP' -and
                $_.header.localPort -eq $udpSource -and $_.header.remotePort -eq 443 -and
                $_.internalFields.InnerText.Contains($pilotRule) -and $_.internalFields.InnerText.Contains('FWP_ACTION_BLOCK')
            })
            $result.directUdp443Denied=$drops.Count -gt 0
        }
    }
    if(!$result.directUdp443Denied){throw 'No Windows deny result or matching WFP UDP drop was observed.'}
    $result.udp6Captured=@($flows | Where-Object {$_.Pid -in $childIds -and $_.Proto -eq 'udp' -and $_.Remote -eq '::1'}).Count -gt 0
    $result.passed=$true
}catch{
    $result.error=$_.Exception.Message
}finally{
    if($createdRule){Remove-NetFirewallRule -Name $pilotRule}
    if($nicRule){Get-NetFirewallRule -Name $nicRule -ErrorAction SilentlyContinue | Remove-NetFirewallRule}
    if($observer -and !$observer.HasExited){$observer.Kill();$observer.WaitForExit()}
    & "$env:WINDIR\System32\logman.exe" stop 'ClaudeNetworkWatch-Test' -ets 2>&1 | Out-Null
    [IO.File]::WriteAllText((Join-Path $root 'self-test.json'),($result|ConvertTo-Json),[Text.UTF8Encoding]::new($false))
}
if(!$result.passed){throw $result.error}
