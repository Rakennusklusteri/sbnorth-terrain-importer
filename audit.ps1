$ErrorActionPreference='Stop'
$folder=Join-Path $PSScriptRoot 'audit'
[IO.Directory]::CreateDirectory($folder) | Out-Null
$image='localhost/sbnorth/terrain-importer:0.1.0'
$archive=Join-Path $folder 'image.tar'
if(Test-Path $archive){throw 'Archive already exists'}
podman save -o $archive $image
if($LASTEXITCODE){throw 'Archive failed'}
podman run --rm --pull never --network none -e SYFT_CHECK_FOR_APP_UPDATE=false -v "${folder}:/audit:rw" docker.io/anchore/syft:latest scan docker-archive:/audit/image.tar -o cyclonedx-json=/audit/importer.cdx.json
if($LASTEXITCODE){throw 'SBOM failed'}
Remove-Item -LiteralPath $archive