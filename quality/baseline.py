"""Read-only v4 replay. All generated material stays in ignored per-run folders."""
import argparse, hashlib, importlib.metadata, json, platform, shutil, subprocess, sys, time
from pathlib import Path
import psutil
import numpy as np
from backend import audio,stems,guitar,sheets,tempo,notation

ROOT=Path('data/quality')
def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def write(path,value):
    with path.open('x',encoding='utf8') as f:
        json.dump(value,f,ensure_ascii=False,allow_nan=False,indent=2)

def identity():
    files=[stems.MODEL,guitar.WEIGHTS,guitar.PITCH,*sorted(stems.ASR.glob('*'))]
    versions={p:importlib.metadata.version(p) for p in
              ['torch','torchaudio','demucs','onnxruntime','numpy','faster-whisper','verovio']}
    return dict(weights={p.name:sha(p) for p in files if p.is_file()},versions=versions,
                python=sys.version,os=platform.platform(),device='CPU',vram=None,
                ffmpeg=subprocess.check_output(['ffmpeg','-version']).decode().splitlines()[0],
                code={p.as_posix():sha(p) for folder in ['backend','quality'] for p in sorted(Path(folder).glob('*.py'))})

def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True).encode()).hexdigest()

def peak():
    mem=psutil.Process().memory_info()
    if hasattr(mem,'peak_wset'): return mem.peak_wset
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024

def profile(path):
    return json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','a:0',
        '-show_entries','stream=sample_rate,channels,duration,codec_name','-of','json',str(path)]))['streams'][0]

def new_run(tag,config):
    folder=ROOT/(tag+'-'+fingerprint(config)[:12]+'-'+str(time.time_ns()))
    folder.mkdir(parents=True)
    write(folder/'config.json',config)
    print(folder,flush=True)
    return folder

def clock(times,stage,fn,*args):
    t=time.perf_counter()
    try: return fn(*args)
    finally:
        times[stage]=round(time.perf_counter()-t,4)
        print(stage,times[stage],flush=True)

def core(parts):
    return [[(n['t'],n['d'],n['p'],n.get('extra',[]),n.get('lyric')) for n in p['notes']] for p in parts]

def run(project,cold):
    state=json.loads((project/'state.json').read_text())
    stored=state['variants']
    lead=stored['lead']
    settings={k:lead.get(k) for k in ['bpm','meter','offset','keyId','extended']}
    config=dict(identity(),source=sha(project/'input'),input=profile(project/'input'),
                revision=state['revision'],settings=settings,cache='none' if cold else 'v4 project replay',
                pipeline='E0-v4',preprocess='44.1k stereo separator -> 16k mono PCM16 -> Basic Pitch 22050',
                thresholds=dict(midi=[40,88],onset=.53,frame=.35,peak=.48,relative=.63))
    out=new_run('E0',config)
    times={}
    quiet=lambda *args:None
    if cold:
        folder=out/'work'
        folder.mkdir()
        shutil.copyfile(project/'input',folder/'input')
        x=clock(times,'decode',audio.decode,folder/'input')
        audio.save(folder/'mix.wav',x)
        clock(times,'hdemucs',stems.separate,folder,quiet)
        words=clock(times,'whisper',stems.recognize,folder,quiet)
        clock(times,'htdemucs',guitar.isolate,folder,quiet)
        output=clock(times,'basic_pitch',guitar.prepare,folder,quiet)
    else:
        folder=project
        x=stems.read_wave(folder/'mix.wav')
        words=clock(times,'words_cache',lambda:json.loads((folder/'words-v5.json').read_text()))
        output=clock(times,'pitch_cache',np.load,folder/'basic-pitch-v1.npy')
    detected=clock(times,'tempo',tempo.estimate,x)
    result=clock(times,'score',sheets.build,folder/'mix.wav',settings['bpm'],settings['meter'],
                 settings['offset'],words,settings['keyId'],output,settings['extended'])
    write(out/'arrangement.json',result.pop('piano'))
    write(out/'score.json',result)
    for name,s in result.items():
        (out/(name+'.musicxml')).write_text(clock(times,'xml_'+name,notation.musicxml,s),encoding='utf8')
    summary=dict(status='BLOCKED',reason='no verified reference',seconds=times,detectedBpm=detected,
                 peakProcessBytes=peak(),vram=None,keyboard='NOT RUN: arrangement excluded',
                 sameEvents={k:core(s['parts'])==core(stored[k]['parts']) for k,s in result.items()},
                 sameChordLabels=[c['label'] for c in result['lead']['chords']]==[c['label'] for c in lead['chords']])
    write(out/'result.json',summary)
    print(summary)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('project',type=Path)
    parser.add_argument('--cold',action='store_true')
    args=parser.parse_args()
    run(args.project,args.cold)

