"""Publish package-level CycloneDX reports without account paths or contact details."""
import json
from pathlib import Path

folder=Path('sbom')
folder.mkdir(exist_ok=True)
for image in ('contours','reference','terrain-importer','terrain-viewer','terrain-ui'):
    report=json.loads(Path('audit',image+'.cdx.json').read_bytes())
    # Omit file hashes and package maintainer contacts from public inventories.
    comps=[{k:v for k,v in c.items() if k in ('type','bom-ref','name','version','purl','licenses','cpe')}
           for c in report['components'] if c['type']!='file']
    metadata=report['metadata']
    metadata['component']['name']='localhost/sbnorth/'+image+(':0.2.1' if image=='terrain-importer' else ':0.2.1.1')
    metadata['properties']=[p for p in metadata.get('properties',[]) if '@' not in p['value']]
    published={k:report[k] for k in ('bomFormat','specVersion','serialNumber','version')}
    published.update(metadata=metadata,components=comps)
    (folder/(image+'.cdx.json')).write_text(json.dumps(published,indent=2)+'\n',encoding='utf8')
    print(image,len(comps))