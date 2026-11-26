[CmdletBinding()]param([switch]$Watch)
$ErrorActionPreference='Stop'
function Get-GuardPython {
    $configured=(Get-Content -LiteralPath (Join-Path $PSScriptRoot 'python-path.txt') -Raw).Trim()
    if([IO.File]::Exists($configured)){return $configured}
    $packages=@(Get-AppxPackage -Name 'OpenAI.CodexPrimaryRuntime*' |Where-Object PublisherId -eq '3k8sg7r9htsxt'|Sort-Object @{Expression={[version]$_.Version};Descending=$true})
    foreach($pkg in $packages){
        $candidate=Join-Path $pkg.InstallLocation 'dependencies/python/python.exe'
        if([IO.File]::Exists($candidate)){return $candidate}
    }
    throw 'The local Python runtime is unavailable.'
}
if($Watch){
    $python=Get-GuardPython
    & $python -B (Join-Path $PSScriptRoot 'RouteWatch.py')
    exit $LASTEXITCODE
}
