// The existing viewer computes Gaussian picks before calling this hook.
function referencePick(ray,best,depth) {
  const mode=$('analysisMode').value;
  const hit=scene.pickWithRay(ray,m=>m.isEnabled() && m.isVisible &&
    (m.metadata?.dtm || m.metadata?.spatialObject));
  const terrain=hit?.hit && (!best || hit.distance<depth);
  if (!terrain && (!best || !anchor || (mode==='inspect' && !best.l.referenceVeg))) return false;
  if (!anchor) return false;
  const V=BABYLON.Vector3;
  const point=terrain ? hit.pickedPoint : V.TransformCoordinates(best.p,best.mesh.getWorldMatrix());
  const inverse=modelRoot.computeWorldMatrix(true).clone().invert();
  const enu=V.TransformCoordinates(point,inverse);
  const {x,y,z}=anchor.o;
  // Intersect the actual DTM triangles below the object, independent of the camera ray.
  const up=V.TransformCoordinates(new V(enu.x,enu.y,100000),modelRoot.getWorldMatrix());
  const down=V.TransformNormal(new V(0,0,-1),modelRoot.getWorldMatrix()).normalize();
  const ground=scene.pickWithRay(new BABYLON.Ray(up,down,200000),m=>m.metadata?.dtm && m.isEnabled());
  const dz=ground?.hit ? enu.z-V.TransformCoordinates(ground.pickedPoint,inverse).z : null;
  const f=n=>n.toFixed(2);
  $('analysisResult').textContent=[
    terrain?'Pinta':'Gaussian','EPSG:3067', 'E '+f(x+enu.x)+' N '+f(y+enu.y),
    'H '+f(z+enu.z)+' m · '+(anchor.vertical||'korkeusjärjestelmä tuntematon'),
    'Paikallinen ENU '+[enu.x,enu.y,enu.z].map(f).join(' '),
    dz===null?'DTM puuttuu':'Δ DTM '+f(dz)+' m'
  ].join('\n');
  $('pickStatus').textContent=$('analysisResult').textContent.replaceAll('\n',' · ');
  if (mode==='navigate' || (mode==='ground' && ground?.hit)) {
    const {alpha,beta,radius}=camera;
    camera.inertialAlphaOffset=camera.inertialBetaOffset=camera.inertialRadiusOffset=0;
    camera.inertialPanningX=camera.inertialPanningY=0;
    camera.setTarget(mode==='ground'?ground.pickedPoint:point,false,true);
    Object.assign(camera,{alpha,beta,radius});
    camera.getViewMatrix(true);
  }
  return true;
}
$('analysisMode').add(new Option('Keskitä maastoon','ground'));
$('analysisMode').add(new Option('Koordinaatit ja korkeusero','compare'));