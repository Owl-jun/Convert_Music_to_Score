"""Local CPU analysis of the user's original stereo file."""
from pathlib import Path
from functools import lru_cache
import json
import subprocess
import wave
import numpy as np
from .audio import RATE,save

MODELS=Path(__file__).resolve().parents[1]/'models'
NAMES=('vocals','bass','drums','other')
MODEL=MODELS/'hdemucs.pth'
ASR=MODELS/'whisper-small'
VERSION='hdemucs-plus-1'

def read_wave(path):
    with wave.open(str(path),'rb') as f:
        return np.frombuffer(f.readframes(f.getnframes()),'<i2').astype('float32')/32768

@lru_cache(maxsize=1)
def separator():
    import torch
    from torchaudio.pipelines import HDEMUCS_HIGH_MUSDB_PLUS as bundle
    torch.set_num_threads(4)
    model=bundle._model_factory_func()
    model.load_state_dict(torch.load(MODEL,map_location='cpu',weights_only=True))
    return model.eval()

def separate(folder,progress):
    import torch
    import torchaudio
    model=separator()
    rate=44100
    data=subprocess.run(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe',
        '-format_whitelist','wav,mp3,flac,mov','-i',str(folder/'input'),'-map','0:a:0',
        '-t','300','-ar',str(rate),'-ac','2','-f','f32le','pipe:1'],
        capture_output=True,check=True,timeout=120).stdout
    x=torch.from_numpy(np.frombuffer(data,'<f4').copy().reshape(-1,2).T)
    ref=x.mean(0)
    scale=ref.std().clamp(min=1e-5)
    x=(x-ref.mean())/scale
    size=rate*8
    overlap=rate
    total=x.shape[1]
    out=torch.zeros((4,total))
    with torch.inference_mode():
        for start in range(0,total,size-overlap):
            progress('악기 분리',int(100*start/total))
            end=min(total,start+size)
            piece=torch.nn.functional.pad(x[:,start:end],(0,size-(end-start)))
            stem=model(piece[None])[0].mean(1)[:,:end-start]*scale
            if start:
                ramp=torch.linspace(0,1,overlap)
                out[:,start:start+overlap]*=1-ramp
                stem[:,:overlap]*=ramp
            out[:,start:end]+=stem
            if end==total: break
        for name,track in zip(model.sources,out):
            if name=='drums':
                with wave.open(str(folder/'drums44.wav'),'wb') as f:
                    f.setparams((1,2,rate,0,'NONE',''))
                    f.writeframes((np.clip(track.numpy(),-1,1)*32767).astype('<i2').tobytes())
            save(folder/(name+'.wav'),torchaudio.functional.resample(track,rate,RATE).numpy())
    (folder/'separation.txt').write_text(VERSION)

@lru_cache(maxsize=1)
def recognizer():
    from faster_whisper import WhisperModel
    return WhisperModel(str(ASR),device='cpu',compute_type='int8',cpu_threads=4,local_files_only=True)

def recognize(folder,progress):
    vocals=read_wave(folder/'vocals.wav')
    words=[]
    gate=max(1e-5,.005*np.mean(vocals**2))
    def transcribe(start,end,left,right,retry=False,mix=None):
        signal=vocals if mix is None else mix
        segments,_=recognizer().transcribe(signal[start*RATE:end*RATE],word_timestamps=True,
            beam_size=3 if mix is None else 1,condition_on_previous_text=False,temperature=0,language='ko',
            no_repeat_ngram_size=3 if mix is not None else (4 if retry else 0),
            max_new_tokens=130 if mix is not None else (80 if retry else None))
        for seg in segments:
            if seg.avg_logprob< -1 or (mix is None and seg.no_speech_prob>.6 and seg.avg_logprob<-.65) or seg.compression_ratio>2.4: continue
            for w in seg.words or []:
                text=w.word.strip()
                a,b=w.start+start,w.end+start
                if not left<=(a+b)/2<right or not text or w.probability<.5 or not 0<b-a<4: continue
                region=vocals[int(a*RATE):int(b*RATE)]
                if mix is not None and any(wd['start']<b and wd['end']>a for wd in words): continue
                if len(region) and np.mean(region**2)>gate:
                    words.append(dict(start=a,end=b,text=text))
    seconds=(len(vocals)+RATE-1)//RATE
    first=folder/'words-v2.json'
    if first.exists():
        words=json.loads(first.read_text())
    else:
        transcribe(0,seconds,0,seconds)
        first.write_text(json.dumps(words))
    gaps=zip([0]+[w['end'] for w in words],[w['start'] for w in words]+[seconds])
    for a,b in gaps:
        if b-a<4: continue
        left=a
        while left<b:
            right=min(left+8,b)
            progress('가사 구간 재검토',int(left*100/seconds))
            if np.mean(vocals[int(left*RATE):int(right*RATE)]**2)>gate:
                transcribe(max(0,int(left)-1),int(right)+2,left,right,True)
            left=right
    words.sort(key=lambda w:w['start'])
    # Retry sparse voiced passages against the original mix. Keep only words
    # supported by the vocal track and not covered by the first pass.
    mix=read_wave(folder/'mix.wav')
    for start in range(0,seconds,16):
        voiced=np.mean(vocals[start*RATE:(start+16)*RATE]**2)>gate*4
        if voiced and sum(start<=w['start']<start+16 for w in words)<6:
            transcribe(max(0,start-4),start+16,start,start+16,mix=mix)
    words.sort(key=lambda w:w['start'])
    (folder/'words-v5.json').write_text(json.dumps(words))
    return words

def prepare(folder,progress):
    marker=folder/'separation.txt'
    if not (marker.exists() and marker.read_text()==VERSION and all((folder/(n+'.wav')).exists() for n in NAMES)):
        separate(folder,progress)
    progress('가사 인식',0)
    cache=folder/'words-v5.json'
    return json.loads(cache.read_text()) if cache.exists() else recognize(folder,progress)

