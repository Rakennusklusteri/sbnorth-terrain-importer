// Only derived LiDAR uses this path. Trained scenes retain their own materials.
const forestCache=new Map();
let activeForest, forestKey='', pilot=false, pending, frames=0, clock=performance.now();
const stats=$('forestStats');
scene.onAfterRenderObservable.add(()=>{
  frames++;
  const now=performance.now();
  if(now-clock>=1000){
    $('forestFPS').textContent=activeForest?(1000*frames/(now-clock)).toFixed(1)+' fps':'';
    frames=0;clock=now;
  }
});
function releaseForest(){
  if(activeForest){
    layerStates=layerStates.filter(s=>s!==activeForest);
    activeForest.meshes[0].dispose(false,true);
    activeForest=null;
  }
  forestKey='';stats.textContent='';
}
function resetForest(){
  pending?.abort();forestCache.clear();releaseForest();
}
function forestPlan(layers){
  const pos=V.TransformCoordinates(camera.position,modelRoot.getWorldMatrix().clone().invert());
  const mode=$('forestMode').value;
  const candidates=[];
  for(const layer of layers){
    const f=layer.forest;
    if(!f)continue;
    if(f.schema!=='sbnorth.forest/1'||f.record!==14||String(f.origin)!==String(project.origin))throw Error('Virheellinen metsäviite');
    for(const c of f.cells){
      if(!on('veg'+c.code))continue;
      const dx=pos.x+project.origin[0]-c.x-125,dy=pos.y+project.origin[1]-c.y-125;
      const d=Math.hypot(dx,dy,pos.z-camera.target.y);
      if(pilot&&on('lockCell')?(c.x!==306750||c.y!==6677000):d>950)continue;
      candidates.push({c,d});
    }
  }
  const plan=[];
  // Reserve 32 MiB for padding and overhead in addition to the per-point allowance.
  let remaining=Math.floor(128*1024**2/192);
  for(const {c,d} of candidates.sort((a,b)=>a.d-b.d)){
    const fixed=pilot&&on('lockCell');
    const pct=fixed?val('density'):Math.min(val('density'),d<250?100:d<450?50:d<650?20:5);
    let needed=Math.min(remaining,Math.ceil(c.count*(mode==='stride'?100:pct)/100));
    for(const b of c.blocks){
      if(!needed)break;
      const take=Math.min(needed,b.count);
      plan.push({c,b,take});needed-=take;remaining-=take;
    }
  }
  return plan.sort((a,b)=>a.b.file.localeCompare(b.b.file));
}
async function updateForest(layers){
  modeControls();
  const plan=forestPlan(layers),mode=$('forestMode').value,stride=val('ordinal');
  const key=JSON.stringify([mode,stride,plan.map(({b,take})=>[b.sha256,take])]);
  if(key===forestKey)return;
  const keep=new Set(plan.map(q=>q.b.file));
  for(const name of forestCache.keys())if(!keep.has(name))forestCache.delete(name);
  if(!plan.length){releaseForest();return;}
  const t0=performance.now(),queue=plan.filter(q=>!forestCache.has(q.b.file));
  const ctrl=pending=new AbortController();
  const transferred=queue.reduce((n,q)=>n+q.b.size,0);
  try{
    await Promise.all(Array.from({length:5},async()=>{
      while(queue.length){
        const {b}=queue.shift();
        const response=await fetch(url(b),{cache:'no-store',signal:ctrl.signal});
        if(!response.ok)throw Error(b.file);
        const data=await new Response(response.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
        if(data.byteLength!==14*b.count)throw Error('Virheellinen lohko');
        if(ctrl.signal.aborted)return;
        forestCache.set(b.file,new DataView(data));
      }
    }));
  }catch(e){ctrl.abort();throw e;}
  if(ctrl.signal.aborted)return;
  const buffer=new ArrayBuffer(32*plan.reduce((n,q)=>n+q.take,0));
  const floats=new Float32Array(buffer),bytes=new Uint8Array(buffer);
  const [e,n,z]=project.origin;
  let count=0;
  for(const {c,b,take} of plan){
    const raw=forestCache.get(b.file);
    for(let i=0;i<take*14;i+=14){
      if(mode==='stride'&&raw.getUint8(i+11)%stride)continue;
      const j=count++*8;
      floats[j]=c.x-e+raw.getUint16(i,true)/100;
      floats[j+1]=c.y-n+raw.getUint16(i+2,true)/100;
      floats[j+2]=raw.getInt32(i+4,true)/100-z;
      const adaptive=mode==='adaptive';
      const scale=adaptive?raw.getUint8(i+13)/100:.65;
      floats[j+3]=floats[j+4]=scale;
      floats[j+5]=scale*(adaptive?1.45:1);
      bytes.set([raw.getUint8(i+8),raw.getUint8(i+9),raw.getUint8(i+10),255,255,128,128,128],4*j+24);
    }
  }
  releaseForest();
  if(!count)return;
  let mesh;
  if(mode==='points'){
    mesh=new B.Mesh('Pisteet',scene);
    const v=new B.VertexData();
    v.positions=new Float32Array(3*count);v.colors=new Float32Array(4*count);
    v.indices=Uint32Array.from({length:count},(_,i)=>i);
    for(let i=0;i<count;i++){
      v.positions.set(floats.subarray(i*8,i*8+3),3*i);
      for(let j=0;j<4;j++)v.colors[i*4+j]=bytes[i*32+24+j]/255;
    }
    v.applyToMesh(mesh);
    const mat=mesh.material=new B.StandardMaterial('Pisteet',scene);
    mat.disableLighting=true;mat.emissiveColor=B.Color3.White();mat.pointsCloud=true;mat.pointSize=3;
    mesh.isPickable=false;
  }else{
    mesh=new B.GaussianSplattingMesh('Metsä',null,scene);
    mesh.updateData(count*32===buffer.byteLength?buffer:buffer.slice(0,count*32),undefined,{flipY:false});
    mesh.material.onBindObservable.add(()=>{
      const fx=mesh.subMeshes[0]?.effect,p=camera.getProjectionMatrix().m,k=val('sigma')/.65;
      fx?.setFloat2('focal',engine.getRenderWidth()*p[0]*k/2,engine.getRenderHeight()*p[5]*k/2);
      fx?.setFloat('alpha',val('opacityVeg'));
    });
  }
  mesh.parent=modelRoot;mesh.computeWorldMatrix(true);
  activeForest={meshes:[mesh],countKnown:true,count,engineCount:count,referenceVeg:true,label:'Metsä',ref:anchor,checkbox:{checked:true}};
  if(mode!=='points')layerStates.push(activeForest);
  forestKey=key;
  const decoded=[...forestCache.values()].reduce((s,d)=>s+d.byteLength,0);
  stats.textContent=count+' p · '+transferred+' B · '+Math.round(performance.now()-t0)+' ms · CPU '+decoded+' B';
}
function modeControls(){
  const mode=$('forestMode').value;
  $('density').disabled=mode==='stride';
  $('ordinal').disabled=mode!=='stride';
  $('sigma').disabled=$('opacityVeg').disabled=mode==='points';
}
$('forestMode').onchange=modeControls;
$('pilot').onclick=()=>$('openTerrain').onclick({pilot:true});
for(const k of ['sigma','density','opacityVeg']){
  const show=()=>$(k+'Out').textContent=$(k).value;
  $(k).oninput=show;show();
}