"""Reproducible synthetic onset + class check, not a music accuracy benchmark."""
import numpy as np
from backend import sheets,drumtrack
from backend.audio import RATE

def run():
    rng=np.random.default_rng(48)
    truth=set()
    actual=[set(),set()]
    for bpm in [87,111,132,155]:
        tick=RATE*15/bpm
        audio=np.zeros(round(66*tick))
        for i in range(64):
            t=np.arange(1800)/RATE
            at=round(i*tick+rng.uniform(0,.018)*RATE)
            noise=rng.normal(size=len(t))
            sources={36:np.sin(2*np.pi*(rng.uniform(49,74)*t+1-np.exp(-65*t)))*np.exp(-32*t),
                     38:(.66*np.sin(2*np.pi*rng.uniform(175,244)*t)+.27*noise)*np.exp(-29*t),
                     42:.25*np.diff(noise,prepend=0)*np.exp(-72*t)}
            for pitch,probability in zip(sources,[.22,.18,.43]):
                if rng.random()<probability:
                    audio[at:at+len(t)]+=rng.uniform(.25,.6)*sources[pitch]
                    truth.add((bpm,i,pitch))
        for j,detect in enumerate([sheets.percussion,drumtrack.detect]):
            for n in detect(audio,tick*2):
                for p in [n['p']]+n['extra']:
                    actual[j].add((bpm,n['t']*(2 if j==0 else 1),p))
    for tag,pred in zip(['v3','v4'],actual):
        for pitch in (36,38,42,None):
            ref={v for v in truth if pitch is None or v[2]==pitch}
            got={v for v in pred if pitch is None or v[2]==pitch}
            print(tag,pitch,len(ref),len(got),len(ref&got),round(2*len(ref&got)/(len(ref)+len(got)),3))
if __name__=='__main__':run()
