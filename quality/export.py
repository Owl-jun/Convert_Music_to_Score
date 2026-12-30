"""Offline layout regression; PDFs are not ground truth."""
import argparse,json,subprocess,time
from pathlib import Path
from backend import notation
from .baseline import write

def render(folder):
    inputs=sorted(folder.rglob('score.json'))
    files=[]
    for source in inputs:
        for name,score in json.loads(source.read_text(encoding='utf8')).items():
            dest=source.with_name(name+'.pdf')
            if dest.exists(): raise FileExistsError(dest)
            # An experimental piano transcription is not the app's RH/LH arrangement.
            score.setdefault('provenance','experiment')
            files.append(dict(pdf=str(dest),html=notation.render(score,'Diagnostic / '+name,True)))
    if not files: raise ValueError('missing score.json')
    t=time.perf_counter()
    subprocess.run(['node','quality/export.mjs'],input=json.dumps(files).encode(),check=True)
    write(folder/'pdf-report.json',dict(files=len(files),printSeconds=time.perf_counter()-t,scope='layout only'))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folders',type=Path,nargs='+')
    for folder in p.parse_args().folders: render(folder)

