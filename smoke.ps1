param([Parameter(Mandatory)][string]$Project)
$ErrorActionPreference='Stop'
$token=[guid]::NewGuid().ToString('N')
$viewer="terrain-view-$token"
$ui="terrain-ui-$token"
function Read-LocalPage($url) {
    for ($i=0;$i -lt 12;$i++) {
        try { return (Invoke-WebRequest -UseBasicParsing -Uri $url).Content }
        catch { Start-Sleep -Milliseconds 500 }
    }
    throw "Unavailable: $url"
}
try {
    podman run --pull never --rm -d --name $viewer -p 127.0.0.1:18782:80 -v "${Project}:/usr/share/nginx/html/datasets:ro" localhost/sbnorth/terrain-viewer:0.2.1.1
    if ($LASTEXITCODE) {throw 'Viewer startup failed'}
    $html=Read-LocalPage 'http://127.0.0.1:18782/'
    if (!$html.Contains('openTerrain') -or !$html.Contains('GaussianSplattingMesh')) {throw 'Viewer regression'}
    $manifest=Read-LocalPage 'http://127.0.0.1:18782/datasets/manifest.json' | ConvertFrom-Json
    $tile=$manifest.layers | Where-Object type -eq terrain | Select-Object -First 1
    if ($tile.file -notmatch '^tiles/-?[0-9]+_-?[0-9]+/terrain.glb$') {throw 'Invalid tile'}
    $response=Invoke-WebRequest -UseBasicParsing -Method Head -Uri ("http://127.0.0.1:18782/datasets/"+$tile.file)
    if ($response.StatusCode -ne 200) {throw 'GLB unavailable'}
    podman run --pull never --rm -d --name $ui -p 127.0.0.1:8090:8090 localhost/sbnorth/terrain-ui:0.2.1.1
    if ($LASTEXITCODE) {throw 'Spatial UI startup failed'}
    $page=Read-LocalPage 'http://127.0.0.1:8090/'
    if (!$page.Contains('mmlPlan') -or !$page.Contains('/api/files')) {throw 'Spatial UI regression'}
    Read-LocalPage 'http://127.0.0.1:8090/api/files'
    'Viewer, manifest, GLB and Spatial UI smoke checks passed'
} finally {
    podman stop -t 2 $viewer $ui
}