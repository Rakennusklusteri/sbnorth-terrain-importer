"""Owned base files. Adopt only the recorded outputs of the original importer."""
import json
import re
import tempfile
from pathlib import Path
from assets import Store, atomic, checked, fingerprint, sha


class BaseCache(Store):
    def __init__(self,out,project,estimate):
        self.root=out.resolve(strict=True)
        self.check_space(estimate)
        self.path=checked(self.root,'base-generated.json')
        self.used=set()
        self.report=dict(reused=0,generated=0,removed=0)
        self.state=dict(owner='sbnorth.base/1',project=project['id'],files={})
        if self.path.exists():
            old=json.loads(self.path.read_bytes())
            if any(old.get(k)!=self.state[k] for k in ('owner','project')):
                raise ValueError('Unrecognized base ownership')
            self.state=old
        self.files=self.state['files']
        self.recover_scratch()
        if 'pending' in self.state:
            name,record=self.state.pop('pending')
            p=self.target(name)
            if p.exists() and sha(p)==record['sha256']:
                self.files[name]=record
            self.save()
        marker=self.target('manifest.json')
        if not self.path.exists() and marker.exists():
            doc=json.loads(marker.read_bytes())
            if doc['id']!=project['id'] or doc['origin']!=project['origin'] or doc['inputs']!=project['settings']['inputs']:
                raise ValueError('Cannot adopt unrelated base project')
            if project['settings']['software']!='6667117d5072694b1482c81eee7be57cf88d6df628fa97d8a8c4f9e9c7954337':
                raise ValueError('Missing base ownership file')
            for layer in doc['layers']:
                name=layer['file']
                if sha(self.target(name))!=layer['sha256']:
                    raise ValueError('Modified legacy file '+name)
                self.adopt(name)
            for key,stats in doc['quality']['tiles'].items():
                self.adopt_group(key,stats)
            points=[x for x in doc['inputs'] if x['kind']=='points']
            for i,item in enumerate(points):
                stats=doc['quality']['clouds'].get(item['id'])
                if stats is not None:
                    self.adopt_group('clouds/'+str(i),stats)
            self.adopt('manifest.json')
            self.state['legacy']=project['settings']
            self.save()

    def target(self,name):
        if not re.fullmatch(r'(manifest\.json|dtm\.tif|tiles/-?\d+_-?\d+/(terrain\.glb|done\.json)|clouds/\d+/(\d+-[a-z]+\.laz|done\.json))',name):
            raise ValueError('Unsupported managed file '+name)
        return checked(self.root,name)

    def adopt(self,name):
        p=self.target(name)
        self.files[name]=dict(key='legacy',group='base',sha256=sha(p),size=p.stat().st_size)

    def adopt_group(self,key,stats):
        marker=key+'/done.json'
        if json.loads(self.target(marker).read_bytes())!=stats:
            raise ValueError('Edited checkpoint '+key)
        if any(self.files[key+'/'+p]['sha256']!=v for p,v in stats['hashes'].items()):
            raise ValueError('Legacy layer mismatch')
        self.adopt(marker)

    def reuse(self,name,key,legacy):
        if legacy and self.files.get(name,{}).get('key')=='legacy':
            self.files[name]['key']=key
        return self.current(name,key)

    def batch(self,prefix,key,action,legacy=False):
        marker=prefix+'/done.json'
        if self.reuse(marker,key,legacy):
            data=json.loads(self.target(marker).read_bytes())
            if all(self.reuse(prefix+'/'+p,key,legacy) for p in data['hashes']):
                return data
        with tempfile.TemporaryDirectory(dir=self.root,prefix='.sbn-stage-') as tmp:
            folder=Path(tmp)
            data=action(folder)
            data['hashes']={}
            for p in folder.iterdir():
                name=prefix+'/'+p.name
                rec=self.put(name,key,lambda f:p.replace(f),'base')
                data['hashes'][p.name]=rec['sha256']
            # A missing output can require a re-run even if the old receipt survived.
            if marker in self.files:
                self.files[marker]['key']='pending'
            self.put(marker,key,lambda p:p.write_text(json.dumps(data)),'base')
            return data