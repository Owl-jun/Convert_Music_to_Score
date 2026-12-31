"""Conservative cymbal suggestions for an existing separated drum score."""
import numpy as np
from bisect import bisect_left


def spectra(x, rate):
    hop = round(rate*.01)
    size = 4*hop
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(x, (hop, size)), size)[::hop]
    window = np.hanning(size)/size
    # 25 Hz bins at both 16 and 44.1 kHz. Keep full spectra only for the
    # bell/ride range, and aggregate higher bands in small batches.
    blocks = []
    for start in range(0, len(frames), 256):
        mag = np.abs(np.fft.rfft(frames[start:start+256]*window))
        bands = [np.linalg.norm(mag[:,a:b],axis=1) for a,b in
                 [(15,80),(80,160),(160,300),(320,600 if rate>=32000 else 320)]]
        blocks.append(np.column_stack([*bands,mag[:,64:240]]).astype('f'))
    return np.vstack(blocks)


def candidates(x, rate, score):
    spec = spectra(x, rate)
    mid,body,treble,air = spec[:,:4].T
    high = np.hypot(treble,air)
    # Require an independent high-frequency onset. A lingering wash under
    # the next bass drum must not create a new cymbal.
    background = np.pad(high,(4,0))
    rise = high-np.maximum(background[:-4],background[1:-3])
    floor = max(.0003,float(np.percentile(rise,99))*.12)
    tick = 60/score['bpm']/score.get('divisions',4)
    notes=score['parts'][0]['notes']
    ticks=sorted(n['t'] for n in notes)
    for index,n in enumerate(notes):
        sounds = {n['p'],*n.get('extra',[])}
        if sounds & {None,44,46,49,51,52,53,55,57,59}: continue
        center = round((score.get('offset',0)+n['t']*tick)*100)
        # Adaptive 32nd scores still have long 16th-only stretches. Bound
        # each search by its actual neighbours rather than empty grid slots.
        loc=bisect_left(ticks,n['t'])
        prev=ticks[loc-1] if loc else n['t']-100
        nxt=ticks[loc+1] if loc+1<len(ticks) else n['t']+100
        left=max(0,center-min(6,int((n['t']-prev)*tick*50)))
        right=min(len(high),center+min(6,int((nxt-n['t'])*tick*50))+1)
        if left>=right: continue
        j = left+int(rise[left:right].argmax())
        if j+16>=len(high) or rise[j]<max(floor,.38*high[j]): continue
        peak = float(high[j:j+4].max())
        if high[j]<.55*peak: continue
        # Stop at a second bright attack. Do not combine short closed hats.
        end = min(j+38,len(high))
        later = np.flatnonzero((rise[j+4:end]>.38*peak)&(rise[j+4:end]>.42*high[j+4:end]))
        if len(later): end = j+4+int(later[0])
        if end-j<14: continue
        tail = high[j+3:end]/peak
        sustain = float(np.median(tail[5:11]))
        if sustain<.20 or np.min(tail[:10])<.105: continue
        ring = spec[j+2:end,4:]
        avg = ring.mean(axis=0)
        k = int(avg.argmax())
        narrow = np.linalg.norm(ring[:,max(0,k-1):k+2],axis=1)
        stable = float(np.median(narrow/np.maximum(np.linalg.norm(ring,axis=1),1e-9)))
        broad = float(np.median(body[j+3:end]/np.maximum(high[j+3:end],1e-9)))
        late = float(np.median(tail[20:26])) if len(tail)>=24 else None
        yield dict(index=index,time=j/100,before=42 if 42 in sounds else None,
                   sustain=sustain,stable=stable,broad=broad,late=late,
                   brightness=float(peak/max(mid[j:j+4].max(),1e-8)),
                   air=float(air[j:j+4].max()/peak))


def suggest(x, rate, score):
    """Propose a single class per aligned attack. Abstain on ambiguous tails."""
    changes=[]
    for c in candidates(x,rate,score):
        late=c['late']
        if c['stable']>.46 and c['sustain']>.26:
            pitch,reason=51,'ring'
        elif (late is not None and late>.30 and c['stable']<.32 and
              c['broad']>.38 and c['sustain']>.40 and c['brightness']>.40):
            pitch,reason=49,'wash'
        elif (c['stable']<.36 and c['brightness']>.65 and
              (c['before']==42 or c['air']>.60) and
              (late is None or late<.19) and c['sustain']>.26):
            pitch,reason=46,'decay'
        else:
            continue
        changes.append(dict(index=c['index'],time=c['time'],before=c['before'],
                            after=pitch,reason=reason))
    return changes


def infer(mix):
    """Use the existing verified local model on the 16 kHz mono mix."""
    from revision3.direct import runtime
    from .drum_ai import decode
    adapter,sessions,vocab=runtime()
    size=vocab['segment']
    segments=np.pad(mix,(0,-len(mix)%size)).reshape(-1,size)
    rows,_=adapter.transcribe_segments(*sessions,segments)
    return [h for h in decode(rows,vocab,len(mix)/16000) if h['pitch'] in (42,46,49,51)]


def compare(score, acoustic, model):
    """Never apply two competing classes to one slot or count a hit twice."""
    notes=score['parts'][0]['notes']
    slots={n['t']:i for i,n in enumerate(notes)}
    ticks=sorted(slots)
    if not ticks: return []
    tick=60/score['bpm']/score.get('divisions',4)
    offset=score.get('offset',0)
    by_index={}
    for hit in model:
        if hit['pitch'] not in (42,46,49,51): continue
        t=hit['start']-offset
        j=bisect_left(ticks,t/tick)
        slot=min(ticks[max(0,j-1):j+1],key=lambda k:abs(t-k*tick))
        if t<0 or abs(t-slot*tick)>.05: continue
        by_index.setdefault(slots[slot],{})[hit['pitch']]=hit['start']
    proposals={c['index']:dict(c,source='sound') for c in acoustic}
    for i,classes in by_index.items():
        n=notes[i]
        sounds={n['p'],*n.get('extra',[])}
        if sounds & {None,44,46,49,51,52,53,55,57,59}: continue
        if i in proposals:
            c=proposals[i]
            if c['after'] in classes and abs(c['time']-classes[c['after']])<=.05:
                c['source']='both'
            else:
                c.update(source='conflict',alternatives=sorted(classes))
        elif len(classes)==1 and 42 not in classes:
            p,time=next(iter(classes.items()))
            proposals[i]=dict(index=i,time=time,before=42 if 42 in sounds else None,
                              after=p,source='model',reason='model')
    return sorted(proposals.values(),key=lambda c:(c['source']!='both',c['time']))
