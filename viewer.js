// Runs in the existing Babylon viewer's start() scope.
{
 const B=BABYLON, V=B.Vector3, tiles=new Map();
 const box=document.createElement('section');
 box.innerHTML=`<strong>Maastoviite · 2.1.1</strong><button id="pilot" hidden>Metsäkoe</button><div id="forestStats"></div><small id="forestFPS"></small>
 <button id="openTerrain">Avaa maastomalli</button><small id="refStatus"></small>
 <label>Pinta<select id="surface"><option value="original">Alkuperäinen ortokuva</option>
 <option value="normalized">Tasattu ortokuva</option><option value="map">Maastokartta</option>
 <option value="hill">Rinnevarjostus</option><option value="elevation">Korkeusvärit</option>
 <option value="slope">Kaltevuus (0–90°)</option><option value="plain">Tekstuuriton</option></select></label>
 <details><summary>Pinnan asetukset</summary>
 <label>Peittävyys<input id="surfaceAlpha" type="range" min="0" max="1" step=".05" value="1"></label>
 <label>Varjostus<input id="shade" type="range" min="0" max="1" step=".05" value="0"></label>
 <label>Lataussäde (m)<input id="distance" type="number" min="50" max="10000" value="1600"></label>
 <label><input id="showTerrain" type="checkbox" checked> Näytä maasto</label></details>
 <details><summary>Korkeuskäyrät</summary>
 ${['index','standard','auxiliary','fine'].map((k,i)=>`<label><input type="checkbox" id="${k}" ${i<3?'checked':''}> ${[25,5,2.5,.5][i]} m · leveys <input type="number" min=".1" max="12" step=".1" id="${k}Width" value="${[2.5,1.3,1,.6][i]}"></label>`).join('')}
 <label>Tarkkuuskäyrän väri<input style="height:36px;padding:2px" type="color" id="fineColor" value="#ac734c"></label>
 <output id="swatch"></output>
 <select id="palette" aria-label="Värimalli"><option value="">Oma väri</option><option value="#ac734c">Ruskea</option><option value="#0077ff">Sininen</option><option value="#c00076">Purppura</option></select>
 <small id="fineStatus"></small>
 <label>Viiva (m)<input type="number" id="dash" min="1" value="9"></label>
 <label>Väli (m)<input type="number" id="gap" min="1" value="5"></label>
 <label>Peittävyys<input id="lineAlpha" type="range" min="0" max="1" step=".05" value=".8"></label>
 <label><input type="checkbox" id="labels"> Korkeusluvut</label>
 <label>Tekstikoko<input type="number" id="fontSize" value="14" min="6"></label>
 <label>Joka n:s viiva<input type="number" id="labelStep" min="1" value="6"></label></details>
 <details id="forestPanel"><summary>Kasvillisuus</summary>
 <div id="progressControls">
 <select aria-label="Esitys" id="forestMode"><option value="adaptive">Mukautuva</option><option value="voxel">Vokseli</option><option value="points">Pisteet</option><option value="stride">Järjestys</option></select>
 <label id="comparison">Joka n:s<select id="ordinal"><option>20</option><option>5</option><option>2</option><option>1</option></select><input id="lockCell" type="checkbox" checked> Lukitse koeruutu</label>
 <label>Tiheys % <output id="densityOut"></output><input id="density" type="range" min="5" max="100" value="100"></label>
 <label>Koko m <output id="sigmaOut"></output><input id="sigma" type="range" min=".05" max="1.5" step=".05" value=".65"></label>
 <label>Peittävyys <output id="opacityVegOut"></output><input id="opacityVeg" type="range" min="0" max="1" step=".05" value=".85"></label></div>
 ${[3,4,5].map((k,i)=>`<label><input type="checkbox" id="veg${k}"> ${['Matala','Keskikorkea','Korkea'][i]}</label>`).join('')}
 <small id="vegetationInfo"></small></details>
 <small id="pickStatus"></small><hr>`;
 $('panel').prepend(box);
 box.querySelectorAll('input[type=checkbox]').forEach(x=>x.style.width='auto');
 const val=k=>Number($(k).value), on=k=>$(k).checked;
 let project,working=false,epoch=0,style=0;
 const labels=document.createElement('canvas');
 Object.assign(labels.style,{position:'fixed',inset:'0',pointerEvents:'none'});
 canvas.after(labels);
 let previous='';
 scene.onAfterRenderObservable.add(()=>{
   const w=canvas.clientWidth,h=canvas.clientHeight;
   const signature=[style,epoch,tiles.size,w,h,...scene.getTransformMatrix().m].join(',');
   if(signature===previous)return;
   previous=signature;
   const ctx=labels.getContext('2d');
   if(labels.width!==w||labels.height!==h){labels.width=w;labels.height=h;}
   ctx.clearRect(0,0,w,h);
   if(!project || !on('labels') || !on('showTerrain') || camera.position.y<camera.target.y)return;
   const viewport=new B.Viewport(0,0,w,h),occupied=new Set();
   const size=Math.max(8,Math.min(36,val('fontSize')));
   ctx.font='bold '+size+'px Arial';ctx.textAlign='center';ctx.textBaseline='middle';
   ctx.lineWidth=3;ctx.strokeStyle='#fffcf2';ctx.lineJoin='round';
   const [e,n,z]=project.origin;
   for(const t of tiles.values()){
     if(!t.lines)continue;
     const [left,,,north]=t.layer.bounds;
     let ordinal=0;
     for(const [height,key,,line] of t.lines){
       if(!on(key)||line.length<16||++ordinal%Math.max(1,val('labelStep')))continue;
       const mid=Math.floor(line.length/2);
       const projectAt=idx=>V.Project(new V(left+line[idx][0]-e,north-line[idx][1]-n,height-z),
         modelRoot.getWorldMatrix(),scene.getTransformMatrix(),viewport);
       const p=projectAt(mid);
       if(p.z<=0||p.z>=1||p.x<18||p.y<size||p.x>w-18||p.y>h-size)continue;
       const px=Math.floor(p.x/size), py=Math.floor(p.y/size);
       if(occupied.has(px+':'+py))continue;
       const a=projectAt(mid-2),b=projectAt(mid+2);
       let angle=Math.atan2(b.y-a.y,b.x-a.x);
       if(angle>Math.PI/2)angle-=Math.PI;
       if(angle< -Math.PI/2)angle+=Math.PI;
       for(let i=-3;i<=3;i++)for(let j=-3;j<=3;j++)occupied.add((px+i)+':'+(py+j));
       ctx.save();ctx.translate(p.x,p.y);ctx.rotate(angle);
       ctx.fillStyle=key==='fine'?$('fineColor').value:'#63320f';
       ctx.strokeText(String(height),0,0);ctx.fillText(String(height),0,0);ctx.restore();
     }
   }
 });
 fetch('./datasets/derived/forest-pilot/index.json',{method:'HEAD',cache:'no-store'})
   .then(r=>{$('pilot').hidden=!r.ok||!r.headers.get('content-type')?.includes('json');}).catch(()=>{});
 const report=t=>$('refStatus').textContent=t;
 const url=asset=>{
   if(!/^(derived|tiles)\/[\w/-]+\.(glb|png|ply|bin|json)$/.test(asset.file)) throw Error('Virheellinen polku');
   return './datasets/'+asset.file+'?v='+encodeURIComponent(asset.sha256);
 };
 async function get(path) {
   const r=await fetch(path,{cache:'no-store'});
   if(!r.ok) throw Error(path+' '+r.status);
   return r;
 }
 function draw(ctx,lines,scale) {
   ctx.save();ctx.translate(1,1);ctx.scale(scale,scale);
   ctx.globalAlpha=val('lineAlpha');ctx.lineJoin='round';
   for(const [,k,d,line] of lines) {
     if(!on(k)) continue;
     ctx.lineWidth=val(k+'Width')/scale;
     ctx.strokeStyle=k==='fine'?$('fineColor').value:'#75431e';
     ctx.setLineDash(k==='auxiliary'?[val('dash'),val('gap')]:[]);
     ctx.lineDashOffset=d;
     ctx.beginPath();for(const [x,y] of line)ctx.lineTo(x,y);ctx.stroke();

   }
   ctx.restore();
 }
 async function paint(t) {
   const version=style, kind=$('surface').value;
   const ctx=t.tex.getContext(), n=project.pixels, layers=t.layer.surfaces||{};
   async function blend(key,alpha,op) {
     const blob=key==='original'?t.original:(t.sourceKey===key?t.sourceBlob:await (await get(url(layers[key]))).blob());
     if(key!=='original'){t.sourceKey=key;t.sourceBlob=blob;}
     const bitmap=await createImageBitmap(blob);
     ctx.globalCompositeOperation=op;ctx.globalAlpha=alpha;ctx.drawImage(bitmap,0,0,n+2,n+2);
     bitmap.close();
   }
   ctx.globalAlpha=1;ctx.globalCompositeOperation='source-over';ctx.fillStyle='#deded7';
   ctx.fillRect(0,0,n+2,n+2);
   if(kind!=='plain'){
     if(kind!=='original' && val('surfaceAlpha')<1) await blend('original',1,'source-over');
     await blend(kind,val('surfaceAlpha'),'source-over');
   }
   if(val('shade') && layers.hill)await blend('hill',val('shade'),'multiply');
   ctx.globalCompositeOperation='source-over';
   if(t.layer.contours && ['index','standard','auxiliary','fine'].some(on)){
     t.lines??=await (await get(url(t.layer.contours))).json();
     draw(ctx,t.lines,n/project.grid);
   }
   if(version===style && !t.mesh.isDisposed()){t.tex.update(false);t.style=version;previous='';}
 }
 async function terrain(layer) {
   const data=await (await get(url(layer))).arrayBuffer(), view=new DataView(data);
   const length=view.getUint32(12,true);
   const doc=JSON.parse(new TextDecoder().decode(new Uint8Array(data,20,length)));
   const image=doc.bufferViews[doc.images[0].bufferView], start=28+length+image.byteOffset;
   const original=new Blob([data.slice(start,start+image.byteLength)],{type:'image/png'});
   const src=URL.createObjectURL(new Blob([data]));
   let result;
   try{result=await B.SceneLoader.ImportMeshAsync('','',src,scene,undefined,'.glb');}
   finally{URL.revokeObjectURL(src);}
   const root=result.meshes[0],mesh=result.meshes.find(m=>m.getTotalVertices());
   root.parent=modelRoot;root.rotationQuaternion=null;root.scaling.set(1,1,1);root.rotation.set(Math.PI/2,0,0);
   mesh.metadata={dtm:true};
   const tex=new B.DynamicTexture(layer.id,project.pixels+2,scene,false,B.Texture.BILINEAR_SAMPLINGMODE);
   tex.wrapU=tex.wrapV=B.Texture.CLAMP_ADDRESSMODE;
   const mat=new B.StandardMaterial(layer.id,scene);
   mat.disableLighting=true;mat.emissiveColor=B.Color3.White();mat.backFaceCulling=false;
   mat.diffuseTexture=tex;
   const old=mesh.material;mesh.material=mat;old?.dispose(true,true);
   return {layer,root,mesh,tex,original,veg:new Map()};
 }
 function removeVeg(t,k) {
   const state=t.veg.get(k);
   layerStates=layerStates.filter(l=>l!==state);
   state.meshes.forEach(m=>m.dispose(false,true));t.veg.delete(k);
 }
 function evict(id,t){
   for(const k of t.veg.keys())removeVeg(t,k);
   t.root.dispose(false,true);t.tex.dispose();tiles.delete(id);
 }
 const priorUnload=unload;
 unload=function(){epoch++;resetForest();project=null;for(const [id,t] of tiles)evict(id,t);priorUnload();};
 async function vegetation(t){
   for(const [k,asset] of Object.entries(t.layer.vegetation||{})){
     if(!on('veg'+k)){if(t.veg.has(k))removeVeg(t,k);continue;}
     if(t.veg.has(k))continue;
     const bytes=await (await get(url(asset))).arrayBuffer();
     const header=new TextDecoder().decode(bytes.slice(0,512));
     const offset=header.indexOf('end_header\n')+11;
     const raw=new DataView(bytes,offset);
     const src=URL.createObjectURL(new Blob([bytes]));
     let result;
     try {result=await B.SceneLoader.ImportMeshAsync('','',src,scene,undefined,'.ply');}
     finally {URL.revokeObjectURL(src);}
     const meshes=result.meshes.filter(m=>m instanceof B.GaussianSplattingMesh);
     if(!meshes.length)throw Error('PLY: ei splatteja');
     // The loader may invert Y. Check multiple positions against the actual
     // fourteen-float ENU records before choosing a sign for each axis.
     for(const m of meshes){
       const data=m._splatPositions;
       if(!data)throw Error('Puuttuvat splattikoordinaatit');
       m.parent=modelRoot;m.rotationQuaternion=null;m.rotation.setAll(0);
       for(let axis=0;axis<3;axis++){
         let sign=1;
         for(let j=0;j<Math.min(16,asset.count);j++){
           const source=raw.getFloat32(j*56+axis*4,true),loaded=data[4*j+axis];
           if(Math.abs(Math.abs(source)-Math.abs(loaded))>.002)throw Error('PLY-koordinaattivirhe');
           if(Math.abs(source)>.001)sign=Math.sign(source*loaded);
         }
         m.scaling[['x','y','z'][axis]]=sign;
       }
       m.computeWorldMatrix(true);
     }
     const state={meshes,countKnown:true,count:asset.count,engineCount:asset.count,
       referenceVeg:true,label:'Kasvillisuus '+k,ref:anchor,checkbox:$('veg'+k)};
     t.veg.set(k,state);layerStates.push(state);
   }
 }
 async function reconcile(){
   if(!project || working || busy)return;
   working=true;
   const token=epoch;
   try{
     const o=V.TransformCoordinates(camera.target,modelRoot.computeWorldMatrix(true).clone().invert());
     const x=o.x+project.origin[0], y=o.y+project.origin[1];
     const metric=({bounds:[l,b,r,t]})=>Math.hypot(Math.max(l-x,0,x-r),Math.max(b-y,0,y-t));
     const ordered=project.layers.slice().sort((a,b)=>metric(a)-metric(b));
     const wanted=ordered.filter(a=>metric(a)<=val('distance')).slice(0,9);
     if(!wanted.length)wanted.push(ordered[0]);
     for(const [id,t] of tiles)if(!wanted.includes(t.layer))evict(id,t);

     for(const a of wanted){
       let t=tiles.get(a.id);
       if(!t){
         t=await terrain(a);
         if(token!==epoch){evict(a.id,t);return;}
         tiles.set(a.id,t);
       }
       while(t.style!==style && token===epoch)await paint(t);
       t.mesh.isVisible=on('showTerrain');
       if(!a.forest)await vegetation(t);
       if(token!==epoch){evict(a.id,t);return;}
       report(tiles.size+' / '+project.layers.length+' ruutua · '+[...tiles.values()].reduce((s,t)=>s+t.veg.size,0)+' kasvillisuustasoa');
     }
     await updateForest(wanted);
     if(activeForest)report(tiles.size+' / '+project.layers.length+' ruutua · dynaaminen kasvillisuus');
   }catch(e){report(String(e));console.error(e);}finally{working=false;}
 }
 const swatch=()=>{
   const color=$('fineColor').value;
   $('swatch').textContent=color.toUpperCase();
   $('swatch').style.cssText='display:block;border-left:32px solid '+color+';padding:3px 8px';
 };
 function availability(hasFine) {
   for(const k of ['fine','fineWidth','fineColor','palette'])$(k).disabled=!hasFine;
   if(!hasFine)$('fine').checked=false;
   $('fineStatus').textContent=hasFine?'0,5 m · suuntaa antava. Maastoruudukko '+project.quality.step+' m. Korkeustarkkuutta ei ole vahvistettu.':'Tarkkuuskäyrät on muodostettava ensin.';
 }
 swatch();availability(false);
 box.addEventListener('input',e=>{
   if(e.target.id==='fineColor'){
     $('palette').value='';swatch();style++;reconcile();
   }
 });
 box.onchange=e=>{
   if(e.target.id==='palette' && e.target.value){$('fineColor').value=e.target.value;swatch();}
   if(!e.target.closest('#forestPanel'))style++;
   reconcile();
 };
 $('openTerrain').onclick=async(event)=>{
   if(working || busy)return;
   try{
     const res=await fetch('./datasets/reference.json',{cache:'no-store'});
     const p=await (res.ok?res:await get('./datasets/manifest.json')).json();
     if(p.schema!=='sbnorth.spatial'||p.horizontal!=='EPSG:3067'||p.origin.length!==3||!p.origin.every(Number.isFinite))throw Error('Virheellinen viite');
     p.layers=p.layers.filter(l=>l.type==='terrain' && l.format==='GLB');
     if(!p.layers.length)throw Error('Ei maastoa');
     pilot=!!event.pilot;
     if(pilot){
       const f=await (await get('./datasets/derived/forest-pilot/index.json')).json();
       p.layers=p.layers.filter(l=>l.tile===f.tile);
       p.layers[0].forest=f;
     }
     unload();project=p;
     $('progressControls').hidden=!p.layers[0].forest;
     $('comparison').hidden=!pilot;
     $('forestMode').querySelector('[value=stride]').disabled=!pilot;
     $('forestMode').value=pilot?'stride':'adaptive';
     $('forestPanel').open=pilot;
     for(const k of ['index','standard','auxiliary'])$(k).checked=!pilot;
     for(const k of [3,4,5])$('veg'+k).checked=pilot;
     if(pilot)$('fine').checked=false;
     availability(!!p.quality?.contourCounts?.fine);
     const [x,y,z]=p.origin;
     anchor={o:{x,y,z},crs:p.horizontal,vertical:p.vertical};
     modelRoot.position.setAll(0);modelRoot.rotation.set(-Math.PI/2,0,0);
     const [l,b,r,t]=p.layers[Math.floor(p.layers.length/2)].bounds;
     p.grid??=r-l;p.pixels??=1500;
     const east=p.layers.length===1?(l+r)/2:x,north=p.layers.length===1?(b+t)/2:y;
     camera.setTarget(new V(east-x,40-z,y-north));camera.alpha=-Math.PI/2;camera.beta=.45;
     camera.radius=fitRadius=p.grid*.83;camera.upperRadiusLimit=30000;camera.maxZ=60000;
     if(pilot){
       $('lockCell').checked=true;
       camera.setTarget(new V(306875-x,82-z,y-6677125));
       camera.beta=1.27;camera.radius=85;
     }
     $('surface').value='original';
     for(const opt of $('surface').options)opt.disabled=!['plain','original'].includes(opt.value)&&!p.layers[0].surfaces?.[opt.value];
     $('vegetationInfo').textContent=p.layers[0].forest?'LAZ RGB · 3 m vokselit':' Väri, koko ja peittävyys muodostuksessa: '+[p.parameters?.color,p.parameters?.scale,p.parameters?.opacity].join(' · ');
     $('pickStatus').textContent=p.vertical||'Korkeusjärjestelmä tuntematon';
     report('Ladataan…');await reconcile();
   }catch(e){report(String(e));}
 };
 setInterval(reconcile,600);
}