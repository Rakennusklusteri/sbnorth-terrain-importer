# SmartBuildNorth terrain importer · Phase 2.1

Generate an offline geospatial reference base on a Windows workstation. The MML adapter preserves original classes and coordinates. Babylon.js consumes visual derivatives over local HTTP or an optional static distribution. Datahub and future exchange policies stay independent.

[Architecture and ownership](CONTRACT.md) · [OCI sources](BASES.md) · [Results and limitations](VALIDATION.md) · [Base schema](schema.json) · [Reference profile](reference.schema.json) · [SBOMs](sbom)

## PowerShell workflow

Start Podman and open this checkout. See BASES.md for required local images. Use Python 3.14 and requirements-test.txt for host verification. Asset generation uses containers only.

```powershell
$src=Read-Host 'Absolute source directory'
$project=Join-Path (Read-Host 'Absolute output parent on the project drive') 'Fiskars'
Get-PSDrive -PSProvider FileSystem
podman info --format '{{.Host.CPUs}} {{.Host.MemTotal}} {{.Host.MemFree}}'
.\build.ps1 -WithUI
python -B -m unittest -q
node --check viewer.js
node --check navigation.js
```

For Fiskars keep the existing project under the SBNorth folder on drive G. Never place outputs under the source tree. Fresh projects start with an empty folder. Existing projects are updated in place. The source is mounted read-only. Source SHA-256 changes and processing parameter changes need an explicit base update. Keep the same grid and AOI arguments unless deliberately changing them.

```powershell
.\import.ps1 -Source $src -Destination $project -Options '--inspect --update'
.\import.ps1 -Source $src -Destination $project -Options '--update'
python -B verify.py $project $src
python -B textures.py $project
if (!(Test-Path "$project\reference-settings.json")) {
  Copy-Item reference-settings.example.json "$project\reference-settings.json"
}
```

The optional one-tile pilot is for a verified base before the first full reference refresh. It refuses to shrink an existing complete view. The pilot GeoPackage is replaced by the global export on expansion. To repeat only the seam calculation use the second command.

```powershell
.\refresh.ps1 -Source $src -Project $project -Tile tiles/307500_6672000
podman run --rm --network none -v "${PWD}:/code:ro" -v "${src}:/input:ro" --entrypoint python localhost/sbnorth/reference:0.2.1 -B /code/radiometry.py
```

Full processing, validation and auditing

```powershell
.\refresh.ps1 -Source $src -Project $project
podman run --rm --network none --memory 4g -v "${PWD}:/code:ro" -v "${project}:/project:ro" -v "${src}:/input:ro" --entrypoint python localhost/sbnorth/reference:0.2.1 -B /code/validate_reference.py
.\smoke.ps1 -Project $project
.\audit.ps1
python -B sbom.py
```

### Parameters and storage

* Base CLI options include `--aoi west south east north` in EPSG:3067 metres (whole tiles), `--tile 1500`, `--step 5`, `--pixels 1500`, `--chunk 250000` and `-Dem 'relative/path.tif'`. Accepted input is north-up RGB8 JP2/GeoTIFF and LAS/LAZ, optionally with a selected single-band metre DTM. Archives remain untouched. Limits include 25 million DTM samples, 1024 intervals per tile and 4096 texture pixels per side. The base worker uses up to 8 GiB and four CPUs.
* Reference settings are owner-managed JSON. Explicit switches override profile values. The Options string replaces the entire stored Options string for one run. Use `-MemoryGiB 6 -CPUs 4 -Stride 0`, `-Fine`, `-NoContours` or `-NoVegetation`. Omitting optional products from processing prunes owned results. Toggle visibility in the viewer to keep them available.
* A conservative space estimate precedes processing. Atomic staging is by file or source group. A profile containing a different base grid requires an intentional base update. Rerun after interruption. Never delete or edit the ownership ledgers to clear an error. No historical dataset directories or automatic backup copies are created.
* The Finnish Spatial UI produces commands and reads selected local files or log snapshots. It does not expose host paths to a remote service. Run generated commands in PowerShell. Use the printed container name to stop a base job, or Ctrl+C to interrupt an attached reference stage.

### Imagery and terrain

`--mode original|balance|histogram --strength 0.65 --blend 0` selects original, joint affine balancing or affine matching of five histogram quantiles. The fit samples at most 4096 locations per intersecting pair and excludes invalid, dark, saturated and strongly dissimilar pairs. It prefers corresponding overlap samples per pair, otherwise compares nearby boundary pixels at lower weight. Fewer than 128 valid pairs produce a warning. A regularized joint fit caps gain changes at 8% and midpoint shifts at 12 intensity units before strength scaling. Feather width is in metres and applies to actual overlaps. Consult quality.radiometry for fitted transforms and residuals. Unknown acquisition times remain null. Source RGB remains in analytical LAZ. The same optional corrected sampler feeds visualization PLY and surface pixels.

Use `--derive hill elevation slope --az 315 --alt 45`, optional `--multi` and `--range 0 120`. By default all tiles share DTM extrema. Gradients are computed before tiling. Slope uses degrees from 0 to 90. NoData retains an alpha mask. The viewer composes the active surface, optional multiply hillshade and contours into a single dynamic texture. Original imagery remains embedded in GLB. The DTM triangle surface is used for picking and comparison. It is not a datum. Use the project's raw height zero while the source vertical reference is unknown.

Use `-MapFile $rgbGeoTiff -Attribution $credit` with an external EPSG:3067 RGB8 north-up map. Convert indexed PNG/world-file products into a properly georeferenced RGB GeoTIFF before import. Check [MML raster map products, PNG and WMS/WMTS](https://www.maanmittauslaitos.fi/en/maps-and-spatial-data/datasets-and-interfaces/product-descriptions/topographic-map-series-raster). Obtain appropriate rights and preserve credit. No online map fetching is required.

### Contours and vegetation

The default GeoPackage contains global 2.5 m isolines. Optional 0.5 m output requires more memory and storage. Multiples of 25, 5, 2.5 and 0.5 m receive the first matching class, including negative levels and zero. Pixel-centred DTM interpolation and absolute elevation attributes are distinct from line style. Each browser line includes class, elevation, cumulative distance for dash phase and relative XY. Lines are painted into the active surface to avoid Z-fighting. Styling is per texture pixel. No elevation smoothing or automatic simplification is applied. These are exploratory contours without formal ISOM or ISSprOM validation. Neither the 5 m grid spacing nor a requested contour interval certifies height accuracy.

Open derived/contours.gpkg in [QGIS](https://docs.qgis.org/3.44/en/docs/user_manual/managing_data_source/supported_data.html). For [OCAD import](https://www.ocad.com/wiki/ocad/en/index.php?title=Import_Files) export selected lines to supported SHP or DXF with CRS and height fields checked. Field-check orienteering and disc golf plans before use.

### Phase 2.1.1

Build with `.\build.ps1 -WithUI`. The importer base stays at 0.2.1. Reference, contours, terrain-ui and terrain-viewer use 0.2.1.1. Rebuild contour strips independently with `.\fine.ps1 -Project $project`. A previously enabled fine layer survives ordinary refresh unless explicitly disabled with `-Fine:$false`. Its interval is indicative on a 5 m grid. No vertical datum is inferred.

New profiles default to progressive vegetation (Stride 0). Use rgb for corrected colors or original for LAZ RGB. Existing positive profile strides select legacy generation. Density and Gaussian appearance controls require progressive blocks. No trained scene is converted. Static hosts must serve .bin as opaque bytes without a Content-Encoding header for the stored gzip stream. See [measurements and limitations](VALIDATION.md).

For the Fiskars-only comparison, run `.\pilot.ps1 -Project $project`, reload the viewer and choose Metsäkoe. The locked cell and camera are specific to this site. Unlock for distance selection. Remove disposable blocks with `.\pilot.ps1 -Project $project -Clean`. The production reference and user profile remain independent.

Legacy mode only: `--color rgb|original|class|height|intensity --scale 0.65 --opacity 0.85` sets vegetation processing. Scale is isotropic sigma in metres. Only classes 3–5 are exported. Source ordinal thinning is deterministic. These are point-derived Gaussian PLYs. Nadir colors may poorly represent understory and trunks. Camera navigation and visibility do not invoke the importer.

## Local viewer and Spatial UI

Run in separate terminals with the same project variable. The viewer port must be free.

```powershell
podman run --rm -p 127.0.0.1:18781:80 -v "${project}:/usr/share/nginx/html/datasets:ro" localhost/sbnorth/terrain-viewer:0.2.1.1
podman run --rm -p 127.0.0.1:8090:8090 localhost/sbnorth/terrain-ui:0.2.1.1
```

Open http://127.0.0.1:18781 and choose **Avaa maastomalli**. Double-click to move the orbit target. Use spatial analysis for ground centering or comparison. The viewer selects up to nine nearest tiles within the specified target distance, with nearest-tile fallback. Eviction disposes mesh, material and texture resources. It retains a single geometry resolution. Open http://127.0.0.1:8090 for the Spatial UI.

## Optional static distribution

Review licenses before release. Every selected GLB contains the original orthophoto texture. Include only authorized tiles and layers. These commands create a three-minute local preview or a selected export in a new empty location outside the project. Neither command uploads data.

```powershell
python -B package.py $project --tiles tiles/307500_6672000 --surfaces normalized hill --contours --vegetation 5 --preview
python -B package.py $project --tiles tiles/307500_6672000 --surfaces normalized hill --contours --vegetation 5 --out (Read-Host 'New release path')
```

Serve the resulting tree over HTTP(S) with relative paths. Use text/html, text/javascript, application/json, model/gltf-binary, image/png and application/octet-stream for PLY. Revalidate manifests and HTML. Asset URLs include content keys. Same-origin hosting is simplest. Restrict CORS to intended origins if splitting hosts. HTTP Range support is useful for large files but the current viewer fetches whole selected tiles. No server GPU, database, dynamic API or cloud service is required.