FROM localhost/sbnorth/viewer:0.3-test7.3
COPY viewer.js /tmp/viewer.js
RUN cd /usr/share/nginx/html && grep -q 'engine.runRenderLoop' index.html && sed -i '/engine.runRenderLoop/r /tmp/viewer.js' index.html && grep -q openTerrain index.html