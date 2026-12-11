"""Shared file ownership and content-addressed invalidation for local adapters."""
import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path


def fingerprint(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True, allow_nan=False).encode()).hexdigest()


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def checked(root, name):
    parts = name.split('/')
    if not all(re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]*', p) for p in parts):
        raise ValueError(f'Unsafe asset name {name}')
    p = root
    for part in parts:
        p = p / part
        if p.is_symlink() or p.resolve() != p:
            raise ValueError('Linked project path')
    return p


def atomic(path, writer):
    path.parent.mkdir(exist_ok=True, parents=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=path.suffix)
    os.close(fd)
    tmp = Path(tmp)
    try:
        writer(tmp)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


class Store:
    def __init__(self, root, estimate=0):
        self.root = Path(root).resolve(strict=True)
        self.check_space(estimate)
        self.project = json.loads(checked(self.root,'project.json').read_bytes())
        self.base = json.loads(checked(self.root,'manifest.json').read_bytes())
        if (self.project['id'] != self.base['id'] or self.project['origin'] != self.base['origin']
                or self.base['horizontal'] != 'EPSG:3067'):
            raise ValueError('Project reference mismatch')
        self.path = checked(self.root,'generated.json')
        self.state = dict(owner='sbnorth.generated/1', project=self.base['id'], files={})
        if self.path.exists():
            old = json.loads(self.path.read_bytes())
            if any(old.get(k)!=self.state[k] for k in ('owner','project')):
                raise ValueError('Unrecognized ownership file')
            self.state = old
        self.files = self.state['files']
        self.used = set()
        self.report = dict(reused=0, generated=0, removed=0)
        self.recover_scratch()
        if 'pending' in self.state:
            name, record = self.state.pop('pending')
            p = self.target(name)
            if p.exists() and sha(p)==record['sha256']:
                self.files[name] = record
            self.save()

    def check_space(self, estimate):
        free = min(shutil.disk_usage(self.root).free, int(os.getenv('HOST_FREE',2**63)))
        if free < estimate + 256*1024**2:
            raise OSError(f'Insufficient disk space: free {free}, estimate {estimate} + 256 MiB reserve')

    def target(self, name):
        if not name.startswith('derived/') and name!='reference.json':
            raise ValueError('Outside managed namespace')
        return checked(self.root,name)

    def verify_base(self):
        for layer in self.base['layers']:
            if sha(checked(self.root,layer['file'])) != layer['sha256']:
                raise ValueError('Stale or changed baseline: '+layer['file'])

    def save(self):
        atomic(self.path,lambda p:p.write_text(json.dumps(self.state,sort_keys=True)))

    def current(self,name,key):
        p = self.target(name)
        rec = self.files.get(name)
        if p.exists():
            if not rec or sha(p)!=rec['sha256']:
                raise ValueError('Protected unowned or edited file: '+name)
            if rec['key']==key:
                self.used.add(name)
                self.report['reused']+=1
                return True
        return False

    def recover_scratch(self):
        if 'scratch' not in self.state:
            return
        target,token=self.state.pop('scratch')
        dest=self.target(target)
        if not re.fullmatch(r'tmp[a-z0-9_]{8}',token):
            raise ValueError('Unexpected scratch token')
        p=dest.with_name(token+dest.suffix)
        if p.is_symlink() or p.resolve()!=p:
            raise ValueError('Linked scratch path')
        if p.exists():
            p.unlink()
        self.save()

    def put(self,name,key,write,group):
        if not self.current(name,key):
            self.check_space(0)
            p = self.target(name)
            def prepare(tmp):
                self.state['scratch']=[name,tmp.stem]
                self.save()
                write(tmp)
                self.state.pop('scratch')
                rec = dict(key=key,sha256=sha(tmp),size=tmp.stat().st_size,group=group)
                self.state['pending'] = [name,rec]
                self.save()
            atomic(p,prepare)
            self.files[name]=self.state.pop('pending')[1]
            self.save()
            self.report['generated']+=1
            self.used.add(name)
        return dict(file=name,**self.files[name])

    def prune(self,groups):
        for name,rec in list(self.files.items()):
            if rec['group'] in groups and name not in self.used:
                p=self.target(name)
                if p.exists():
                    if sha(p)!=rec['sha256']:
                        raise ValueError('Protected modified asset: '+name)
                    p.unlink()
                    self.report['removed']+=1
                del self.files[name]
                self.save()
        print(json.dumps(self.report),flush=True)