# Phase 2 validation record

## Environment and audit

Inspected the local colorizer and classifier source directories (no Git metadata), Spatial UI (unborn main with untracked files), viewer (feature/layers-webgpu at d51902e), and ply-to-splat (feature/las-provenance, remote sbnorth-ply-to-splat). The latter includes terrain-audit, LAS inspection, provenance and layer utilities. Reviewed the Rakennusklusteri repository listing and cloned sbnorth-terrain-importer from d289dee. No upstream repository or base image was modified.

Local image prefixes were b5c1b552f1cf (colorizer 0.2), 3c62ac89cc4d (classifier 0.1), 03b819a8709f (terrain-audit 0.21.1), 805fdb76df2b (ply-to-splat 0.20.1), 0e976acbc6d0 (viewer 0.3-test7.3) and 28bc89a3961b (Spatial UI 0.1). The Spatial UI source references a different base version. Derived images extend the installed applications. Checked actual PDAL, GDAL, LAZ backends, JP2 decode, both Windows mounts and RAM. Explicit GDAL CRS identifiers resolved a Rasterio to PROJ conversion discrepancy during the initial subset attempt.

Host reported 63.6 GiB usable RAM, 36.4 GiB available. Podman reported 6 CPUs, 31.3 GiB total and 30.6 GiB free. Destination had approximately 458 GiB free. Pre-run estimates were under 4 GiB RAM and 5 GiB storage, based on the bounded grid, cache, sequential writers and subset. The full import used image bba3bc6cdc8b7ff9749b9fe2f58cfa9ddae3344a157ef269bfec02fe31ca294b. Syft produced a local CycloneDX inventory of 2891 components. No vulnerability scan or license clearance was performed.

## Results

* The requested subset expanded to 900 × 600 m on the 300 m grid. Four source point files, four imagery samples verified independently against JP2 pixels, 544259 points, 25 assets, six GLBs, 425 matching shared vertices. Peak container memory 147206144 bytes. A second invocation reused validated checkpoints.
* Full run took 265.87 seconds with 930496512 bytes peak cgroup memory and 1304010087 output bytes excluding the external log and lock. Original nine LAZ and four JP2 hashes verified after processing. ZIP files were excluded.
* 67428600 points across 45 georeferenced class derivatives, one DTM, 42 GLBs and 6268521 triangles. All points had valid RGB. Class counts were 578 unclassified, 31434320 ground, 239846 low, 1523921 medium and 34229935 high vegetation. No class 6 observations.
* The 1500 m grid envelope is [301500,6669000,312000,6678000]. Origin [306750,6673500,0]. Padding extends outside the survey. Of 634362 missing DTM nodes, 97032 fall within the nominal 1801 × 1801 survey grid. Some neighbouring samples contribute one step beyond survey edges. The 4500000 missing interior texture pixels are consistent with western padding outside imagery. Missing texture pixels are transparent.
* Full schema, source and asset hashes, raw XYZ integers, intensity, classification and return numbers passed. All referenced vertex heights matched the DTM and 19396 shared vertex comparisons matched exactly. Run `python -B textures.py $full` to reproduce the additional RGBA equality check across 71 adjacent pairs. PNG creation emits an expected Rasterio warning because embedded texture georeferencing comes from mesh UVs.
* Eight synthetic tests cover multi-source processing, alignment, NoData, overlap priority, missing imagery, checkpoint corruption, duplicate file rejection, changed settings, external DTM, transformations, wrong CRS, repeatability, shared edges, source classes including buildings, manifest validation and future representations.
* Node syntax check and derived image builds passed. Local HTTP smoke tests checked the existing Gaussian viewer marker, manifest and GLB availability, Spatial UI page and existing file endpoint. The project owner subsequently reported a successful first interactive browser test of the textured Fiskars terrain. Absolute survey accuracy, external vertical datum, real building extraction and cross-provider authority claims remain unverified.

## Phase 2.1 in-place reference update

Phase 2 commit 27c5520 remains published separately. Inspected the importer, local colorizer and PDAL wrapper, SBNorth LAS-to-layers module, Spatial UI, viewer and the public Local Datahub architecture. Work is confined to the terrain importer. The GitHub repository is public. Dataset paths, private files and output binaries are excluded from publication.

### Inspection and pilot

Read-only OCI inspection covered all 45 classified clouds. The 67428600 observations had matching class codes and valid RGB flags. Per-file maximum red values were at least 40349 on the 16-bit scale. This verifies coverage, not radiometric fidelity. There were no building observations. The same 306750, 6673500, 0 origin and EPSG:3067 grid were used throughout. No vertical authority was found. All contours and elevations retain unverified source heights.

The imagery has adjoining footprints without overlap. Joint boundary fit at 0.65 strength used the following channel-averaged absolute median biases on an 8-bit scale. Image numbers follow the ordered source imagery in the reference metadata. Acquisition dates were unavailable.

| Pair | Accepted samples | Original | Corrected |
|---|---:|---:|---:|
| 1–0 | 3733 | 2.33 | 3.76 |
| 2–0 | 2422 | 18.83 | 10.54 |
| 3–1 | 2868 | 11.00 | 4.42 |
| 3–2 | 3970 | 0.00 | 2.19 |

The mean across four pairs fell from 8.04 to 5.23. This is a fit diagnostic. Real changes in land cover and illumination remain. One independent pixel-centre transect across the southern seam changed from median RGB differences of (-8,-19,-35) to (-6,-12,-20). The northern transect changed from (-82,-68,-73) to (-82,-65,-62). Full per-image gains and offsets are in quality.radiometry. Original imagery remains selectable.

Pilot tile 307500_6672000 delivered 275 contours and 44490 splats in 37.41 seconds. Peak memory 975466496 bytes. The local GeoPackage needed a temporary writable copy of the bundled PROJ database. No source was changed. Runtime PLY positions exposed a loader axis discrepancy. The viewer now checks decoded positions against the PLY records and corrects signs in the scene.

### Full run and resource use

* Initial destination free space 490777497600 bytes. Initial project size 1304010087 bytes. Estimated additional full output allowance 3910359600 bytes plus 512 MiB temporary reserve. The full expansion used 356.36 seconds. Contour cgroup peak 287268864 bytes, reference worker peak 718303232 bytes. These measurements exclude the browser, VM overhead, image builds and audits.
* Reused the 45 LAZ, 42 GLB and 5 m GeoTIFF DTM. Eight pilot results reused. The full run wrote 43 contour products and 288 reference products. Three pilot outputs (GeoPackage, one contour strip and reference index) were replaced in place. No additional obsolete files required separate deletion. No project backup or parallel version directory was created.
* Final outputs include 168 PNGs (246972890 bytes), 126 PLYs (100829400 bytes), 42 contour strips and one GeoPackage (21082112 bytes). There are 11996 low, 76199 medium and 1711502 high vegetation splats at stride 20. Georeferenced coordinates, class counts, representative corrected colors and all managed hashes passed. The global contour database contains 1252 index, 4932 standard and 5837 auxiliary contours. SQLite integrity and EPSG:3067 checks passed. All 71 normalized texture edge pairs and 3395 contour boundary vertices matched. Both JSON schemas validated.
* Legacy base migration and subsequent software metadata refresh each reused 139 base files and updated the manifest. The independent settings file preserves processing options. The first equivalent-settings test detected 38 unnecessary PNG replacements caused by integer versus floating-point cache keys. SHA-256 values did not change. The interrupted zero-byte temporary file was cleaned. After normalization the repeated update reused 43 contour and 296 reference products, wrote zero files of spatial content and took 31.67 seconds. Total project size was 1690899120 bytes in 483 files, with 490388262912 bytes available on the destination drive.
* Fourteen automated tests passed. New coverage includes class priority with negative heights, ownership boundaries, insufficient space, failed writer cleanup, DTM masking, dependency invalidation, user content and project origin preservation. No real topographic map was supplied. No production fine-contour run, map accuracy certification, GPU byte measurement, broad hardware benchmarking or external deployment was performed.

### Browser and static delivery

In-app WebGPU test with Babylon.js 9.38.0 verified a terrain pick with zero ground difference, a combined-view vegetation pick 16.59 m above the DTM and an isolated vegetation pick 20.69 m above the DTM with terrain hidden. Observed normalized imagery, shaded relief, elevation colors, solid and dashed contour overlays, and retained vegetation. Loaded tile count fell from eight to two after reducing radius from 1600 to 300 m. This checks eviction behavior, not actual GPU memory reclamation. Local static HTTP preview of nine selected files rendered one terrain tile and normalized imagery without a processing backend. The preview was temporary. The original viewer remained running independently.

Known limits include no adaptive mesh LOD, no contour smoothing or simplification controls, texture-space line widths, affine quantile matching instead of arbitrary histogram transfer, RGB GeoTIFF input for optional maps, and no direct browser job execution. The mixed-scene test used generated vegetation, not a separately supplied splat-only survey. Coverage gaps in the original DTM remain. A full multi-file update is not transactional. Treat owner metadata and local control files as trusted and verify before distribution.

## Phase 2.1.1 • Fiskars review

Local Babylon.js 9.38.0 WebGPU browser, 1280 × 720. Tested labels from two camera directions, all classes together, blue and purple changes, fine off and reload after terrain eviction (8 → 2 → 8). Coverage gaps remain. The 5 m DTM gives indicative 0.5 m lines only. Vertical datum unconfirmed. Counts at 25 / 5 / 2.5 / 0.5 m were 1252 / 4932 / 5837 / 48748. Three near-edge mismatches disappeared after rounding before splitting. All 16808 edge vertices matched across 71 borders. The last split reused the global GeoPackage and replaced 42 strips and the manifest.

Pilot tile 306000_6676500 contained 7147 / 55036 / 1362323 original RGB returns for classes 3 / 4 / 5. Strides 20, 5, 2, 1 give 71278, 284912, 712211, 1424506 points. The comparison reproduces ordinal selection from LAZ with original RGB and quantized coordinates. Production PLY color correction can differ. The fixed cell begins at 306750,6677000. Camera target 306875,6677125,82, radius 85 m, alpha −π/2, beta 1.27. The JPEG header fields are mode, stride, density, scale control and alpha. Ignore unused controls in point and contour views.

| Capture | Method | Points | Control m / alpha | New bytes | ms | FPS |
|---|---|---:|---|---:|---:|---:|
|1|Stride 20|2291|0.65 / .85|522818|117|60|
|2|Stride 5|9230|0.65 / .85|0|17|60|
|3|Stride 2|23079|0.65 / .85|0|20|60|
|4|Stride 1|46131|0.65 / .85|0|21|60|
|5|Adaptive 100%|46131|0.30 / .70|0|33|60|
|6|Adaptive 50%|23067|0.30 / .70|0|12|60.1|
|8|Isotropic 100% after 5%|46131|0.30 / .70|496344|98|60|
|9|Points|46131|default point shader|0|16|60.2|
|10|Adaptive 20%|9228|0.30 / .70|0|6|60|
|11|Unlocked LOD|357736|0.30 / .70|3546626|738|60|
|12|After zoom out|337240|0.30 / .70|0|125|60|

Single observations from local HTTP. Times cover block fetch through mesh submission excluding terrain, first sort and presentation. FPS is a roughly one-second render-loop sample at rest, not sustained navigation throughput. Ordinal comparison deliberately decodes the entire cell. Progressive cold payloads for 5/20/50/100% are 26474/105165/262276/522818 bytes. Decoded cache sizes were 32312/129192/322938/645834 bytes. Unlocked cache fell from 5008304 to 4721360 bytes. These exclude JS objects, staging arrays, sort workers and engine copies. Actual VRAM and total browser RAM were unavailable.

Current local loader recognizes SPLAT, PLY including compressed variants, SPZ and SOG/JSON. Format recognition alone provides no spatial paging guarantee. No codec benchmark or trained-scene regression run was performed. The existing trained path is separate. Derived splats use a 32-byte upload record. Focal and alpha uniforms affect rendering only. Neither avoids downloads, retained buffers or sorting. The custom gzip increments reduce transfer and decoded residency, with the last requested block potentially partially used. Only selected points reach the active mesh. Distance caps at 250/450/650/950 m are 100/50/20/5 percent then zero. Nearest cells win under a 699050-point heuristic budget (128 MiB at 192 bytes each plus 32 MiB headroom). This cannot enforce driver allocation. Plan changes rebuild one combined mesh and dispose the previous one. Threshold crossings can still pop.

Adaptive uses a 0.28–0.62 m occupancy proxy multiplied by control/0.65 and vertical ratio 1.45. This preserves more canopy detail than large fixed splats. Conventional points looked sparse. Individual trees remain indistinct and nadir RGB cannot reconstruct trunks. Prefer adaptive 100% near and 50% medium for review. Full production regeneration awaits approval.

Initial free space 490388262912 bytes. Conservative contour allowance 6811021800 bytes plus 512 MiB, pilot allowance 768 MiB. The pilot packed 16146496 bytes excluding index in 61.7 seconds with 292573184 bytes cgroup peak. Cleaned all 433 owned pilot files. Final project 483 files, 1845903359 bytes, free 490233942016 bytes. No production vegetation replacement. Seventeen unit tests passed including prefix conservation, millimetre border handling and selective static export. The production progressive refresh across all tiles remains untested.
