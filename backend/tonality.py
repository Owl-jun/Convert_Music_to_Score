"""Global major/minor estimate and contextual triad ranking."""
import numpy as np

ROOTS='C Db D Eb E F Gb G Ab A Bb B'.split()
# Krumhansl-Kessler major/minor pitch-class profiles in tonic-relative order.
PROFILES=[[6.35,2.23,3.48,2.33,4.38,4.09,2.52,5.19,2.39,3.66,2.29,2.88],
          [6.33,2.68,3.52,5.38,2.60,3.53,2.54,4.75,3.98,2.69,3.34,3.17]]
SCALES=[[0,2,4,5,7,9,11],[0,2,3,5,7,8,10]]
FIFTHS=[0,-5,2,-3,4,-1,-6,1,-4,3,-2,5]
SHARP='C C# D D# E F F# G G# A A# B'.split()

def histogram(notes,start=0,end=5000):
    weights=np.zeros(12)
    for note in notes:
        duration=min(end,note['t']+note['d'])-max(start,note['t'])
        if duration>0 and note['p'] is not None:
            weights[note['p']%12]+=duration
    return weights/max(1,weights.sum())

def key_for(melody,bass,frames):
    voice=histogram(melody)
    low=histogram(bass)
    mix=np.sum(frames,axis=0) if frames else np.zeros(12)
    evidence=.5*voice+.2*low+.3*mix/max(1,mix.sum())
    evidence/=max(1e-8,evidence.sum())
    if np.count_nonzero(evidence>.035)<5 or evidence.std()<.015: return None
    ranking=[]
    for minor,profile in enumerate(PROFILES):
        for tonic in range(12):
            fit=np.corrcoef(evidence,np.roll(profile,tonic))[0,1]
            ranking.append((fit,tonic,minor))
    ranking.sort(reverse=True)
    fit,tonic,minor=ranking[0]
    if fit<.5 or fit-ranking[1][0]<.035: return None
    return make_key(tonic,minor)

def make_key(tonic,minor):
    fifths=FIFTHS[(tonic+3*minor)%12]
    names=list(SHARP if fifths>0 else ROOTS)
    if fifths==-6: names[11]='Cb'
    scale=[(tonic+n)%12 for n in SCALES[minor]]
    return dict(name=names[tonic]+(' minor' if minor else ' major'),scale=scale,
                notes=[names[n] for n in scale],fifths=fifths)

def diatonic(key):
    scale=key['scale']
    for i,r in enumerate(scale):
        third,fifth=scale[(i+2)%7],scale[(i+4)%7]
        suffix='dim' if (fifth-r)%12==6 else ('m' if (third-r)%12==3 else '')
        yield [r,third,fifth],key['notes'][i]+suffix

def triad(weights,key=None,voice=None,low=None):
    if weights.max()<=0: return '?'
    voice=np.zeros(12) if voice is None else voice
    low=np.zeros(12) if low is None else low
    ranking=[]
    candidates=diatonic(key) if key else (
        ([r,(r+third)%12,(r+7)%12],name+suffix)
        for r,name in enumerate(ROOTS) for third,suffix in [(4,''),(3,'m')])
    for pcs,label in candidates:
        tones=weights[pcs]
        coverage=tones.sum()
        if min(tones)<.12*weights.max() or coverage<.39: continue
        score=coverage+.13*voice[pcs].sum()+.14*low[pcs[0]]
        ranking.append((score,label))
    ranking.sort(reverse=True)
    if not ranking or ranking[0][0]<.54: return '?'
    if len(ranking)>1 and ranking[0][0]-ranking[1][0]<.045: return '?'
    return ranking[0][1]

