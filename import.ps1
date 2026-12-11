param([string]$Source="$HOME\Desktop\3D\Fiskars",[Parameter(Mandatory)][string]$Destination,
[string]$Options="",[string]$Dem="")
$ErrorActionPreference="Stop"
$Source=(Resolve-Path -LiteralPath $Source).Path.TrimEnd('\')
$Destination=[IO.Path]::GetFullPath($Destination).TrimEnd('\')
if (($Destination+'\').StartsWith($Source+'\','OrdinalIgnoreCase') -or ($Source+'\').StartsWith($Destination+'\','OrdinalIgnoreCase')) {throw "Overlapping folders"}
foreach ($dir in @($Source,$Destination)) {
    while ($dir) {
        if ((Test-Path -LiteralPath $dir) -and ((Get-Item -LiteralPath $dir).Attributes -band [IO.FileAttributes]::ReparsePoint)) {throw "Reparse point: $dir"}
        $dir=Split-Path -Parent $dir
    }
}
if ($Options -match '[^a-z0-9 -]' -or $Options -match '--dem') {throw 'Use -Dem for a relative DTM path'}
if ($Dem -and ([IO.Path]::IsPathRooted($Dem) -or $Dem.Split('/') -contains '..')) {throw 'Expected relative DTM path'}
if (!(Test-Path -LiteralPath $Source -PathType Container)) {throw 'Source directory missing'}
$image='localhost/sbnorth/terrain-importer:0.2.1'
$id=podman image inspect --format '{{.Id}}' $image
if ($LASTEXITCODE) {throw "Build image first"}
$engine=(Get-FileHash (Join-Path $PSScriptRoot 'terrain.py')).Hash.ToLowerInvariant()
if (Test-Path "$Destination\project.json") {
    $old=Get-Content -Raw -LiteralPath "$Destination\project.json" | ConvertFrom-Json
    if ($old.settings.software -ne $engine -and $Options -notmatch '(^| )--update( |$)') {throw 'Project uses a different engine'}
}
[IO.Directory]::CreateDirectory($Destination) | Out-Null
$flags=@($Options.Split(' ') | Where-Object {$_})
if ($Dem) {$flags+=@('--dem',$Dem)}
$name='mml-'+[guid]::NewGuid().ToString('N')
$lock=[IO.File]::Open("$Destination.lock",'OpenOrCreate','ReadWrite','None')
try {
    Write-Host "Cancel from another shell with podman stop $name"
    podman run --name $name --pull never --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --memory 8g --cpus 4 -e "SBN_IMAGE=$id" -v "${Source}:/input:ro" -v "${Destination}:/output:rw" $id @flags
    if ($LASTEXITCODE) {throw "Import failed"}
} finally {
    $lock.Dispose()
}