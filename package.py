"""Prepare selected assets using the installed static viewer, with optional temporary preview."""
import argparse
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from export_static import export

def podman(*args):
    return subprocess.check_output(['podman',*args],text=True).strip()

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('project',type=Path)
    p.add_argument('--tiles',nargs='+',required=True)
    p.add_argument('--surfaces',nargs='*',default=[])
    p.add_argument('--vegetation',choices=['3','4','5'],nargs='*',default=[])
    p.add_argument('--contours',action='store_true')
    choice=p.add_mutually_exclusive_group(required=True)
    choice.add_argument('--out',type=Path)
    choice.add_argument('--preview',action='store_true')
    a=p.parse_args()
    with TemporaryDirectory() as work:
        viewer=Path(work)/'viewer'
        cid=podman('create','--pull','never','localhost/sbnorth/terrain-viewer:0.2.1.1')
        try:
            podman('cp',cid+':/usr/share/nginx/html',str(viewer))
        finally:
            podman('rm',cid)
        out=a.out or Path(work)/'site'
        export(a.project,viewer,out,a.tiles,a.surfaces,a.vegetation,a.contours)
        if a.preview:
            import http.server
            from functools import partial
            handler=partial(http.server.SimpleHTTPRequestHandler,directory=str(out))
            with http.server.ThreadingHTTPServer(('127.0.0.1',18783),handler) as server:
                server.timeout=2
                print('Preview at http://127.0.0.1:18783/ for 180 seconds',flush=True)
                import time
                end=time.monotonic()+180
                while time.monotonic()<end:
                    server.handle_request()