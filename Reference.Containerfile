FROM localhost/sbnorth/ply-to-splat:0.20.1 AS splat
FROM localhost/sbnorth/terrain-importer:0.2.1
WORKDIR /app
COPY --from=splat /app/src/las-to-layers.py /app/converter.py
COPY assets.py reference.py radiometry.py vegetation.py progressive.py ./
ENTRYPOINT ["python","-Bu","reference.py"]