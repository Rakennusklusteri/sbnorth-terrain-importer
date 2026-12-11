FROM localhost/sbnorth/terrain-audit:0.21.1
WORKDIR /app
COPY assets.py contours.py ./
ENV PROJ_NETWORK=OFF OPENBLAS_NUM_THREADS=1
ENTRYPOINT ["/opt/conda/bin/python","-Bu","contours.py"]