FROM localhost/sbnorth/lidar-colorizer:0.2
COPY terrain.py assets.py base_cache.py /app/
ENV PROJ_NETWORK=OFF RAYON_NUM_THREADS=3 OPENBLAS_NUM_THREADS=1
ENTRYPOINT ["python","-Bu","/app/terrain.py"]