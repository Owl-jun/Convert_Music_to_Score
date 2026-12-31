"""Opt-in YourMT3+ percussion review. No audio evidence is a reference label."""
import json
from . import drumtrack,stems
from .sheets import KIT


def decode(rows,vocab,duration):
    hits=[]
    for i,channels in enumerate(rows):
        for channel,tokens in enumerate(channels):
            active=False
            velocity=shift=0
            for index,token in enumerate(tokens):
                kind,value=vocab['events'][token]
                if kind=='EOS': break
                if kind=='tie':
                    active=True
                    velocity=shift=0
                elif active and kind=='shift': shift=value
                elif active and kind=='velocity': velocity=value
                elif active and kind=='drum' and velocity==1:
                    t=i*vocab['segment']/vocab['sample_rate']+shift/vocab['tps']
                    if 0<=t<duration:
                        hits.append(dict(start=t,pitch=value,segment=i,channel=channel,
                                         shift=shift,token=index,velocity=velocity))
    return sorted(hits,key=lambda n:n['start'])


def pairs(a,b,tolerance=.05):
    """Earliest feasible chronological matching, maximum cardinality for one class."""
    left=sorted(range(len(a)),key=a.__getitem__)
    right=sorted(range(len(b)),key=b.__getitem__)
    j=0
    for i in left:
        while j<len(right) and b[right[j]]<a[i]-tolerance-1e-10: j+=1
        if j<len(right) and b[right[j]]<=a[i]+tolerance+1e-10:
            yield i,right[j]
            j+=1


def acoustic(folder):
    x=stems.read_wave(folder/'drums.wav')
    high=drumtrack.high_attacks(stems.read_wave(folder/'drums44.wav'),44100)
    return [dict(start=int(t)/16000,pitch=p,strength=w)
            for t,p,w in drumtrack.supplement(drumtrack.raw_hits(x),high,44100)]


def compare(model,signal):
    for p in {n['pitch'] for n in model}:
        a,b=([n for n in notes if n['pitch']==p] for notes in (model,signal))
        for i,j in pairs([n['start'] for n in a],[n['start'] for n in b]):
            a[i]['acousticStart']=b[j]['start']
            b[j]['modelStart']=a[i]['start']


def project(model,bpm):
    groups={}
    beat,ticks=drumtrack.grid([(n['start'],n['pitch'],1) for n in model],30/bpm,align=False)
    for i,n in enumerate(model):
        if n['pitch'] in KIT:
            groups.setdefault(ticks[i],[]).append(i)
    notes=[]
    for tick,indices in sorted(groups.items()):
        pitches={model[i]['pitch'] for i in indices}
        kicks=pitches & {35,36}
        toms=pitches & {41,43,45}
        if kicks and toms:
            # Preserve both only with independent, close acoustic support.
            supported={model[i]['pitch'] for i in indices
                       if abs(model[i].get('acousticStart',-1)-model[i]['start'])<=.03}
            if not (supported & kicks and supported & toms):
                pitches-=kicks if supported & toms else toms
        pitches=sorted(pitches)
        notes.append(dict(t=tick,d=1,p=pitches[0],extra=pitches[1:],rawIndices=indices,
                          evidence=[dict(pitch=model[i]['pitch'],start=model[i]['start'],
                                         peer=model[i].get('acousticStart')) for i in indices],
                          matched=sum('acousticStart' in model[i] for i in indices)))
    return dict(mode='drums',meter=4,bpm=bpm,offset=0,experimental=True,divisions=beat,
                parts=[dict(name='YourMT3+ review',visible=True,notes=drumtrack.space_hits(notes,beat))])


def run(folder,bpm):
    from revision31.live import load
    from revision3.direct import direct,runtime
    from quality.baseline import sha
    x=load(folder/'input')
    context=runtime()
    direct(context)(x,44100,folder)
    model=decode(json.loads((folder/'tokens.json').read_bytes()),context[2],len(x)/44100)
    stems.separate(folder,lambda *args:None)
    signal=acoustic(folder)
    compare(model,signal)
    info=dict(model=len(model),acoustic=len(signal),matched=sum('acousticStart' in n for n in model),
              rawOnly=sum(n['pitch'] not in KIT for n in model),sha256=sha(folder/'input'),
              engine='YourMT3+ noPS',reference='HDemucs + bands16/native-high',bpm=bpm)
    with (folder/'drumAI.json').open('x') as f:
        json.dump(dict(info=info,model=model,acoustic=signal),f,allow_nan=False)
    return info,project(model,bpm)
