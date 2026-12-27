$ErrorActionPreference = 'Stop'
function Invoke-Checked {
    $command = $args[0]
    $parameters = $args[1..($args.Count - 1)]
    & $command @parameters
    if ($LASTEXITCODE -ne 0) { throw "Command failed: $command ($LASTEXITCODE)" }
}

function Install-Tool($Id, $Architecture) {
    if (!(Get-Command winget.exe -ErrorAction SilentlyContinue)) {
        throw "Install Microsoft App Installer (winget) and rerun install-git-ssh.ps1. Missing $Id."
    }
    Invoke-Checked winget.exe install --source winget --exact --id $Id --architecture $Architecture --accept-package-agreements --accept-source-agreements
    $env:Path += ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine') +
        ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
}

function Install-OpenSSH {
    $missing = @('ssh.exe', 'scp.exe', 'ssh-keygen.exe') | Where-Object {
        !(Get-Command $_ -ErrorAction SilentlyContinue)
    }
    if (!$missing) { return }
    $principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if (!$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'OpenSSH Client is missing. Run install-git-ssh.ps1 once in an elevated PowerShell.'
    }
    $result = Add-WindowsCapability -Online -Name 'OpenSSH.Client~~~~0.0.1.0'
    if ($result.RestartNeeded) { throw 'Restart Windows and rerun install-git-ssh.ps1.' }
    $env:Path += ";$env:SystemRoot\System32\OpenSSH"
}

$cpu = $env:PROCESSOR_ARCHITEW6432
if (!$cpu) { $cpu = $env:PROCESSOR_ARCHITECTURE }
switch ($cpu) {
    'AMD64' { $gitArch = 'x64' }
    'ARM64' {
        $gitArch = 'arm64'
    }
    default { throw "Unsupported CPU: $cpu" }
}
if (!(Get-Command git.exe -ErrorAction SilentlyContinue)) { Install-Tool Git.Git $gitArch }
Install-OpenSSH
