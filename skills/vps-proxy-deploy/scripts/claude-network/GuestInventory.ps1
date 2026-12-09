# Collect only guest endpoints that Windows explicitly associates with Claude/Cowork.
[CmdletBinding()]param()
$ErrorActionPreference='Stop'
$root=Join-Path $env:ProgramFiles 'ClaudeNetworkGuard'
$logs=Join-Path $root 'Logs'
$addresses=@()
$states=@()
$unknown=0
$compute=Get-Service vmcompute -ErrorAction SilentlyContinue
if (!$compute -or $compute.Status -ne 'Running') {
    $states+='compute-service-inactive'
} else {
    $states+='compute-service-active'
    if(Get-Command Get-VMNetworkAdapter -ErrorAction SilentlyContinue) {
        try {
            foreach ($nic in (Get-VMNetworkAdapter -All -ErrorAction Stop)) {
                if ($nic.VMName -match '(?i)claude|cowork|anthropic') {
                    $addresses+=@($nic.IPAddresses)
                    $states+='named-vm-adapter'
                } elseif($nic.VMName) {$unknown++}
            }
        } catch { $states+='hyperv-inventory-unavailable' }
    }
    if(Get-Command Get-HnsEndpoint -ErrorAction SilentlyContinue) {
        try {
            foreach ($ep in (Get-HnsEndpoint -ErrorAction Stop)) {
                if ($ep.Name -match '(?i)claude|cowork|anthropic') {
                    $addresses+=@($ep.IPAddress,$ep.IPv6Address)
                    $states+='named-hns-endpoint'
                } else {$unknown++}
            }
        } catch { $states+='hns-inventory-unavailable' }
    }
}
$verified=@(foreach($a in $addresses) {
    $ip=$null
    if([ipaddress]::TryParse([string]$a,[ref]$ip) -and ![ipaddress]::IsLoopback($ip) -and $ip.ToString() -notin '0.0.0.0','::'){ $ip.ToString() }
})
$data=[ordered]@{utc=[DateTime]::UtcNow.ToString('o');states=@($states | Sort-Object -Unique);addresses=@($verified | Sort-Object -Unique);unattributedCount=$unknown}
$stamp=Join-Path $root 'user-policy.json'
if(Test-Path -LiteralPath $stamp){
    $sid=(Get-Content -LiteralPath $stamp -Raw|ConvertFrom-Json).sid
    # Only release a stranded GUI after its verified core exited abnormally.
    # The limited desktop task relaunches the installed application.
    $faultFile=Join-Path $logs 'flclashcore.exe.fault.json'
    if(Test-Path -LiteralPath $faultFile){
        $age=([DateTime]::UtcNow-(Get-Item -LiteralPath $faultFile).LastWriteTimeUtc).TotalSeconds
        if($age -ge 15 -and $age -lt 110){
            $fault=Get-Content -LiteralPath $faultFile -Raw|ConvertFrom-Json
            $settings=Get-ItemProperty -LiteralPath "Registry::HKEY_USERS\$sid\Software\Microsoft\Windows\CurrentVersion\Internet Settings" -ErrorAction SilentlyContinue
            $listeners=@(Get-NetTCPConnection -State Listen -LocalPort 7890,17891 -ErrorAction SilentlyContinue)
            if($fault.exitStatus -ne 0 -and $settings.ProxyEnable -eq 1 -and $settings.ProxyServer -eq '127.0.0.1:7890' -and !$listeners.Count){
                foreach($ui in Get-Process -Name FlClash -ErrorAction SilentlyContinue){
                    if($ui.Path -ne 'E:\Apps\FlClash\FlClash.exe' -or $ui.StartTime.ToUniversalTime() -ge ([datetime]$fault.utc).ToUniversalTime()){continue}
                    $instance=Get-CimInstance Win32_Process -Filter ("ProcessId="+$ui.Id)
                    if((Invoke-CimMethod -InputObject $instance -MethodName GetOwnerSid).Sid -eq $sid){$ui.Kill()}
                }
            }
        }
    }
    $pkg=Get-AppxPackage -User $sid -Name AnthropicPBC.Claude -ErrorAction SilentlyContinue | Select-Object -First 1
    if($pkg -and $pkg.PackageFamilyName -eq 'AnthropicPBC.Claude_fnn82j28hfe8t'){
        $data.packageVersion=[string]$pkg.Version
        $prefix=([string]$pkg.InstallLocation).TrimEnd('\')+'\'
        $marked=Join-Path $root 'host-inventory.json'
        $prev=if(Test-Path -LiteralPath $marked){Get-Content -LiteralPath $marked -Raw|ConvertFrom-Json}
        if(!$prev -or $prev.location -ne $pkg.InstallLocation){
            $group='ClaudeNetworkGuard.Host.v1'
            $sourceRule=Get-NetFirewallRule -PolicyStore PersistentStore -Name 'ClaudeNetworkGuard-Source-app1'
            $outside=($sourceRule|Get-NetFirewallAddressFilter).LocalAddress
            $phys=@(Get-NetAdapter -Physical|Select-Object -ExpandProperty Name)
            $paths=@(Get-NetFirewallRule -Group $group -PolicyStore PersistentStore|Get-NetFirewallApplicationFilter|ForEach-Object {$_.Program})
            foreach($f in Get-ChildItem -LiteralPath (Join-Path $prefix 'app') -File -Recurse -Filter '*.exe'){
                if($f.FullName -in $paths){continue}
                $sha=[Security.Cryptography.SHA256]::Create()
                try{$hash=[BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($f.FullName))).Replace('-','').Substring(0,20)}finally{$sha.Dispose()}
                $base=@{Group=$group;Direction='Outbound';Action='Block';Enabled='True';Profile='Any';Protocol='Any';Program=$f.FullName}
                $name='ClaudeNetworkGuard-UpdatedSource-'+$hash
                if(!(Get-NetFirewallRule -Name $name -ErrorAction SilentlyContinue)){New-NetFirewallRule @base -Name $name -DisplayName $name -LocalAddress $outside|Out-Null}
                $name='ClaudeNetworkGuard-UpdatedNIC-'+$hash
                if($phys.Count -and !(Get-NetFirewallRule -Name $name -ErrorAction SilentlyContinue)){New-NetFirewallRule @base -Name $name -DisplayName $name -InterfaceAlias $phys|Out-Null}
            }
            $svc=@(Get-CimInstance Win32_Service | Where-Object {$_.PathName -and $_.PathName.IndexOf($prefix,[StringComparison]::OrdinalIgnoreCase) -ge 0} |Select-Object -ExpandProperty Name)
            $inv=[ordered]@{location=$pkg.InstallLocation;services=$svc}
            [IO.File]::WriteAllText($marked,($inv|ConvertTo-Json -Compress))
        }
    }
}
if($verified.Count -and (Get-Command Get-NetNatSession -ErrorAction SilentlyContinue)){
    try{
        $data.nat=@(Get-NetNatSession -ErrorAction Stop | Where-Object {$_.InternalSourceAddress -in $verified} | Select-Object InternalSourceAddress,InternalSourcePort,ExternalDestinationAddress,ExternalDestinationPort,Protocol)
        if($data.nat.Count){
            $day=[DateTime]::UtcNow.ToString('yyyy-MM-dd')
            $journal=Join-Path $logs ("traffic-guest-nat-"+$day+".jsonl")
            if((Test-Path -LiteralPath $journal) -and (Get-Item -LiteralPath $journal).Length -gt 8MB){[IO.File]::Delete($journal+'.1');[IO.File]::Move($journal,$journal+'.1')}
            $row=@{time=$data.utc;kind='guest-nat';data=$data.nat}|ConvertTo-Json -Compress -Depth 4
            [IO.File]::AppendAllText($journal,$row+[Environment]::NewLine)
        }
    }catch{$data.states+=@('nat-inventory-unavailable')}
}
$path=Join-Path $logs 'guest-state.json'
[IO.File]::WriteAllText("$path.new",($data|ConvertTo-Json -Compress),[Text.UTF8Encoding]::new($false))
if([IO.File]::Exists($path)){
    [IO.File]::Replace("$path.new",$path,"$path.previous")
    [IO.File]::Delete("$path.previous")
}else{[IO.File]::Move("$path.new",$path)}
