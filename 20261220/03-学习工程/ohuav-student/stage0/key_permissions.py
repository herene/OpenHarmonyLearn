"""只核对课堂 SSH 密钥的文件属性和访问权限，不打开密钥内容。"""
import os
from pathlib import Path
import stat
import subprocess


# Windows PowerShell 5.1。用 SID 比较用户，路径作为数据传递，避免解析本地化的权限文本。
WINDOWS_ACL = r"""
$ErrorActionPreference = 'Stop'
$path = $env:OHUAV_KEY_PATH
$user = [Security.Principal.WindowsIdentity]::GetCurrent().User
$rule = [Security.AccessControl.FileSystemAccessRule]::new($user, 'Read,Write', 'Allow')

function Test-ClassroomKeyAcl {
    $acl = [IO.File]::GetAccessControl($path)
    if (!$acl.GetOwner([Security.Principal.SecurityIdentifier]).Equals($user)) {
        throw 'Unexpected key owner'
    }
    $rules = @($acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier]))
    return ($acl.AreAccessRulesProtected -and $rules.Count -eq 1 -and
            $rules[0].IdentityReference.Equals($user) -and
            $rules[0].AccessControlType -eq $rule.AccessControlType -and
            ($rules[0].FileSystemRights -band $rule.FileSystemRights) -eq $rule.FileSystemRights)
}

if (!(Test-ClassroomKeyAcl) -and $env:OHUAV_FIX_KEY -eq '1') {
    $private = [Security.AccessControl.FileSecurity]::new()
    $private.SetAccessRuleProtection($true, $false)
    $private.AddAccessRule($rule)
    [IO.File]::SetAccessControl($path, $private)
}
if (!(Test-ClassroomKeyAcl)) { exit 1 }
Write-Output 'KEY_ACL_OK'
"""


def windows_permissions(key, repair):
    powershell = Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    result = subprocess.run(
        [str(powershell), '-NoProfile', '-NonInteractive', '-Command', WINDOWS_ACL],
        env=dict(os.environ, OHUAV_KEY_PATH=str(key), OHUAV_FIX_KEY='1' if repair else '0'),
        capture_output=True, timeout=15)
    if result.returncode or result.stdout.strip() != b'KEY_ACL_OK':
        raise ValueError('请用文件所有者的普通 Windows 账号在本机 NTFS 目录执行 --save，核对权限后重试')


def check_group_key(root, *, repair=False):
    key = root/'config/group.key'
    for path in (key.parent, key):
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError('请使用原始 config 目录和 group.key 文件，不能使用链接')
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not info.st_size:
        raise ValueError('需要一份非空且没有硬链接的普通文件')
    if os.name == 'nt':
        windows_permissions(key, repair)
    else:
        if info.st_uid != os.getuid():
            raise ValueError('文件所有者与当前用户不同')
        if repair and stat.S_IMODE(info.st_mode) != 0o600:
            key.chmod(0o600)
        if stat.S_IMODE(key.stat().st_mode) != 0o600:
            raise ValueError('权限应为 600，请执行 --save 修复')
