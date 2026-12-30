"""Original elementary bass tests; local track diagnostics without truth labels."""
import sys
from pathlib import Path
import numpy as np
from backend import audio,stems,bass,sheets
from backend.drum_ai import pairs

def fixtures():
    for name,notes in [
        ('repeat',[(33,2)]*8),('sustain',[(33,16)]),
        ('low',[(23,4),(28,4),(23,4),(28,4)]),
        ('legato',[(38,4),(41,4),(43,4),(38,4)]),
        ('octaves',[(28,4),(40,4),(28,4),(40,4)]),
        ('strong harmonic',[(31,4),(35,4),(31,4),(35,4)]),
        ('bleed',[(36,8),(31,8)]),('held with spill',[(40,16)])]:
        signal=[np.zeros(3200)]
        truth=[]
        at=2
        for p,d in notes:
            truth.append((at,p,d))
            t=np.arange(d*1600)/audio.RATE
            phase=2*np.pi*440*2**((p-69)/12)*t
            tone=.3*np.sin(phase)+.09*np.sin(2*phase)+.03*np.sin(3*phase)
            if name=='strong harmonic': tone=.095*np.sin(phase)+.37*np.sin(2*phase)
            if name=='repeat': tone*=np.exp(-7*t)
            if name=='held with spill':
                tone=.16*np.sin(phase)+.03*np.sin(2*np.pi*608*t)*np.exp(-35*(t%.2))
            if name=='bleed':
                tone+=.04*np.sin(2*np.pi*510*t)+.08*np.random.default_rng(5).normal(size=len(t))*np.exp(-60*(t%.2))
            signal.append(tone)
            at+=d
        yield name,np.concatenate(signal+[np.zeros(3200)]),truth


def evaluate():
    totals=np.zeros(8,int)
    for name,x,truth in fixtures():
        legacy=sheets.bass_line(x,3200)
        raw=bass.detect(x)
        grid=bass.project(raw,150)
        def score(notes):
            return [(n['t'],n['p'],n['d']) for n in notes]
        def matches(events):
            return sum(len(list(pairs([t*.1 for t,p,d in truth if p==k],
                                      [t for t,p in events if p==k]))) for k in {p for t,p,d in truth})
        old=score(legacy)
        new=score(grid)
        counts=[len(truth),len(old),len(raw),matches([(t*.1,p) for t,p,d in old]),
                matches([(n['start'],n['pitch']) for n in raw]),len(set(old)&set(truth)),len(set(new)&set(truth)),len(new)]
        totals+=counts
        print(name,counts,new)
    truth,old,raw,on0,on1,exact0,exact1,grid=totals
    print('totals',totals)
    print('legacy grid-as-onset / raw F1',2*on0/(truth+old),2*on1/(truth+raw))
    print('score F1',2*exact0/(truth+old),2*exact1/(truth+grid))


def timing_check():
    # Separate stress check. Repeated plucks vary in strength, decay and timing.
    rng=np.random.default_rng(440)
    counts=np.zeros(7,int)
    for bpm in (92,128,176):
        unit=15/bpm
        for midi in (23,28,37,45):
            grid=np.arange(2,26,2)
            starts=np.rint((grid*unit+rng.uniform(-.016,.016,len(grid)))*audio.RATE).astype(int)
            x=np.zeros(round(28*unit*audio.RATE))
            for i,start in enumerate(starts):
                stop=starts[i+1] if i+1<len(starts) else round(26*unit*audio.RATE)
                t=np.arange(stop-start)/audio.RATE
                phase=2*np.pi*440*2**((midi-69)/12)*t
                tone=np.sin(phase)+rng.uniform(.1,.9)*np.sin(phase*2)
                x[start:stop]=tone*rng.uniform(.08,.32)*np.exp(-rng.uniform(2,10)*t)
            x+=rng.normal(0,.001,len(x))
            raw=bass.detect(x)
            new=bass.project(raw,bpm)
            old=sheets.bass_line(x,audio.RATE*unit*2)
            def exact(score):
                return sum(n['p']==midi and n['t'] in grid and n['d']==2 for n in score)
            matched=list(pairs(starts/audio.RATE,[n['start'] for n in raw if n['pitch']==midi]))
            counts+=[len(starts),len(raw),len(matched),len(new),exact(new),len(old),exact(old)]
    n,r,m,g,h,l,k=counts
    print('stress truth/raw/pairs/grid/exact/legacy/exact',counts)
    print('stress F1 raw, grid, legacy grid',2*m/(n+r),2*h/(n+g),2*k/(n+l))


def tracks(folder):
    for label,x in [('separated',stems.read_wave(folder/'bass.wav')),
                    ('mix',stems.read_wave(folder/'mix.wav')),
                    ('mic',audio.decode(next(Path('valid_source').glob('*0002*wav')))),
                    ('band',audio.decode(Path('data/live/band.wav')))]:
        x=x[:30*audio.RATE]
        raw=bass.detect(x)
        def count(p): return len(p),sum(a==b for a,b in zip(p,p[1:]))
        print(label,'raw',count([n['pitch'] for n in raw]))
        for bpm in [75,150]:
            print(bpm,*[count([n['p'] for n in grid]) for grid in
                       (sheets.bass_line(x,480000/bpm),bass.project(raw,bpm))])
        if label=='separated':
            print('first',[(n['start'],n['pitch']) for n in raw[:7]],bass.project(raw,150)[:7])

if __name__=='__main__':
    evaluate()
    timing_check()
    if len(sys.argv)>1: tracks(Path(sys.argv[1]))
