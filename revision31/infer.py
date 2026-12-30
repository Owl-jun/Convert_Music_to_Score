"""Two preprocessing paths, shared pinned ORT module. Input is local WAV only."""
from pathlib import Path
import json
import subprocess
import sys
import wave
import time
from quality.baseline import peak
import numpy as np
import torch
from quality.baseline import sha, write
from revision3.direct import runtime, direct
from revision3.run import resample
from .practice import STAGES


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def ordered(manifest):
    if manifest['kind'] not in ('sampled-midi','user-stem'):
        raise ValueError('unsupported source')
    cases = manifest['cases']
    if any(not c['id'] or Path(c['id']).name!=c['id'] or c['id']=='..' for c in cases):
        raise ValueError('invalid case id')
    if len(set(c['id'] for c in cases))!=len(cases):
        raise ValueError('duplicate id')
    return sorted(cases,key=lambda c:STAGES.index(c['stage']))


def vendor_audio(path):
    raw = subprocess.check_output(['ffmpeg','-v','error','-nostdin','-i',str(path),
                                   '-ac','1','-ar','16000','-f','f32le','-'])
    return np.frombuffer(raw,dtype='<f4')


def infer(manifest, dest):
    cases = ordered(read(manifest))
    dest.mkdir(parents=True,exist_ok=False)
    torch.set_num_threads(4)
    context = runtime()
    adapter,sessions,vocab = context
    predict = direct(context)
    for case in cases:
        path = manifest.parent/case['audio']
        if not path.is_file():
            print('BLOCKED',case['id'])
            continue
        folder = dest/case['id']
        folder.mkdir()
        digest = sha(path)
        with wave.open(str(path),'rb') as f:
            sr,channels = f.getframerate(),f.getnchannels()
            if channels not in (1,2) or f.getsampwidth()!=2 or not f.getnframes():
                raise ValueError('expected nonempty mono or stereo PCM16 WAV')
            x = np.frombuffer(f.readframes(f.getnframes()),'<i2').reshape(-1,channels).astype('float32')/32767
        # Exact ffmpeg flags and non-overlapping padding from ymt3_common.py.
        start = time.perf_counter(), time.process_time()
        ref = vendor_audio(path)
        n = vocab['segment']
        blocks = np.zeros(((len(ref)+n-1)//n,n),np.float32)
        blocks.ravel()[:len(ref)] = ref
        rows,_ = adapter.transcribe_segments(*sessions,blocks)
        middle = time.perf_counter(), time.process_time()
        write(folder/'vendor.json',rows)
        notes = predict(x,sr,folder)
        end = time.perf_counter(), time.process_time()
        write(folder/'current.json',notes)
        write(folder/'cost.json',dict(vendorSeconds=middle[0]-start[0],currentSeconds=end[0]-middle[0],
              cpuSeconds=end[1]-start[1],peakMiB=peak()/2**20))
        actual = resample(x.mean(axis=1),sr,16000)
        length = min(len(actual),len(ref))
        if sha(path)!=digest:
            raise ValueError('audio changed')
        write(folder/'input.json',dict(sha256=digest,duration=len(x)/sr,rate=sr,
              vendorSamples=len(ref),currentSamples=len(actual),
              maxAbs=float(np.max(np.abs(actual[:length]-ref[:length])))))
        print(case['id'],rows==read(folder/'tokens.json'),len(notes),flush=True)


if __name__=='__main__':
    infer(*map(Path,sys.argv[1:]))
