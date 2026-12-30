"""Unlabelled full mix diagnostic. No quality metrics or state updates."""
from pathlib import Path
import argparse,subprocess,time
import numpy as np
from backend import notation
from .analysis import separate,extract,quantize
from .baseline import profile,new_run,identity,peak,clock,sha,write
from .bench import read
from .fixtures import PARTS,save

def run(project):
    info=profile(project/'input')
    if int(info['channels'])!=2: raise ValueError('stereo input required')
    rate=int(info['sample_rate'])
    base=read(project/'state.json')['variants']['lead']
    bpm,offset,meter=base['bpm'],base['offset'],base['meter']
    config=dict(identity(),source=sha(project/'input'),input=info,experiment='E2-unlabelled',
                cache='none',bpm=bpm,offset=offset,meter=meter,preprocess='native stereo -> 44100 stereo -> native stereo -> 22050 mono AMT',
                separator='htdemucs_6s',amt='Basic Pitch 0.4.0',thresholds=dict(onset=.53,frame=.35,peak=.48,min_frames=5))
    out=new_run('real',config)
    times={}
    data=clock(times,'decode',subprocess.check_output,['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe',
        '-format_whitelist','wav,mp3,flac,mov','-i',str(project/'input'),'-map','0:a:0','-t','300','-f','f32le','pipe:1'])
    mix=np.frombuffer(data,'<f4').reshape(-1,2).copy()
    tracks=clock(times,'htdemucs_6s',separate,mix,rate)
    beats=np.arange(offset,len(mix)/rate,60/bpm).tolist()
    write(out/'time.json',dict(bpm=bpm,meter=meter,offset=offset,beats=beats,downbeats=beats[::meter],
                                 source='v4 project settings; beat and downbeat NOT verified'))
    events=[]
    scores={}
    for k in PARTS:
        np.save(out/(k+'.npy'),tracks[k],allow_pickle=False)
        save(out/(k+'.wav'),tracks[k],rate)
        raw,_,_=clock(times,'amt_'+k,extract,tracks[k],rate,k)
        notes,_=clock(times,'grid_'+k,quantize,raw,bpm,offset)
        events.extend(raw)
        score=dict(mode=k,bpm=bpm,meter=meter,length=round((len(mix)/rate-offset)*bpm/15),offset=offset,
                   parts=[dict(name=k,visible=True,notes=notes)],provenance='experiment',review_required=True)
        scores[k]=score
        (out/(k+'.musicxml')).write_text(clock(times,'xml_'+k,notation.musicxml,score),encoding='utf8')
    write(out/'raw.json',events)
    write(out/'score.json',scores)
    write(out/'review.json',[dict(start=n['start'],pitch=n['pitch'],candidates=list(PARTS),reason='unison or bleed')
        for n in events if n['instrument']=='guitar' and any(p['instrument']=='piano' and p['pitch']==n['pitch']
        and abs(p['start']-n['start'])<=.05 for p in events)])
    write(out/'result.json',dict(status='BLOCKED',reason='no verified stems or labels',times=times,
                                 peakProcessBytes=peak(),vram=None))
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('project',type=Path)
    run(parser.parse_args().project)

