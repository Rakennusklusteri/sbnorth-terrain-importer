param([ValidateSet('terrain-importer','terrain-viewer','terrain-ui','contours','reference')][string[]]$Images=@('terrain-importer','terrain-viewer','terrain-ui','contours','reference'))
$ErrorActionPreference='Stop'
$folder=Join-Path $PSScriptRoot 'audit'
[IO.Directory]::CreateDirectory($folder) | Out-Null
foreach($name in $Images){
    $version=if($name -eq 'terrain-importer'){'0.2.1'}else{'0.2.1.1'}
    $image="localhost/sbnorth/${name}:$version"
    $archive=Join-Path $folder ("scan-"+[guid]::NewGuid().ToString('N')+'.tar')
    $size=podman image inspect --format '{{.Size}}' $image
    if($LASTEXITCODE){throw 'Image missing'}
    if([IO.DriveInfo]::new([IO.Path]::GetPathRoot($folder)).AvailableFreeSpace -lt ([int64]$size*2+256MB)){throw 'Insufficient space for archive'}
    try {
        podman save -o $archive $image
        if($LASTEXITCODE){throw 'Archive failed'}
        podman run --rm --pull never --network none -e SYFT_CHECK_FOR_APP_UPDATE=false -v "${archive}:/image.tar:ro" -v "${folder}:/audit:rw" docker.io/anchore/syft:latest scan docker-archive:/image.tar -o "cyclonedx-json=/audit/$name.cdx.json"
        if($LASTEXITCODE){throw 'SBOM failed'}
        Write-Output "SBOM: $name"
    } finally {
        if(Test-Path -LiteralPath $archive){Remove-Item -LiteralPath $archive}
    }
}