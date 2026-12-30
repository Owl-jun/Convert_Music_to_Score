from pathlib import Path
import json,time,psutil,pymupdf
from backend.audio import *
from backend.notation import musicxml,render

def run(seconds):
    folder=Path('data')/str(seconds)
    folder.mkdir(parents=True,exist_ok=True)
    t=np.arange(RATE*seconds)/RATE
    x=.2*(np.sin(2*np.pi*110*t)+np.sin(2*np.pi*440*t))*(t%2<1)
    save(folder/'signal.wav',x)
    start=time.perf_counter()
    mix=decode(folder/'signal.wav')
    a=time.perf_counter()
    bands=separate(mix)
    b=time.perf_counter()
    raw=[]
    for i,band in enumerate(bands):
        save(folder/f'{i}.wav',band)
        raw.append(detect(band))
    c=time.perf_counter()
    print(seconds,[len(r) for r in raw], [r[:2] for r in raw])
    assert all(len(r)==seconds//2 and all(e['pitch']==p for e in r) for r,p in zip(raw,[45,69]))
    s=score(raw)
    (folder/'raw.json').write_text(json.dumps(raw))
    (folder/'score.musicxml').write_text(musicxml(s))
    (folder/'score.pdf').write_bytes(render(s,'NODE Score | Signal test'))
    stop=time.perf_counter()
    print('decode split detect+save notation total', [round(v,3) for v in (a-start,b-a,c-b,stop-c,stop-start)],'peak',getattr(psutil.Process().memory_info(),'peak_wset',None))
    with pymupdf.open(folder/'score.pdf') as doc:
        print(len(doc),'pages')
        for page in doc:
            page.get_pixmap().save(folder/f'{page.number}.png')

if __name__=='__main__':
    run(30)
    run(180)
