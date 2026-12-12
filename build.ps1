param([switch]$WithUI)
$ErrorActionPreference='Stop'
$targets=[ordered]@{'terrain-importer'='Containerfile';'reference'='Reference.Containerfile';'contours'='Contours.Containerfile'}
if ($WithUI) {
    $targets['terrain-ui']='Spatial.Containerfile'
    $targets['terrain-viewer']='Viewer.Containerfile'
}
foreach ($name in $targets.Keys) {
    $file=Join-Path $PSScriptRoot $targets[$name]
    $version=if($name -eq 'terrain-importer'){'0.2.1'}else{'0.2.1.1'}
    podman build --pull=never --network none -f $file -t "localhost/sbnorth/${name}:$version" $PSScriptRoot
    if ($LASTEXITCODE) {throw "Build failed for $name"}
}