// Inside the existing viewer's scene initializer. Keep the ENU modelRoot convention.
{
  const openTerrain = document.createElement('button');
  openTerrain.textContent = 'Avaa maastomalli';
  const selection = document.createElement('select');
  selection.multiple = true;
  selection.size = 4;
  const inspectProject = document.createElement('button');
  inspectProject.textContent = 'Lue projektin ruudut';
  $('panel').prepend(inspectProject, selection, openTerrain);
  let project;
  inspectProject.onclick = async () => {
    try {
      const response = await fetch('/datasets/manifest.json', {cache:'no-store'});
      const data = await response.json();
      if (data.schema !== 'sbnorth.spatial' || data.version !== '0.1.0' ||
          data.horizontal !== 'EPSG:3067' || data.origin.length !== 3 ||
          !data.origin.every(Number.isFinite)) throw Error('Virheellinen projekti');
      selection.replaceChildren();
      for (const layer of data.layers) {
        if (layer.type === 'terrain' && layer.format === 'GLB' &&
            /^tiles\/-?\d+_-?\d+\/terrain\.glb$/.test(layer.file)) {
          selection.add(new Option(layer.tile, layer.file, false, true));
        }
      }
      project = data;
      statusText.textContent = selection.length + ' maastoruutua';
    } catch (e) { statusText.textContent = String(e); }
  };
  openTerrain.onclick = async () => {
    const files = Array.from(selection.selectedOptions, o => o.value);
    if (busy || !project || !files.length) return;
    busy = true;
    try {
      unload();
      const [x,y,z] = project.origin;
      anchor = {o:{x,y,z},vertical:project.vertical,crs:project.horizontal};
      modelRoot.rotation.set(-Math.PI/2,0,0);
      currentName = project.id;
      for (const file of files) {
        statusText.textContent = file;
        const result = await BABYLON.SceneLoader.ImportMeshAsync('', '/datasets/', file, scene, undefined, '.glb');
        // Our single-node GLB stores (E,H,-N). Undo Babylon's handedness
        // wrapper and express that in the existing viewer's ENU parent.
        const root = result.meshes[0];
        root.parent = modelRoot;
        root.rotationQuaternion = null;
        root.scaling.set(1,1,1);
        root.rotation.set(Math.PI/2,0,0);
        result.meshes.filter(m=>m.getTotalVertices()).forEach(m=>m.metadata={dtm:true});
        importedMeshes.push(...result.meshes);
        modelMeshes.push(...result.meshes.filter(m => m.getTotalVertices()));
      }
      fitModel();
      $('metadata').textContent = JSON.stringify(project,null,2);
      $('verticalWarning').textContent = project.vertical || 'Korkeusjärjestelmä tuntematon';
    } catch (e) {
      unload();
      statusText.textContent = String(e);
    } finally { busy = false; }
  };
}