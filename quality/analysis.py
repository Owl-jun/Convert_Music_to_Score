"""Experiment-only adapters; the application continues using its v4 defaults."""
import numpy as np
from backend import guitar
from .fixtures import PARTS

def resample(x,src,dst):
    import torch,torchaudio
    if src==dst: return x
    return torchaudio.functional.resample(torch.from_numpy(x.T.copy()),src,dst).numpy().T

def separate(x,rate):
    """A single HTDemucs pass per window. Preserve both channels of each target."""
    import torch
    net=guitar.model()
    stereo=resample(x,rate,net.samplerate)
    signal=torch.from_numpy(stereo.T.copy())
    avg=signal.mean(0)
    scale=avg.std().clamp(min=1e-5)
    signal=(signal-avg.mean())/scale
    size=int(net.samplerate*net.segment)
    overlap=net.samplerate
    idx=[net.sources.index(k) for k in PARTS]
    out=torch.zeros((len(idx),2,len(stereo)))
    with torch.inference_mode():
        for start in range(0,len(stereo),size-overlap):
            end=min(start+size,len(stereo))
            block=torch.nn.functional.pad(signal[:,start:end],(0,size-end+start))
            targets=net(block[None])[0,idx,:,:end-start]*scale
            if start:
                ramp=torch.linspace(0,1,overlap)
                out[:,:,start:start+overlap]*=1-ramp
                targets[:,:,:overlap]*=ramp
            out[:,:,start:end]+=targets
            if end==len(stereo): break
    return {k:resample(y.numpy().T,net.samplerate,rate)[:len(x)] for k,y in zip(PARTS,out)}

def extract(stereo,rate,part,legacy=False):
    """Use the same AMT and decoder in E1 and E2; only E0 uses v4 PCM16 downmix."""
    import torch
    torch.set_num_threads(4)
    mono=stereo.mean(axis=1)
    if legacy:
        mono=resample(mono,rate,16000)
        mono=(np.clip(mono,-1,1)*32767).astype('<i2').astype('float32')/32768
        a=guitar.activations(mono,lambda *args:None)
        rate=16000
    else:
        mono=resample(mono,rate,22050)
        rate=22050
        engine=guitar.session()
        signal=np.pad(mono,(22*256,43844))
        blocks=[]
        for start in range(0,len(mono),128*256):
            feed={engine.get_inputs()[0].name:signal[start:start+43844][None,:,None]}
            note,onset=engine.run(['StatefulPartitionedCall:1','StatefulPartitionedCall:2'],feed)
            blocks.append(np.stack((note[0,22:150],onset[0,22:150])))
        a=np.concatenate(blocks,axis=1)[:,:int(np.ceil(len(mono)/256))]
    events=[]
    gate=max(.0015,.055*float(np.std(mono)))
    for pitch in (range(40,89) if part=='guitar' else range(21,109)):
        energy,onset=a[:,:,pitch-21]
        for i in np.flatnonzero((onset>=.53)&(onset>=np.r_[0,onset[:-1]])&(onset>np.r_[onset[1:],0])):
            start=i*256/22050
            at=int(start*rate)
            if at>=len(mono) or np.mean(mono[at:at+rate//10]**2)<gate**2: continue
            local=energy[i:i+9]
            if len(local)<5 or (local>.35).sum()<5 or local.max()<.48: continue
            end=i+5
            while end+2<len(energy) and max(energy[end:end+3])>.29:
                if onset[end]>.53 and onset[end]>onset[end-1]: break
                end+=1
            events.append(dict(instrument=part,pitch=pitch,start=float(start),end=min(float(end*256/22050),len(mono)/rate),
                               strength=float(onset[i]+local.mean()),provenance='Basic Pitch 0.4.0',review_required=True))
    return sorted(events,key=lambda n:n['start']),a,mono

def quantize(raw,bpm,offset):
    if not raw: return [],[]
    unit=15/bpm
    phase=np.mean([np.exp(2j*np.pi*(n['start']-offset)/unit) for n in raw])
    shift=np.angle(phase)/(2*np.pi) if len(raw)>=16 and abs(phase)>.18 else 0
    groups={}
    for n in raw:
        if n['start']<offset-.04: continue
        t=max(0,round((n['start']-offset)/unit-shift))
        end=max(t+1,round((n['end']-offset)/unit-shift))
        g=groups.setdefault(t,{})
        g[n['pitch']]=max(g.get(n['pitch'],(0,0)),(n['strength'],end))
    ticks=sorted(groups)
    notes=[]
    flat=[]
    for i,t in enumerate(ticks):
        group=groups[t]
        ranked=sorted(group,key=lambda p:-group[p][0])
        pitches=sorted(p for p in ranked[:6] if group[p][0]>=.63*group[ranked[0]][0])
        end=round(float(np.median([group[p][1] for p in pitches])))
        if i+1<len(ticks): end=min(end,ticks[i+1])
        notes.append(dict(t=t,d=end-t,p=pitches[0],extra=pitches[1:]))
        flat.extend(dict(instrument=raw[0]['instrument'],start=offset+t*unit,end=offset+end*unit,pitch=p) for p in pitches)
    return notes,flat

