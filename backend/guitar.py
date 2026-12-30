"""Separate stereo guitar, then run Basic Pitch on the isolated signal."""
from functools import lru_cache
from fractions import Fraction
import hashlib
import subprocess
import numpy as np
from .stems import MODELS,read_wave
from .audio import RATE,save

WEIGHTS=MODELS/'5c90dfd2-34c22ccb.th'
PITCH=MODELS/'guitar.onnx'
CHECKSUM='34c22ccb381c6f9fdbf324f04e1e2fe21aaaf293f5ded163a162697ff9a02ddd'

@lru_cache(maxsize=1)
def model():
    import torch
    from demucs.htdemucs import HTDemucs
    from demucs.states import load_model
    torch.set_num_threads(4)
    if hashlib.sha256(WEIGHTS.read_bytes()).hexdigest()!=CHECKSUM:
        raise ValueError('HTDemucs 모델 해시를 확인하세요')
    with torch.serialization.safe_globals([HTDemucs,Fraction]):
        package=torch.load(WEIGHTS,map_location='cpu',weights_only=True)
    return load_model(package).eval()

def isolate(folder,progress):
    import torch,torchaudio
    net=model()
    rate=net.samplerate
    data=subprocess.run(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe',
        '-format_whitelist','wav,mp3,flac,mov','-i',str(folder/'input'),'-map','0:a:0',
        '-t','300','-ar',str(rate),'-ac','2','-f','f32le','pipe:1'],
        capture_output=True,check=True,timeout=120).stdout
    x=torch.from_numpy(np.frombuffer(data,'<f4').copy().reshape(-1,2).T)
    center=x.mean(0)
    scale=center.std().clamp(min=1e-5)
    x=(x-center.mean())/scale
    size=int(rate*net.segment)
    overlap=rate
    total=x.shape[-1]
    idx=net.sources.index('guitar')
    out=torch.zeros(total)
    with torch.inference_mode():
        for start in range(0,total,size-overlap):
            progress('기타 분리',int(100*start/total))
            end=min(total,start+size)
            piece=torch.nn.functional.pad(x[:,start:end],(0,size-(end-start)))
            stem=net(piece[None])[0,idx].mean(0)[:end-start]*scale
            if start:
                ramp=torch.linspace(0,1,overlap)
                out[start:start+overlap]*=1-ramp
                stem[:overlap]*=ramp
            out[start:end]+=stem
            if end==total: break
        save(folder/'guitar.tmp',torchaudio.functional.resample(out,rate,RATE).numpy())
        (folder/'guitar.tmp').replace(folder/'guitar.wav')

@lru_cache(maxsize=1)
def session():
    import onnxruntime as ort
    opts=ort.SessionOptions()
    opts.intra_op_num_threads=3
    return ort.InferenceSession(str(PITCH),opts,providers=['CPUExecutionProvider'])

def activations(x,progress):
    import torch,torchaudio
    torch.set_num_threads(4)
    signal=torchaudio.functional.resample(torch.from_numpy(x),RATE,22050).numpy()
    # Keep only central frames. Position each window by its original sample
    # index to avoid cumulative timing drift across a whole song.
    stride=128*256
    signal=np.pad(signal,(22*256,43844))
    runs=[]
    engine=session()
    for start in range(0,len(signal)-43844-22*256,stride):
        progress('기타 음정 분석',int(start*100/len(signal)))
        y=signal[start:start+43844]
        note,onset=engine.run(['StatefulPartitionedCall:1','StatefulPartitionedCall:2'],
                              {engine.get_inputs()[0].name:y[None,:,None]})
        runs.append(np.stack([note[0,22:150],onset[0,22:150]]))
    return np.concatenate(runs,axis=1)[:,:int(np.ceil(len(x)*22050/RATE/256))]

def prepare(folder,progress):
    path=folder/'guitar.wav'
    cache=folder/'basic-pitch-v1.npy'
    if not path.exists(): isolate(folder,progress)
    if not cache.exists():
        output=activations(read_wave(path),progress)
        with (folder/'pitch.tmp').open('wb') as f: np.save(f,output)
        (folder/'pitch.tmp').replace(cache)
    return np.load(cache,allow_pickle=False)


def transcribe(output,x,bpm,offset):
    return score_events(raw_notes(output,x),bpm,offset)

def raw_notes(output,x):
    """Absolute seconds, independent of the display tempo and crop."""
    notes,onsets=output
    seconds=256/22050
    gate=max(.0015,.055*float(np.std(x)))
    candidates=[]
    for midi in range(40,89):
        col=midi-21
        energy,attack=notes[:,col],onsets[:,col]
        peaks=np.flatnonzero((attack>=.53)&(attack>=np.r_[0,attack[:-1]])&
                             (attack>np.r_[attack[1:],0]))
        for i in peaks:
            t=i*seconds
            if t>=len(x)/RATE: continue
            a=int(i*seconds*RATE)
            if np.mean(x[a:a+1600]**2)<gate**2: continue
            local=energy[i:i+9]
            if len(local)<5 or np.count_nonzero(local>.35)<5 or local.max()<.48: continue
            end=i+5
            while end+2<len(energy) and max(energy[end:end+3])>.29:
                if attack[end]>.53 and attack[end]>attack[end-1]: break
                end+=1
            strength=float(attack[i]+local.mean())
            candidates.append(dict(instrument='guitar',start=t,end=end*seconds,pitch=midi,strength=strength))
    return candidates

def score_events(raw,bpm,offset):
    """Legacy score projection. Never edit the underlying performance."""
    candidates=[((n['start']-offset)*bpm/15,(n['end']-offset)*bpm/15,n['pitch'],n['strength'])
                for n in raw if n['start']-offset>=-.04]
    if not candidates: return []
    # Estimate a common fractional tick delay before grouping strummed notes.
    phase=np.mean([np.exp(2j*np.pi*t) for t,_,_,_ in candidates])
    shift=np.angle(phase)/(2*np.pi) if len(candidates)>=16 and abs(phase)>.18 else 0
    attacks={}
    for start,end,midi,strength in candidates:
        tick=max(0,round(start-shift))
        finish=max(tick+1,round(end-shift))
        group=attacks.setdefault(tick,{})
        group[midi]=max(group.get(midi,(0,0)),(strength,finish))
    events=[]
    ticks=sorted(attacks)
    for j,t in enumerate(ticks):
        group=attacks[t]
        ranked=sorted(group,key=lambda p:-group[p][0])
        pitches=sorted(p for p in ranked[:6] if group[p][0]>=.63*group[ranked[0]][0])
        end=round(float(np.median([group[p][1] for p in pitches])))
        if j+1<len(ticks): end=min(end,ticks[j+1])
        events.append(dict(t=t,d=end-t,p=pitches[0],extra=pitches[1:],source='guitar'))
    return events
