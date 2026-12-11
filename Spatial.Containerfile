FROM localhost/sbnorth/spatial-ui:0.1
COPY spatial.html /tmp/spatial.html
RUN cd /ui/static && grep -q '</html>' index.html && sed -i 's|</html>||' index.html && cat /tmp/spatial.html >> index.html && echo '</html>' >> index.html && grep -q mmlPlan index.html