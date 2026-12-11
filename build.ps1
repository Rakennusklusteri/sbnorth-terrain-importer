param([switch]$WithUI)
$ErrorActionPreference='Stop'
$targets=[ordered]@{'terrain-importer'='Containerfile';'reference'='Reference.Containerfile';'contours'='Contours.Containerfile'}
if ($WithUI) {
    $targets['terrain-ui']='Spatial.Containerfile'
    $targets['terrain-viewer']='Viewer.Containerfile'
}
foreach ($name in $targets.Keys) {
    $file=Join-Path $PSScriptRoot $targets[$name]
    podman build --pull=never --network none -f $file -t "localhost/sbnorth/${name}:0.2.1" $PSScriptRoot
    if ($LASTEXITCODE) {throw "Build failed for $name"}
}