"""Publish only the contour dependencies. Leave all other layer records untouched."""
import json
import sqlite3
from assets import Store, fingerprint, sha
from datetime import datetime, timezone

def publish():
    s=Store('/project')
    path=s.target('reference.json')
    if sha(path)!=s.files['reference.json']['sha256']:
        raise ValueError('Edited reference manifest')
    doc=json.loads(path.read_bytes())
    db=sqlite3.connect('file:/project/derived/contours.gpkg?immutable=1',uri=True)
    counts=dict(db.execute('select class,count(*) from contours group by class'))
    record=s.files['derived/contours.gpkg']
    if sha(s.target('derived/contours.gpkg'))!=record['sha256']:
        raise ValueError('Changed contour database')
    if not counts.get('fine') or db.execute('pragma integrity_check').fetchone()[0]!='ok':
        raise ValueError('Fine contours missing or corrupt')
    for tile in doc['layers']:
        file='derived/'+tile['tile']+'/contours.json'
        if sha(s.target(file))!=s.files[file]['sha256']:
            raise ValueError(file)
        tile['contours']=dict(file=file,**s.files[file])
    doc['contourSource']=record['sha256']
    doc['quality']['contourCounts']=counts
    doc['parameters']['fine']=True
    key=fingerprint('fine1',{k:v for k,v in doc.items() if k!='history'})
    doc['history'].append(dict(software='sbnorth-contours',version='0.2.1.1',
                               time=datetime.now(timezone.utc).isoformat()))
    s.put('reference.json',key,lambda p:p.write_text(json.dumps(doc,indent=2)),'reference')
    print(counts,s.report)

if __name__=='__main__':
    publish()