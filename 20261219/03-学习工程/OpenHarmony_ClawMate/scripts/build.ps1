param(
  [switch]$Sign,
  [string]$DevEco = $env:STARTER_DEVECO,
  [string]$OpenHarmonySdk = $env:OHOS_SDK_HOME
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not $DevEco) {
  $candidates = @('D:\Huawei\DevEco Studio', 'C:\Program Files\Huawei\DevEco Studio')
  $DevEco = $candidates | Where-Object { Test-Path (Join-Path $_ 'tools\hvigor\bin\hvigorw.js') } | Select-Object -First 1
  if (-not $DevEco) { throw 'Set STARTER_DEVECO to the DevEco Studio installation root.' }
}
if (-not $OpenHarmonySdk) {
  $OpenHarmonySdk = Join-Path $env:LOCALAPPDATA 'OpenHarmony\Sdk'
}
if (-not (Test-Path (Join-Path $OpenHarmonySdk '23\ets\oh-uni-package.json'))) {
  throw "OpenHarmony API 23 SDK was not found below $OpenHarmonySdk."
}

$env:NODE_HOME = Join-Path $DevEco 'tools\node'
$env:JAVA_HOME = Join-Path $DevEco 'jbr'
$env:DEVECO_SDK_HOME = $OpenHarmonySdk
$env:OHOS_BASE_SDK_HOME = $OpenHarmonySdk
$env:Path = "$env:NODE_HOME;$env:JAVA_HOME\bin;$env:Path"

$node = Join-Path $env:NODE_HOME 'node.exe'
$hvigor = Join-Path $DevEco 'tools\hvigor\bin\hvigorw.js'
& $node $hvigor --mode module -p product=default -p module=entry@default -p buildMode=debug assembleHap --no-daemon
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

if ($Sign) {
  & (Join-Path $PSScriptRoot 'sign-local.ps1')
  exit $LASTEXITCODE
}
