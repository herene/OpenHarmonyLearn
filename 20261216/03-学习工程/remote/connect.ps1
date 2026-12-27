param([Parameter(Mandatory=$true)][ValidatePattern('^stu0[1-8]$')][string]$User,
      [Parameter(Mandatory=$true)][ValidatePattern('^[a-zA-Z0-9.][a-zA-Z0-9.-]*$')][string]$Server,
      [string]$IdentityFile,[string]$KnownHostsFile)
$ErrorActionPreference='Stop'
try {
  $opts=@('-tt','-o','ExitOnForwardFailure=yes','-o','ServerAliveInterval=30')
  if($IdentityFile){$opts+=@('-i',$IdentityFile)}
  if($KnownHostsFile){$opts+=@('-o',"UserKnownHostsFile=$KnownHostsFile",'-o','StrictHostKeyChecking=yes')}
  foreach($port in @(5901,5902,7001,7002,55556,55557)){
    $localPort=switch($port){55556 {5903} 55557 {5904} default {$port}}
    $opts+=@('-L',"127.0.0.1:${localPort}:/home/$User/eduoh/.cache/$port.sock")
  }
  & ssh @opts "$User@$Server" 'cd ~/eduoh && ./qemu_run_client.sh --count 2 --vnc'
  exit $LASTEXITCODE
} catch {Write-Error $_; exit 1}

