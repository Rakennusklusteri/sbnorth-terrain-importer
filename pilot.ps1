param([Parameter(Mandatory)][string]$Project,[switch]$Clean)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $Project).Path.TrimEnd('\')
$dir=$root
while($dir){
    if((Get-Item -LiteralPath $dir).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Linked destination'}
    $dir=Split-Path -Parent $dir
}
$lock=[IO.File]::Open("$root.lock",'OpenOrCreate','ReadWrite','None')
try{
    $free=[IO.DriveInfo]::new([IO.Path]::GetPathRoot($root)).AvailableFreeSpace
    Write-Output "Available $free bytes, reserve 768 MiB"
    if(!$Clean -and $free -lt 768MB){throw 'Insufficient space'}
    $flags=@()
    if($Clean){$flags+='--clean'}
    podman run --rm --network none --pull never --read-only --memory 4g --cpus 4 -v "${root}:/project:rw" -v "${PSScriptRoot}:/code:ro" --entrypoint python localhost/sbnorth/reference:0.2.1 -Bu /code/progressive.py @flags
    if($LASTEXITCODE){throw 'Pilot failed'}
}finally{$lock.Dispose()}