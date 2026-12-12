FROM localhost/sbnorth/viewer:0.3-test7.3
COPY navigation.js viewer.js forest.js /tmp/
RUN cd /usr/share/nginx/html && grep -q 'No Gaussian center found' index.html && \
    sed -i 's/const tol=Math.max(.1,t\*\.002);/const tol=Math.max(.1,t*(l.referenceVeg?.005:.002));/' index.html && \
    sed -i '/No Gaussian center found/i if(referencePick(ray,best,depth))return;' index.html && \
    sed -i '/engine.runRenderLoop/r /tmp/navigation.js' index.html && \
    sed -i '/engine.runRenderLoop/r /tmp/viewer.js' index.html && \
    sed -i '/setInterval(reconcile,600);/r /tmp/forest.js' index.html && \
    sed -i 's|"/lib/|"./lib/|g;s|/datasets/|./datasets/|g' index.html && grep -q openTerrain index.html