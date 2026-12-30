import re
import numpy as np
from .audio import RATE

def pitch(frame):
    # Normalized autocorrelation. Prefer the first strong peak to octave errors.
    x=frame-frame.mean()
    ac=np.fft.irfft(abs(np.fft.rfft(x,4096))**2)[:180]
    sums=np.r_[0.,np.cumsum(x*x)]
    lag=np.arange(len(ac))
    ac*=2/(sums[-1]-sums[lag]+sums[len(x)-lag]+1e-9)
    peaks=np.flatnonzero((ac[1:-1]>ac[:-2])&(ac[1:-1]>=ac[2:]))+1
    peaks=peaks[peaks>=19]
    if not len(peaks): return None
    valid=peaks[ac[peaks]>=max(.55,.89*max(ac[peaks]))]
    if not len(valid): return None
    k=valid[0]
    delta=.5*(ac[k-1]-ac[k+1])/(ac[k-1]-2*ac[k]+ac[k+1])
    return float(69+12*np.log2(RATE/(440*(k+delta))))

def lead_line(vocals,backing,step):
    notes=[]
    backup={t:n['p'] for n in backing for t in range(n['t'],n['t']+n['d'],2)}
    gate=max(.003,float(np.std(vocals))*.12)
    for i in range(round(len(vocals)/step)):
        a,b=round(i*step),round((i+1)*step)
        part=vocals[a:b]
        pitches=[]
        for start in range(0,len(part)-959,320):
            frame=part[start:start+960]
            if np.mean(frame**2)<gate**2: continue
            value=pitch(frame)
            if value is not None: pitches.append(value)
        voiced=len(pitches)>=max(2,len(part)/1600)
        midi=round(float(np.median(pitches))) if voiced else backup.get(i*2)
        if midi is None: continue
        source='vocals' if voiced else 'other'
        if notes and notes[-1]['source']==source and notes[-1]['p']==midi and notes[-1]['t']+notes[-1]['d']==2*i:
            notes[-1]['d']+=2
        else: notes.append(dict(t=2*i,d=2,p=midi,source=source))
    return notes

def annotate(notes,words,bpm,offset):
    """Attach lyric text to a display copy without rearticulating sustained notes."""
    display=[dict(n) for n in notes]
    by_note=_anchors(notes,words,bpm,offset)
    for note in display:
        if note.get('source')!='vocals':
            continue
        anchors=[dict(t=t,text=text) for t,text in sorted(by_note.get(note['t'],{}).items())]
        if anchors:
            note.update(lyric=''.join(a['text'] for a in anchors),
                        lyricReview=True,lyricAnchors=anchors)
    return display

def _anchors(notes,words,bpm,offset):
    """Overlap only. Never bridge silence or place text on accompaniment."""
    vocal=[n for n in notes if n.get('source')=='vocals' and n['p'] is not None]
    anchors={}
    for word in words:
        a=(word['start']-offset)*bpm/15
        b=(word['end']-offset)*bpm/15
        if b<=a or b<=0: continue
        matches=[n for n in vocal if n['t']<b and n['t']+n['d']>a]
        if not matches: continue
        units=re.findall(r'[가-힣]|[^가-힣\s]+',word['text'])
        for i,unit in enumerate(units):
            point=a+(i+.5)*(b-a)/len(units)
            n=next((m for m in matches if m['t']<=point<m['t']+m['d']),None)
            if n is None: continue
            # This tick belongs to the text layer only.
            tick=max(n['t'],min(n['t']+n['d']-1,round(a+i*(b-a)/len(units))))
            by_tick=anchors.setdefault(n['t'],{})
            old=by_tick.get(tick,'')
            by_tick[tick]=old+(' ' if old and not i else '')+unit
    return anchors

def align(notes,words,bpm,offset):
    """Revision 2 split display retained for regression comparisons."""
    anchors=_anchors(notes,words,bpm,offset)
    aligned=[]
    for n in notes:
        syllables=anchors.get(n['t'])
        if not syllables:
            aligned.append(n)
            continue
        points=sorted({n['t'],*syllables,n['t']+n['d']})
        for tick,end in zip(points,points[1:]):
            event=dict(n,t=tick,d=end-tick)
            if tick in syllables:
                event.update(lyric=syllables[tick],lyricReview=True)
            aligned.append(event)
    notes[:]=aligned

