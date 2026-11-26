[CmdletBinding()]param([Parameter(Mandatory)][string]$ExpectedPath)
$ErrorActionPreference='Stop'
$here=[Diagnostics.Process]::GetCurrentProcess().SessionId
$clients=@(Get-Process -Name FlClash -ErrorAction SilentlyContinue | Where-Object {$_.SessionId -eq $here})
if($clients.Count -ne 1 -or $clients[0].Path -ne $ExpectedPath){throw 'The current FlClash GUI did not match the installed path.'}
if(Get-Process -Name Claude -ErrorAction SilentlyContinue){throw 'Claude is active. Reload after its current session.'}
$client=$clients[0]
Stop-Process -Id $client.Id -ErrorAction Stop
if(!$client.WaitForExit(8000)){throw 'FlClash did not exit.'}
# Restart in the same desktop session so the controller reconnects to its helper.
Start-Process -FilePath $ExpectedPath -WorkingDirectory ([IO.Path]::GetDirectoryName($ExpectedPath)) -WindowStyle Hidden
