#requires -Version 5.1
<#
.SYNOPSIS
Configure an OpenHarmony board's distributed device name from Windows.
.DESCRIPTION
Uses the shared Python implementation. Defaults to Python 3.12 via py.exe,
or python.exe 3.12 when the launcher is absent. Pass -Python to choose a
specific Python executable (3.8 or newer). -Activate reboots the selected board.
.EXAMPLE
.\scripts\configure_device_name_windows.ps1 -Action targets
.EXAMPLE
.\scripts\configure_device_name_windows.ps1 -Action apply -Target BOARD_ID -Name lyh-oh-003 -Activate
#>
[CmdletBinding()]
param(
    [ValidateSet('targets', 'inspect', 'apply', 'activate', 'rollback')]
    [string]$Action = 'inspect',
    [string]$Target,
    [string]$Name,
    [switch]$Activate,
    [string]$Hdc,
    [string]$Python,
    [ValidateRange(0, 2147483647)]
    [int]$UserId,
    [string]$Backup,
    [string]$BackupRoot,
    [string]$Db,
    [ValidateRange(1, 2147483647)]
    [int]$WaitTimeout = 300
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$argumentsFile = $null
$exitCode = 1

try {
    $Action = $Action.ToLowerInvariant()
    if ($Action -ne 'targets' -and [string]::IsNullOrWhiteSpace($Target)) {
        throw 'Specify -Target with one board ID from -Action targets.'
    }
    if ($Action -eq 'apply' -and [string]::IsNullOrWhiteSpace($Name)) {
        throw 'Specify -Name when using -Action apply.'
    }
    if ($Action -eq 'rollback' -and [string]::IsNullOrWhiteSpace($Backup)) {
        throw 'Specify -Backup with this board''s backup directory when using -Action rollback.'
    }
    if ($Activate -and $Action -ne 'apply') {
        throw '-Activate is only valid with -Action apply. Use -Action activate to activate a saved name.'
    }
    if ($PSBoundParameters.ContainsKey('Name') -and $Action -ne 'apply') {
        throw '-Name is only valid with -Action apply.'
    }
    if ($PSBoundParameters.ContainsKey('Backup') -and $Action -ne 'rollback') {
        throw '-Backup is only valid with -Action rollback.'
    }

    $pythonPrefix = @()
    $require312 = [string]::IsNullOrWhiteSpace($Python)
    if (-not $require312) {
        $pythonCommand = Get-Command -Name $Python -CommandType Application -ErrorAction Stop
    } else {
        $pythonCommand = Get-Command -Name 'py.exe' -CommandType Application -ErrorAction SilentlyContinue
        if ($null -ne $pythonCommand) {
            $pythonPrefix = @('-3.12')
        } else {
            $pythonCommand = Get-Command -Name 'python.exe' -CommandType Application -ErrorAction SilentlyContinue
        }
        if ($null -eq $pythonCommand) {
            throw 'Install Python 3.12 with its launcher, or pass -Python C:\path\to\python.exe.'
        }
    }
    $pythonExecutable = $pythonCommand.Source
    $pythonPrefix += @('-X', 'utf8')
    $versionCheck = 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)'
    if ($require312) {
        $versionCheck = 'import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)'
    }
    & $pythonExecutable @pythonPrefix -c $versionCheck
    if ($LASTEXITCODE -ne 0) {
        throw 'Python version check failed. Install Python 3.12, or pass -Python pointing to Python 3.8+.'
    }

    $scriptPath = Join-Path $PSScriptRoot 'configure_device_name.py'
    if (-not (Test-Path -LiteralPath $scriptPath -PathType Leaf)) {
        throw 'Keep configure_device_name.py in the same directory as this Windows entry point.'
    }
    $pythonArguments = @('--wait-timeout', $WaitTimeout.ToString())
    if ($Target) { $pythonArguments += @('--target', $Target) }
    if ($Hdc) { $pythonArguments += @('--hdc', $Hdc) }
    if ($BackupRoot) { $pythonArguments += @('--backup-root', $BackupRoot) }
    if ($Db) { $pythonArguments += @('--db', $Db) }
    if ($PSBoundParameters.ContainsKey('UserId')) {
        $pythonArguments += @('--user-id', $UserId.ToString())
    }
    $pythonArguments += $Action
    if ($Action -eq 'apply') {
        $pythonArguments += @('--name', $Name)
        if ($Activate) { $pythonArguments += '--activate' }
    } elseif ($Action -eq 'rollback') {
        $pythonArguments += @('--backup', $Backup)
    }

    # JSON transports quotes, Unicode and spaces without rebuilding a shell command.
    $argumentsFile = [System.IO.Path]::GetTempFileName()
    $utf8 = [System.Text.UTF8Encoding]::new($false)
    $json = ConvertTo-Json -InputObject @($pythonArguments) -Compress
    [System.IO.File]::WriteAllText($argumentsFile, $json, $utf8)
    & $pythonExecutable @pythonPrefix $scriptPath --arguments-file $argumentsFile
    $exitCode = $LASTEXITCODE
} catch {
    [Console]::Error.WriteLine('ERROR: ' + $_.Exception.Message)
    $exitCode = 1
} finally {
    if ($null -ne $argumentsFile) {
        Remove-Item -LiteralPath $argumentsFile -Force -ErrorAction SilentlyContinue
    }
}
exit $exitCode
