param([Parameter(Mandatory)][string]$Project)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $Project).Path.TrimEnd('\')
$dir=$root
while($dir){
    if((Get-Item -LiteralPath $dir).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Linked destination'}
    $dir=Split-Path -Parent $dir
}
$lock=[IO.File]::Open("$root.lock",'OpenOrCreate','ReadWrite','None')
try {
    $free=[IO.DriveInfo]::new([IO.Path]::GetPathRoot($root)).AvailableFreeSpace
    $s=(Get-Content -Raw -LiteralPath "$root\project.json" | ConvertFrom-Json).settings
    $estimate=([math]::Ceiling(($s.area[2]-$s.area[0])/$s.step)+1)*([math]::Ceiling(($s.area[3]-$s.area[1])/$s.step)+1)*1800
    Write-Output "Available $free bytes, conservative allowance $estimate bytes + 512 MiB"
    if($free -lt $estimate+512MB){throw 'Insufficient space'}
    $flags=@('run','--rm','--network','none','--pull','never','--read-only','--cap-drop','ALL','--cpus','4','--memory','6g','-v',"${root}:/project:rw")
    podman @flags localhost/sbnorth/contours:0.2.1.1 --fine
    if($LASTEXITCODE){throw 'Contour processing failed'}
    podman @flags -v "${PSScriptRoot}:/code:ro" --entrypoint python localhost/sbnorth/reference:0.2.1 -B /code/fine.py
    if($LASTEXITCODE){throw 'Contour publication failed'}
} finally {$lock.Dispose()}