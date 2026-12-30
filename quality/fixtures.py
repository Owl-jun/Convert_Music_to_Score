"""Non-musical calibration bursts with exact sample-index labels."""
import json,wave
from pathlib import Path
import numpy as np
from .baseline import ROOT,write,sha

RATE=44100
PARTS=('guitar','piano')
CASES=[
    ('clean','dev','clean',None),('piano','dev',None,'piano'),
    ('overlap','dev','clean','piano'),('distortion_ep','dev','distortion','ep'),
    ('drums_bass','dev',None,None),('silence','dev',None,None),
    ('unison','held-out','clean','piano'),('band','held-out','distortion','synth'),
    ('strum','held-out','clean',None),('sustain','held-out',None,'ep')]

def save(path,x,rate=RATE):
    if path.exists(): raise FileExistsError(path)
    with wave.open(str(path),'wb') as f:
        f.setparams((2,2,rate,0,'NONE',''))
        f.writeframes(np.rint(np.clip(x,-1,1)*32767).astype('<i2').tobytes())

def load(path):
    with wave.open(str(path),'rb') as f:
        if (f.getnchannels(),f.getsampwidth())!=(2,2): raise ValueError('requires stereo PCM16 WAV')
        return np.frombuffer(f.readframes(f.getnframes()),'<i2').reshape(-1,2).astype('float32')/32767,f.getframerate()

def generate(folder):
    folder.mkdir(parents=True,exist_ok=False)
    cases=[]
    for index,(name,split,g,p) in enumerate(CASES):
        rng=np.random.default_rng(910+index)
        d=folder/name
        d.mkdir()
        labels=[]
        tracks={k:np.zeros((RATE*15,2)) for k in (*PARTS,'drums','bass','vocals')}
        def burst(inst,sec,duration,midi,kind):
            start=round(sec*RATE)
            n=round(duration*RATE)
            t=np.arange(n)/RATE
            f=440*2**((midi-69)/12)
            phase=2*np.pi*f*t
            if kind=='synth':
                y=np.tanh(3*np.sin(phase))
            elif kind=='ep':
                y=np.sin(phase+.75*np.sin(phase*2)*np.exp(-4*t))
            elif kind=='noise':
                y=rng.normal(size=n)*.3
            else:
                y=sum(np.sin(phase*h*(1+.00012*h*h*(kind=='piano')))/h**1.4 for h in range(1,7))
                if kind=='distortion': y=np.tanh(y*3)
            y*=np.minimum(1,t/.004)*np.minimum(1,(duration-t)/.018)*np.exp(-(2 if kind=='clean' else .75)*t)
            pan={'guitar':[1,.64],'piano':[.67,1]}.get(inst,[.8,.8])
            tracks[inst][start:start+n]+=.074*y[:,None]*pan
            labels.append(dict(instrument=inst,start=start/RATE,end=(start+n)/RATE,pitch=midi))
        # Isolated pitch probes separated by silence, not a progression.
        for j in range(7):
            at=.53+j*2
            base=int(rng.integers(48,65))
            if g:
                for i in range(3 if name in ('strum','band') else 1):
                    burst('guitar',at+.028*i,.83,base+4*i,g)
            if p:
                for i in range(1 if name=='unison' else 3):
                    burst('piano',at+(.08 if name=='overlap' else 0),1.6 if name=='sustain' else .93,
                          base if name=='unison' else base+7+3*i,p)
            if name in ('band','drums_bass'):
                burst('bass',at,.62,36,'bass')
                if name=='band': burst('vocals',at+.2,.7,70,'synth')
                for delta,drum in [(0,'kick'),(0,'hat'),(.13,'hat'),(.5,'snare'),(.75,'tom'),(1,'cymbal')]:
                    n=int(.1*RATE)
                    t=np.arange(n)/RATE
                    hz={'kick':65,'tom':145,'snare':215}.get(drum)
                    y=np.sin(2*np.pi*hz*t) if hz else np.diff(rng.normal(size=n+1))*.25
                    if drum=='snare': y+=.3*rng.normal(size=n)
                    a=round((at+delta)*RATE)
                    tracks['drums'][a:a+n]+=(.08*y*np.exp(-32*t))[:,None]
                    labels.append(dict(instrument='drums',drum=drum,start=a/RATE))
        mix=sum(tracks.values())
        assert np.max(abs(mix))<1
        files={}
        for k,v in dict(tracks,mix=mix).items():
            save(d/(k+'.wav'),v)
            files[k]=name+'/'+k+'.wav'
        write(d/'labels.json',labels)
        cases.append(dict(id=name,split=split,kind='synthetic',bpm=120,meter=4,offset=0,
                          files=files,labels=name+'/labels.json',timbres=[g,p]))
    write(folder/'manifest.json',dict(schema=1,cases=cases))

if __name__=='__main__':
    generate(ROOT/'signals')

