$ErrorActionPreference = 'Stop'
$arch = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
$suffix = switch ($arch) {
    'AMD64' { 'amd64' }
    'ARM64' { if ([Environment]::OSVersion.Version.Build -lt 22000) { throw '课程环境需要 Windows 11 ARM64' }
              'amd64' }
    'x86'   { throw '课程环境需要 64 位 Windows' }
    default { throw "无法识别系统架构 $arch" }
}
$name = "python-3.12.10-$suffix.exe"
$dir = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
$exe = Join-Path $dir.FullName $name
Invoke-WebRequest -UseBasicParsing -Uri "https://mirrors.huaweicloud.com/python/3.12.10/$name" -OutFile $exe
$sig = Get-AuthenticodeSignature -FilePath $exe
if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.GetNameInfo('SimpleName', $false) -ne 'Python Software Foundation') {
    throw '安装包签名或发布者未通过验证，请联系助教。'
}
$options = '/passive InstallAllUsers=0 PrependPath=1 Include_launcher=0 Include_test=0'
$result = Start-Process -FilePath $exe -ArgumentList $options -Wait -PassThru
if ($result.ExitCode -ne 0) { throw "安装程序退出码 $($result.ExitCode)，请检查安装结果。" }
