// Runs in the existing Babylon viewer's start() scope.
{
 const B=BABYLON, V=B.Vector3, tiles=new Map();
 const box=document.createElement('section');
 box.innerHTML=`<strong>Maastoviite · 2.1</strong>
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
 <label>Apukäyrän väri<input type="color" id="fineColor" value="#ac734c"></label>
 <label>Viiva (m)<input type="number" id="dash" min="1" value="9"></label>
 <label>Väli (m)<input type="number" id="gap" min="1" value="5"></label>
 <label>Peittävyys<input id="lineAlpha" type="range" min="0" max="1" step=".05" value=".8"></label>
 <label><input type="checkbox" id="labels"> Korkeusluvut</label>
 <label>Tekstikoko<input type="number" id="fontSize" value="14" min="6"></label>
 <label>Joka n:s viiva<input type="number" id="labelStep" min="1" value="6"></label></details>
 <details><summary>Kasvillisuus</summary>
 ${[3,4,5].map((k,i)=>`<label><input type="checkbox" id="veg${k}"> ${['Matala','Keskikorkea','Korkea'][i]}</label>`).join('')}
 <small id="vegetationInfo"></small></details>
 <small id="pickStatus"></small><hr>`;
 $('panel').prepend(box);
 box.querySelectorAll('input[type=checkbox]').forEach(x=>x.style.width='auto');
 const val=k=>Number($(k).value), on=k=>$(k).checked;
 let project,working=false,epoch=0,style=0,overview=false;
 const report=t=>$('refStatus').textContent=t;
 const url=asset=>{
   if(!/^(derived|tiles)\/[\w/-]+\.(glb|png|ply|json)$/.test(asset.file)) throw Error('Virheellinen polku');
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
   let i=0;
   for(const [h,k,d,line] of lines) {
     if(!on(k) || (overview && k==='fine')) continue;
     ctx.lineWidth=val(k+'Width')/scale;
     ctx.strokeStyle=k==='fine'?$('fineColor').value:'#75431e';
     ctx.setLineDash(k==='auxiliary'?[val('dash'),val('gap')]:[]);
     ctx.lineDashOffset=d;
     ctx.beginPath();for(const [x,y] of line)ctx.lineTo(x,y);ctx.stroke();
     if(on('labels') && line.length>15 && ++i%val('labelStep')===0){
       ctx.font='bold '+val('fontSize')/scale+'px sans-serif';
       ctx.fillStyle=ctx.strokeStyle;ctx.fillText(String(h),...line[Math.floor(line.length/2)]);
     }
   }
   ctx.restore();
 }
 async function paint(t) {
   const version=style, kind=$('surface').value;
   const ctx=t.tex.getContext(), n=project.pixels, layers=t.layer.surfaces||{};
   async function blend(key,alpha,op) {
     const blob=key==='original'?t.original:await (await get(url(layers[key]))).blob();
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
   t.tex.update(false);t.style=version;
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
 unload=function(){epoch++;project=null;for(const [id,t] of tiles)evict(id,t);priorUnload();};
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
     if(overview!==(camera.radius>3000)){overview=!overview;style++;}
     for(const a of wanted){
       let t=tiles.get(a.id);
       if(!t){
         t=await terrain(a);
         if(token!==epoch){evict(a.id,t);return;}
         tiles.set(a.id,t);
       }
       if(t.style!==style)await paint(t);
       t.mesh.isVisible=on('showTerrain');
       await vegetation(t);
       if(token!==epoch){evict(a.id,t);return;}
       report(tiles.size+' / '+project.layers.length+' ruutua · '+[...tiles.values()].reduce((s,t)=>s+t.veg.size,0)+' kasvillisuustasoa');
     }
   }catch(e){report(String(e));console.error(e);}finally{working=false;}
 }
 box.onchange=()=>{style++;reconcile();};
 $('openTerrain').onclick=async()=>{
   if(working || busy)return;
   try{
     const res=await fetch('./datasets/reference.json',{cache:'no-store'});
     const p=await (res.ok?res:await get('./datasets/manifest.json')).json();
     if(p.schema!=='sbnorth.spatial'||p.horizontal!=='EPSG:3067'||p.origin.length!==3||!p.origin.every(Number.isFinite))throw Error('Virheellinen viite');
     p.layers=p.layers.filter(l=>l.type==='terrain' && l.format==='GLB');
     if(!p.layers.length)throw Error('Ei maastoa');
     unload();project=p;
     const [x,y,z]=p.origin;
     anchor={o:{x,y,z},crs:p.horizontal,vertical:p.vertical};
     modelRoot.position.setAll(0);modelRoot.rotation.set(-Math.PI/2,0,0);
     const [l,b,r,t]=p.layers[Math.floor(p.layers.length/2)].bounds;
     p.grid??=r-l;p.pixels??=1500;
     const east=p.layers.length===1?(l+r)/2:x,north=p.layers.length===1?(b+t)/2:y;
     camera.setTarget(new V(east-x,40-z,y-north));camera.alpha=-Math.PI/2;camera.beta=.45;
     camera.radius=fitRadius=p.grid*.83;camera.upperRadiusLimit=30000;camera.maxZ=60000;
     $('surface').value='original';
     for(const opt of $('surface').options)opt.disabled=!['plain','original'].includes(opt.value)&&!p.layers[0].surfaces?.[opt.value];
     $('vegetationInfo').textContent=' Väri, koko ja peittävyys muodostuksessa: '+[p.parameters?.color,p.parameters?.scale,p.parameters?.opacity].join(' · ');
     $('pickStatus').textContent=p.vertical||'Korkeusjärjestelmä tuntematon';
     report('Ladataan…');await reconcile();
   }catch(e){report(String(e));}
 };
 setInterval(reconcile,600);
}