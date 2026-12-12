"""Create a minimal, selected, offline static tree from verified assets."""
import argparse
import json
from pathlib import Path
import shutil
from assets import Store, checked, sha

def export(root,viewer,out,selection,surfaces,vegetation,contours):
    root,viewer,out=map(lambda p:Path(p).resolve(),(root,viewer,out))
    if out.exists() or out.is_relative_to(root) or out.is_relative_to(viewer) or not selection:
        raise ValueError('Choose a new publication path outside project and viewer')
    s=Store(root)
    def verified(name,expected):
        file=checked(root,name)
        if sha(file)!=expected:
            raise ValueError('Unexpected file contents: '+name)
        return file
    source=json.loads(verified('reference.json',s.files['reference.json']['sha256']).read_bytes())
    doc={k:source[k] for k in ('schema','version','horizontal','vertical','origin','grid','pixels','transform','license','attribution')}
    doc['id']='published'
    doc['layers']=[]
    if contours:
        doc['quality']={k:source['quality'][k] for k in ('contourCounts','step') if k in source.get('quality',{})}
    files={}
    def include(rec,suffix):
        name=rec['file']
        if not name.endswith(suffix) or not name.startswith(('derived/tiles/','derived/vegetation/tiles/','tiles/')):
            raise ValueError('Invalid asset')
        files['datasets/'+name]=verified(name,rec['sha256'])
        return {k:rec[k] for k in ('file','sha256','count') if k in rec}
    for t in source['layers']:
        if t['tile'] not in selection:
            continue
        row={k:t[k] for k in ('id','type','geometry','format','tile','bounds')}
        row.update(include(t,'.glb'))
        row['surfaces']={k:include(t['surfaces'][k],'.png') for k in surfaces}
        row['vegetation']={k:include(t['vegetation'][k],'.ply') for k in vegetation if k in t.get('vegetation',{})}
        if vegetation and 'forest' in t:
            forest=t['forest']
            cells=[c for c in forest['cells'] if str(c['code']) in vegetation]
            for c in cells:
                for block in c['blocks']:
                    include(block,'.bin')
            row['forest']={k:forest[k] for k in ('schema','origin','bounds','record','levels','tile')}
            row['forest']['cells']=cells
        if contours:
            row['contours']=include(t['contours'],'.json')
        doc['layers'].append(row)
    if len(doc['layers'])!=len(set(selection)):
        raise ValueError('Requested tile missing')
    if 'map' in surfaces:
        doc['mapAttribution']=source['map']['attribution']
    for path in ('index.html','lib/babylon.js','lib/babylonjs.loaders.min.js'):
        files[path]=checked(viewer,path)
    if sum(f.stat().st_size for f in files.values())+1048576>shutil.disk_usage(out.parent).free:
        raise OSError('Insufficient publication space')
    out.mkdir()
    for path,file in files.items():
        dest=checked(out,path)
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(file,dest)
    (out/'datasets/reference.json').write_text(json.dumps(doc))
    print(len(files)+1,'selected public files')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('project')
    p.add_argument('viewer')
    p.add_argument('output')
    p.add_argument('--tiles',nargs='+',required=True)
    p.add_argument('--surfaces',nargs='*',default=[])
    p.add_argument('--vegetation',choices=['3','4','5'],nargs='*',default=[])
    p.add_argument('--contours',action='store_true')
    a=p.parse_args()
    export(a.project,a.viewer,a.output,a.tiles,a.surfaces,a.vegetation,a.contours)