param(
  [string]$InputHap,
  [string]$OutputHap
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$local = Join-Path $root 'signing-local'
if (-not $InputHap) { $InputHap = Join-Path $root 'entry\build\default\outputs\default\entry-default-unsigned.hap' }
if (-not $OutputHap) { $OutputHap = Join-Path $root 'entry\build\default\outputs\default\entry-default-signed.hap' }
$tool = Join-Path $env:LOCALAPPDATA 'OpenHarmony\Sdk\23\toolchains\lib\hap-sign-tool.jar'
$java = if ($env:JAVA_HOME) { Join-Path $env:JAVA_HOME 'bin\java.exe' } else { 'D:\Huawei\DevEco Studio\jbr\bin\java.exe' }
$required = @($tool, $java, (Join-Path $local 'clawmate-debug.p12'), (Join-Path $local 'clawmate-app.cer'), (Join-Path $local 'clawmate-profile.p7b'))
foreach ($file in $required) { if (-not (Test-Path $file)) { throw "Missing local signing input: $file" } }
& $java -jar $tool sign-app -mode localSign -keyAlias 'clawmate-debug' -keyPwd 'xxxx' `
  -appCertFile (Join-Path $local 'clawmate-app.cer') -profileFile (Join-Path $local 'clawmate-profile.p7b') `
  -inFile $InputHap -signAlg SHA256withECDSA -keystoreFile (Join-Path $local 'clawmate-debug.p12') `
  -keystorePwd 'xxxx' -outFile $OutputHap -compatibleVersion 18 -signCode 1
exit $LASTEXITCODE
