# Reconstructed from the installed linux/amd64 runtime and original local recipe.
FROM docker.io/library/python@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    libexpat1=2.9.0-1~deb13u1 libsqlite3-0=3.46.1-7+deb13u2 \
    libstdc++6=14.2.0-19 libgomp1=14.2.0-19 \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir affine==3.0.1 attrs==26.1.0 certifi==2026.11.20 \
    click==8.5.1 click-plugins==1.1.1.2 cligj==0.7.2 laspy==2.7.0 \
    lazrs==0.9.0 numpy==2.4.6 packaging==26.4 plyfile==1.1.5 \
    pyparsing==3.3.3 pyproj==3.7.2 rasterio==1.4.4
ENTRYPOINT ["python"]