# Phase 2 OCI reproduction record

The processing image requires only the colorizer base. Viewer and Spatial UI are optional. All recorded images are Linux amd64. Localhost names identify Podman storage. No registry distribution is implied. Use a fresh machine or isolated image store for reconstruction to avoid replacing working tags.

## Importer

The original local sbnorth-lidar-colorizer Containerfile installs four Debian packages and six Python roots (numpy, laspy, lazrs, rasterio, plyfile and pyproj). It copies no application source. The standalone colorizer scripts are unnecessary for the importer. [The reconstructed recipe](baseline/Colorizer.Containerfile) pins the observed Debian packages and complete pip freeze, including transitive packages, against the recorded Docker Official Python base. Python 3.11.18, pip 24.0, GDAL 3.10.3. The four Python base layers and six colorizer layers match their respective downstream images.

On a new machine with network access for base provisioning, from the importer checkout run

```powershell
podman build --platform linux/amd64 -f baseline/Colorizer.Containerfile -t localhost/sbnorth/lidar-colorizer:0.2 baseline
podman run --rm --network none localhost/sbnorth/lidar-colorizer:0.2 -c "import rasterio,laspy; print(rasterio.__gdal_version__,laspy.LazBackend.detect_available())"
.\build.ps1
```

The original installation used mutable repositories. The reconstruction has not been built from scratch. Exact packages may require retained Debian repositories and Python wheels. Rebuilding can change IDs and invalidate checkpoints. For byte-identical offline reuse, transfer a trusted archive from the original Podman installation using `podman save --format oci-archive -o colorizer.oci localhost/sbnorth/lidar-colorizer:0.2`, verify the transferred SHA-256, then `podman load -i colorizer.oci`. Compare `podman image inspect --format '{{.Id}}' localhost/sbnorth/lidar-colorizer:0.2` with the recorded ID. Preserve the final importer image the same way for exact resumes. Keep archives outside Git.

## Optional application bases

* [sbnorth-viewer at d51902e](https://github.com/Rakennusklusteri/sbnorth-viewer/tree/d51902eedec1731653796beda1d5694e8bfbe22e) provides the matching index.html and nginx.conf. In that checkout run `podman build -t localhost/sbnorth/viewer:0.3-test7.3 .`. The two-stage build uses Node 22 Alpine, babylonjs and babylonjs-loaders 9.38.0, and nginx Alpine. The observed nginx runtime base matches all eight initial layers. The original intermediate Node builder digest cannot be proven from the final image.
* [sbnorth-ply-to-splat v0.3.0-sbnorth](https://github.com/Rakennusklusteri/sbnorth-ply-to-splat/tree/1c6718395cb6c93d84f422c156c4dcbe01773958) supplies the matching conversion script. In that checkout run `podman build -t localhost/sbnorth/ply-to-splat:0.3 .`. Same Python base. Installed versions were certifi 2026.11.20, numpy 2.4.6, packaging 26.4, plyfile 1.1.5 and pyproj 3.7.2. argparse is part of Python.
* [sbnorth-spatial-ui](https://github.com/Rakennusklusteri/sbnorth-spatial-ui) had no published heads at checkpoint. Its local Containerfile copies app and static into /ui over ply-to-splat:0.3 and installs FastAPI and uvicorn. Build in the original local directory with `podman build -t localhost/sbnorth/spatial-ui:0.1 .` or transfer the trusted image. GitHub alone cannot supply this optional UI. Verified SHA-256 for app/main.py is d6d7f709ee2d2bb1bb9e53d24cf80cc947545aa057bb690782d8b6e90acce5bb and static/index.html is 6b30b309ce83c5c96992daa42afe378d958eff88786d06b67e36f4d390803025.
* Spatial UI adds annotated-doc 0.0.7, annotated-types 0.8.0, anyio 4.16.0, click 8.5.1, fastapi 0.165.0, h11 0.16.0, idna 3.20, opentelemetry-api 1.45.3, pydantic 2.14.4, pydantic_core 2.50.5, starlette 1.10.0, typing-inspection 0.4.5, typing_extensions 4.16.0 and uvicorn 0.55.0 to the recorded converter environment.
* Back in this checkout, `.\build.ps1 -WithUI` builds all three derivatives offline. The standalone classifier and terrain-audit are outside the build chain. No separate published repositories were found for the local classifier or colorizer. Terrain-audit sources are in [sbnorth-ply-to-splat](https://github.com/Rakennusklusteri/sbnorth-ply-to-splat/tree/9774d2a99b72771dd4d5000ff207bc74115bd34a).

## Observed identifiers

| Local image | SHA-256 image ID |
|---|---|
| lidar-colorizer:0.2 | b5c1b552f1cf6beaa7c4865efd367547176e4c9006e93eb96ea7af3523ae0074 |
| terrain-importer:0.1.0 | bba3bc6cdc8b7ff9749b9fe2f58cfa9ddae3344a157ef269bfec02fe31ca294b |
| viewer:0.3-test7.3 | 0e976acbc6d06141398ca0fa57e1517ccd8260b2c6dc989dfe5f52526bad5c95 |
| ply-to-splat:0.3 | 045fe384cbb231b0c610bd09a5e1e9f3a46253d22faecce7fe21dbe5dea79f3d |
| spatial-ui:0.1 | 28bc89a3961bb86a945f92be19d75ee060b780fc90fb06a92052f0675a9d14f2 |

Docker Official image repository digests observed locally for reproducible base selection

* python:3.11-slim sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34
* nginx:alpine sha256:54845972134f849c623fe5cfbedee7e1d35a5708c84a4f36bf9471a9b7aa673d
* node:22-alpine sha256:12f54cafa58d0e96554ae05871e29663ff7241836377dc9a7916449b8adb062c

The [CycloneDX inventory](baseline/importer.cdx.json) covers the importer image only. Syft 1.57.2 scanned a docker archive using audit.ps1. Its archive identity differs from the Podman image ID. The published copy omits author and publisher fields containing email addresses. All 2891 components are retained. Original report SHA-256 dbaa0d696894eacafcdf87fa254634a7a2286a674bbae55a1e188791f9d723e3. The container and checkout terrain.py SHA-256 is 6667117d5072694b1482c81eee7be57cf88d6df628fa97d8a8c4f9e9c7954337.

## Phase 2.1 additions

Use the Phase 2 colorizer, viewer and Spatial UI bases described above. The new importer uses the same colorizer environment. The reference stage copies the exact las-to-layers.py from localhost/sbnorth/ply-to-splat:0.20.1 (SHA-256 909b73dec329b8dd79f0712fce3404e4ada5870fbe26277242d02a8cb2143c1c). This is the Apache-2.0 [SBNorth converter source](https://github.com/Rakennusklusteri/sbnorth-ply-to-splat/tree/9774d2a99b72771dd4d5000ff207bc74115bd34a). Its header, field layout, class palette and spherical harmonic constants are used directly. In that checkout use `podman build -t localhost/sbnorth/ply-to-splat:0.20.1 .` and `podman build -f Containerfile.terrain-audit -t localhost/sbnorth/terrain-audit:0.21.1 .`. The latter supplies GDAL 3.10.3, OGR GeoPackage and Python 3.12. The database is copied into container temporary storage to permit SQLite sidecars under a read-only root. Both builds require prior dependency provisioning. Compare the converter hash before deployment. No clean-machine binary equivalence is claimed. Spatial UI remains an optional unpublished base. Existing classifier and Datahub are not runtime services.

The [public SBOMs](sbom) are CycloneDX package inventories without maintainer contacts and file lists. The raw local reports are ignored by Git. Use audit.ps1 followed by python -B sbom.py. No vulnerability verdict is implied.