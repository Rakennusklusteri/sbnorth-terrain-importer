# sbnorth-terrain-importer 0.1.0

The first SmartBuildNorth spatial adapter imports local MML LAS/LAZ and orthophotos. It produces georeferenced class-separated LAZ, a node-centred GeoTIFF DTM and independently selectable, textured GLB tiles. See [the common contract](CONTRACT.md), [JSON Schema](schema.json) and [validation report](VALIDATION.md).

See [OCI dependencies and build instructions](BASES.md), [build script](build.ps1) and the [Phase 2 CycloneDX SBOM](baseline/importer.cdx.json).

## Reproduce on Windows

Use PowerShell with a running Podman machine that can mount the source and destination drives. Use a dedicated fresh folder per project. The only required runtime image dependency is the existing local colorizer base. No registry or network access is needed during processing.

```powershell
Set-Location .\sbnorth-terrain-importer
podman info --format '{{.Host.CPUs}} {{.Host.MemTotal}} {{.Host.MemFree}}'
Get-PSDrive -PSProvider FileSystem
podman image inspect --format '{{.Id}}' localhost/sbnorth/lidar-colorizer:0.2
podman build --network none --pull=never -t localhost/sbnorth/terrain-importer:0.1.0 .
$src=Read-Host 'Absolute source folder'
$outputRoot=Read-Host 'Absolute output parent'
$small=Join-Path $outputRoot 'Fiskars-test01'
$area='--aoi 307700 6671700 308300 6672300 --tile 300 --pixels 600'
.\import.ps1 -Source $src -Destination $small -Options "$area --inspect"
.\import.ps1 -Source $src -Destination $small -Options $area
python -B verify.py $small $src
$full=Join-Path $outputRoot 'Fiskars'
.\import.ps1 -Source $src -Destination $full | Tee-Object -FilePath "$full-processing.log"
python -B verify.py $full $src
```

The existing results can be checked directly with verify.py. A different image ID or engine hash requires a fresh directory, even after rebuilding a tag. Use Python 3.14 with [the tested direct dependencies](requirements-test.txt) for verification and tests. Run `python -B -m unittest -q`. No GIS installation on Windows is needed for import alone.

### Options and lifecycle

* `--inspect` writes project.json with recursive file inventory, SHA-256, bounds, CRS, source tile IDs and image intersections. Class counts are computed during import. ZIP archives are ignored. The adapter assumes a trusted local MML folder. Keep source files unchanged throughout.
* `--aoi west south east north` takes integer EPSG:3067 metres and selects whole intersecting tiles. Bounds snap outwards to multiples of `--tile` (1500 m). Point selection is half-open. Without an AOI the LiDAR extent drives selection.
* `--step 5` controls DTM node spacing in metres and must divide tile size. Maximum 1024 intervals per side and 25 million nodes per project. Split larger projects into smaller AOIs. Separate projects have separate origins.
* `--pixels 1500` sets the square texture interior (1–4096) and `--chunk 250000` limits points per batch (1–1000000). Native Fiskars imagery at 1500 m uses 3000 pixels. Allow extra RAM for large choices. Processing is sequential, bounded by 8 GiB and four CPUs. Check available resources before increasing settings.
* `-Dem 'elevation/dtm.tif'` takes a relative north-up single-band elevation raster in metres. Only select a known terrain product. Unselected single-band rasters are inventoried. This workflow does not derive DSMs.
* The CLI prints JSON stage events. To cancel, run the printed `podman stop mml-...` command in another shell. Wait for exit before starting again. Rerun the same command to verify and skip completed cloud and mesh folders. Interrupted stages restart as a unit. The DTM is regenerated. A missing or corrupt completed output fails closed. Use a new folder for changed inputs or damaged projects. Project state is local JSON with a sibling host lock file. Publish only after successful validation.
* Keep source and output trees disjoint and trusted. Host paths are passed only by the launcher. The source mount is read-only, output writable, root filesystem read-only, capabilities dropped and network disabled. No external synchronization occurs. Avoid exposing project folders to untrusted clients.

## Existing component integration

Build separate extension images. These use the existing application's initialization and packaged libraries. No upstream files are patched on disk.

```powershell
podman build --network none --pull=never -f Viewer.Containerfile -t localhost/sbnorth/terrain-viewer:0.1.0 .
podman build --network none --pull=never -f Spatial.Containerfile -t localhost/sbnorth/terrain-ui:0.1.0 .
.\smoke.ps1 -Project $small
podman run --rm -p 127.0.0.1:18780:80 -v "${full}:/usr/share/nginx/html/datasets:ro" localhost/sbnorth/terrain-viewer:0.1.0
```

Open http://127.0.0.1:18780 and use **Lue projektin ruudut**, select a small group of tiles, then **Avaa maastomalli**. GLBs load sequentially. There is no automatic eviction or LOD yet. Gaussian viewing remains available through the base controls. Class LAZ files require GIS tooling or a later conversion through the existing LAS-to-layers workflow. No Gaussian files are generated here.

In a separate terminal run `podman run --rm -p 127.0.0.1:8090:8090 localhost/sbnorth/terrain-ui:0.1.0`. Open http://127.0.0.1:8090. The Finnish MML panel counts selected local files, builds a PowerShell command, and reads a selected manifest or log snapshot. Directory selection never grants backend access to a Windows path. Enter actual paths at the PowerShell prompts. The panel does not start host jobs or stream their logs. This follows the revised Spatial UI requirement and avoids another UI framework.

## Dependencies and auditing

The tested colorizer base image ID is `b5c1b552f1cf6beaa7c4865efd367547176e4c9006e93eb96ea7af3523ae0074`. Verify that ID before rebuilding. Runtime components include Python 3.11 (PSF), NumPy 2.4.6 (BSD plus bundled notices), laspy 2.7.0 (BSD-2-Clause), lazrs 0.9.0 (MIT), Rasterio 1.4.4 (BSD), GDAL 3.10.3 (MIT-style) and pyproj 3.7.2 (MIT). The viewer base is 0.3-test7.3 with Babylon.js 9.38.0 (Apache-2.0). Spatial UI base is 0.1. The repository is MIT licensed. Dataset rights are separate. Supply reviewed license and attribution before redistribution.

Run `.\audit.ps1` with local Syft installed as an image. It creates ignored `audit/importer.cdx.json` via a temporary archive. Use the existing Grype workflow with an up-to-date cached vulnerability database and the CycloneDX file. A component inventory alone provides no vulnerability verdict. Keep image IDs, scanner version and database dates with release records. Input/output digests in the manifest provide integrity checks, not signatures.