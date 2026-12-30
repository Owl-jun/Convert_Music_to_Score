"""Fixed proxy protocol. Never writes reference labels or tunes the detector."""
from pathlib import Path
import json,sys,csv
import numpy as np
from backend.drum_ai import decode,acoustic,compare,pairs
from revision31.live import load
from quality.baseline import sha

def read(p): return json.loads(p.read_bytes())

def main(dest):
    dest.mkdir()
    base=Path('data/live')
    v=read(Path('data/revision3/ymt/vocab.json'))
    for name in ['guitar','piano','band']:
        d=base/'paired'/name
        assert sha(base/(name+'.wav'))==read(d/'input.json')['sha256']
        model=decode(read(d/'tokens.json'),v,30)
        print(name,len(model),set(n['channel'] for n in model))
    folder=Path('data/r4smoke')
    assert sha(folder/'input')==sha(base/'band.wav')
    assert np.array_equal(load(next(Path('valid_source').glob('*Stereo Out.wav')))[:1323000],load(base/'band.wav'))
    signal=acoustic(folder)
    compare(model,signal)
    mics=[13,7,8,6,9,10,5]
    flux=[]
    for mic in mics:
        x=load(next(Path('valid_source').glob(f'*{mic:04d}*wav')))[:1323000].mean(1)
        frames=np.lib.stride_tricks.sliding_window_view(np.pad(x,441),882)[::441]
        mag=abs(np.fft.rfft(frames*np.hanning(882)))
        flux.append(np.linalg.norm(np.maximum(0,np.diff(mag,axis=0)),axis=1))
    # Normalize within each half independently. No fitting on either half.
    proxies={m:[] for m in mics}
    for start in (0,1500):
        f=np.array(flux)[:,start:start+1500]
        f/=np.maximum(1e-9,np.percentile(f,99,axis=1,keepdims=True))
        for i,m in enumerate(mics):
            peak=np.lib.stride_tricks.sliding_window_view(np.pad(f[i],3),7).max(1)
            for j in np.flatnonzero((f[i]==peak)&(f[i]>=1)&(f.argmax(0)==i)):
                proxies[m].append((start+j)/100)
    with (dest/'review.csv').open('x',newline='') as out:
        rows=csv.writer(out)
        rows.writerow(['engine','seconds','GM','peer_s','reviewed_seconds','reviewed_GM','notes'])
        for engine,events in [('model',model),('acoustic',signal)]:
            for n in sorted(events,key=lambda n:n['start']):
                rows.writerow([engine,n['start'],n['pitch'],n.get('modelStart',n.get('acousticStart','')),'','',''])
    for p in sorted({n['pitch'] for n in model+signal}):
        a,b=([n['start'] for n in events if n['pitch']==p] for events in (model,signal))
        k=len(list(pairs(a,b)))
        print(p,len(a),len(b),k,len(a)-k,len(b)-k)
    for m,gm in zip(mics,[(36,),(38,),(42,46),(51,),(41,43),(45,),(47,48,50)]):
        print('mic',m,len(proxies[m]),end=' ')
        for events in (model,signal):
            a=[n['start'] for n in events if n['pitch'] in gm]
            print(len(a),[len(list(pairs([t for t in a if lo<=t<lo+15],
                                         [t for t in proxies[m] if lo<=t<lo+15]))) for lo in (0,15)],end=' ')
        print()
    (dest/'proxies.json').write_text(json.dumps(proxies))

if __name__=='__main__': main(Path(sys.argv[1]))
