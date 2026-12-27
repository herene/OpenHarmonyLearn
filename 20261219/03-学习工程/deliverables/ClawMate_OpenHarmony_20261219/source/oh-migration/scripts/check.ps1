$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not $env:STARTER_DEVECO) {
  $candidates = @('D:\Huawei\DevEco Studio', 'C:\Program Files\Huawei\DevEco Studio')
  $found = $candidates | Where-Object { Test-Path (Join-Path $_ 'tools\node\node.exe') } | Select-Object -First 1
  if (-not $found) { throw 'Set STARTER_DEVECO to the DevEco Studio installation root.' }
  $env:STARTER_DEVECO = $found
}

$node = Join-Path $env:STARTER_DEVECO 'tools\node\node.exe'
& $node --test tests/*.test.cjs
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python -m unittest discover -s tests -p 'test_*.py' -v
exit $LASTEXITCODE
