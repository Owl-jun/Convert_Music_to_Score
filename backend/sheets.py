"""Local rehearsal reductions. No isolated instruments are assumed."""
import wave
import numpy as np
from .audio import RATE

from .tonality import ROOTS,histogram,key_for,triad,make_key,diatonic
from . import bass as bass_model, drum_review
from . import stems,vocal,harmony as chord_analysis,drumtrack,guitar as guitar_model
DRUMS={36:('F',4),38:('C',5),42:('G',5),41:('G',4),45:('A',4),47:('D',5),50:('E',5),49:('A',5),51:('F',5)}
KIT={**DRUMS,35:('F',4),40:('C',5),43:('B',4),48:('D',5),44:('D',4),
     46:('G',5),52:('B',5),53:('F',5),55:('B',5),57:('A',5),59:('F',5)}
MODES={'lead':1,'piano':2,'drums':1,'bass':1,'guitar':1}
EXPERIMENTS={'keysBP':1,'keysMT':1}

def harmony(frame):
    return triad(chroma(frame))

def chroma(frame):
    if len(frame)<1024 or np.mean(frame**2)<1e-5: return np.zeros(12)
    # Bin local spectral peaks, avoiding multiple votes from adjacent FFT bins.
    size=min(4096,len(frame))
    windows=np.lib.stride_tricks.sliding_window_view(frame,size)[::size//2]
    spectra=np.abs(np.fft.rfft(windows*np.hanning(size),8192))
    # Reduce the influence of loud bass peaks without losing quiet upper notes.
    mag=np.mean(np.sqrt(spectra),axis=0)
    k=np.flatnonzero((mag[1:-1]>mag[:-2]) & (mag[1:-1]>=mag[2:]))+1
    hz=k*RATE/8192
    k=k[(hz>60)&(hz<1050)&(mag[k]>.26*mag.max())]
    if not len(k): return np.zeros(12)
    pc=np.rint(69+12*np.log2(k*RATE/8192/440)).astype(int)%12
    weights=np.bincount(pc,weights=mag[k]**2,minlength=12)
    return weights/weights.sum()

def melody_line(x,step):
    """Choose salient upper-register peaks at eighth-note positions."""
    notes=[]
    pitches=np.arange(48,85)
    bins=np.rint(440*2**((pitches-69)/12)*8192/RATE).astype(int)
    for i in range(round(len(x)/step)):
        frame=x[round(i*step):round((i+1)*step)]
        if np.mean(frame**2)<1e-5: continue
        size=min(2048,len(frame))
        windows=np.lib.stride_tricks.sliding_window_view(frame,size)[::size//2]
        mag=np.abs(np.fft.rfft(windows*np.hanning(size),8192)).mean(axis=0)
        peaks=np.maximum.reduce([mag[bins+j] for j in range(-2,3)])
        local=peaks/(mag[bins-7]+mag[bins+7]+1e-6)
        # Favor supported harmonic series over isolated loud overtones.
        support=sum(np.minimum(peaks,mag[h*bins])/h for h in range(2,6))
        energy=(peaks+support)*np.where(pitches<55,.7,1.)
        energy[(local<.85)|(peaks<.13*mag.max())]=0
        if not energy.any(): continue
        adjacent=notes and notes[-1]['t']+notes[-1]['d']==2*i
        if adjacent:
            energy*=1+.5*np.exp(-abs(pitches-notes[-1]['p'])/3)
        pitch=int(pitches[energy.argmax()])
        if adjacent and pitch==notes[-1]['p']:
            notes[-1]['d']+=2
        else:
            notes.append(dict(t=2*i,d=2,p=pitch))
    return notes

def percussion(x,step):
    # Transient energy relative to recent background in three frequency bands.
    hits={}
    prev=np.zeros(3)
    last=np.full(3,-100)
    for i in range(0,len(x)-512,160):
        a=np.abs(np.fft.rfft(x[i:i+512]*np.hanning(512)))
        powers=np.array([np.linalg.norm(a[l:h]) for l,h in [(1,5),(5,70),(160,250)]])
        ratios=powers/(prev+.12)
        if powers.max()>.45:
            for j,pitch in enumerate([36,38,42]):
                if ratios[j]<3 or powers[j]<.18*powers.max() or i-last[j]<1280: continue
                if j==1 and np.count_nonzero(a[5:70]>.1*powers[j])<6: continue
                if j==0 and powers[0]<powers[1]: continue
                hits.setdefault(round(i/step),set()).add(pitch)
                last[j]=i
        prev=.72*prev+.28*powers
    return [dict(t=t,d=2,p=min(ps),extra=sorted(ps)[1:]) for t,ps in sorted(hits.items())]

def bass_line(x,step):
    notes=[]
    for i in range(round(len(x)/step)):
        frame=x[round(i*step):round((i+1)*step)]
        size=min(len(frame),8192)
        if np.mean(frame**2)<1e-5: continue
        mag=np.abs(np.fft.rfft(frame[:size]*np.hanning(size),16384))
        k=np.flatnonzero((mag[1:-1]>mag[:-2])&(mag[1:-1]>=mag[2:]))+1
        k=k[(k>=41)&(k<=202)]
        if not len(k): continue
        peaks=k[mag[k]>=max(.16*mag.max(),.48*mag[k].max())]
        if not len(peaks): continue
        freq=peaks[0]*RATE/16384
        pitch=round(69+12*np.log2(freq/440))
        if notes and notes[-1]['p']==pitch and notes[-1]['t']+notes[-1]['d']==2*i:
            notes[-1]['d']+=2
        else:
            notes.append(dict(t=2*i,d=2,p=pitch))
    return notes

def piano_arrangement(melody,bass):
    """Legacy two-hand reduction, never a detected keyboard performance."""
    def hand(name,origin,events):
        return dict(name=name,visible=True,provenance='arrangement',derivedFrom=origin,
                    notes=[dict(t=n['t'],d=n['d'],p=n['p'],provenance='arrangement',
                                derivedFrom=origin,review_required=True) for n in events])
    return [hand('RH','melody',melody),hand('LH','bass',bass)]

def build(path,bpm,meter,offset=0,words=None,key_id=None,guitar_output=None,extended=True,performance=None,bass_engine="legacy"):
    with wave.open(str(path),'rb') as f:
        x=np.frombuffer(f.readframes(f.getnframes()),'<i2').astype(float)/32768
    x=x[round(offset*RATE):]
    if not len(x): raise ValueError('시작 위치가 음원 길이를 초과합니다')
    step=RATE*30/bpm
    separated=words is not None
    if separated:
        def track(name):
            return stems.read_wave(path.parent/(name+'.wav'))[round(offset*RATE):][:len(x)]
        backing=track('other')
        bass_audio=track('bass')
        melody=vocal.lead_line(track('vocals'),melody_line(backing,step),step)
        bass=bass_line(bass_audio,step)
        full_drums=stems.read_wave(path.parent/'drums.wav')
        percussion=full_drums[round(offset*RATE):][:len(x)]
        x=backing+.4*bass_audio
    else:
        melody=melody_line(x,step)
        bass=bass_line(x,step)
        percussion=x
    # Keep the accompaniment reduction and chord input stable. A performance
    # is a separate part and uses absolute time from the full separated stem.
    bass_part=bass
    if bass_engine=='performance':
        if not separated: raise ValueError('연주 검출에는 악기 분리가 필요합니다.')
        raw_bass=bass_model.detect(stems.read_wave(path.parent/'bass.wav'))
        if performance is not None:
            performance.update(bass=raw_bass,bassSource='HDemucs bass.wav',
                               bassEngine=bass_model.ENGINE)
    elif performance is not None:
        performance.update(bassEngine='legacy-fft-grid',bassSource='bass.wav' if separated else 'mix.wav')
    attacks=drumtrack.raw_hits(percussion)
    legacy_count=len(attacks)
    native=path.parent/'drums44.wav'
    if separated and native.exists():
        samples=stems.read_wave(native)[round(offset*44100):]
        evidence=drumtrack.high_attacks(samples,44100)
        attacks=drumtrack.supplement(attacks,evidence,44100)
    drum_beat,hits=drumtrack.project(attacks,step)
    if bass_engine=='performance':
        bass_part,alignment=bass_model.aligned_project(raw_bass,bpm,offset,attacks)
        if performance is not None: performance['bassAlignment']=alignment
    if performance is not None:
        origin=round(offset*RATE)
        performance.update(sampleRate=RATE,drumStartSample=origin,separated=separated,
                           drums=[dict(sample=int(t)+origin,pitch=p,strength=w,
                                       detector='native-high' if i>=legacy_count else
                                                'resonance' if p in (41,45,47,50) else
                                                'metal-tail' if p in (49,51) else 'bands16',
                                       review_required=True)
                                  for i,(t,p,w) in enumerate(attacks)])
    chords=[]
    guitar=[]
    bar=meter*4
    length=max(1,round(len(x)/step)*2)
    regions=[]
    for t in range(0,length,bar):
        span=bar//2 if meter in (4,6) else bar
        for start in range(t,min(t+bar,length),span):
            frame=x[round(start*step/2):round((start+span)*step/2)]
            regions.append((start,span,chroma(frame)))
    key=make_key(key_id%12,key_id//12) if key_id is not None else key_for(melody,bass,[w for _,_,w in regions])
    degrees={label:pcs for pcs,label in diatonic(key)} if key else {}
    if extended:
        # Preserve the long window unless adjacent beats show a clear change.
        refined=[]
        for start,span,w in regions:
            beats=[(j,chroma(x[round(j*step/2):round((j+4)*step/2)]))
                   for j in range(start,min(start+span,length),4)]
            cuts=[start]
            for (_,a),(j,b) in zip(beats,beats[1:]):
                norm=np.linalg.norm(a)*np.linalg.norm(b)
                if norm and np.dot(a,b)<.68*norm:
                    cuts.append(j)
            if len(cuts)==1:
                refined.append((start,span,w))
            else:
                for a,b in zip(cuts,cuts[1:]+[start+span]):
                    refined.append((a,b-a,chroma(x[round(a*step/2):round(b*step/2)])))
        regions=refined
        chords=chord_analysis.progression(regions,key,melody,bass)
    else:
        for start,span,weights in regions:
            symbol=triad(weights,key,histogram(melody,start,start+span),histogram(bass,start,start+span))
            chords.append(dict(t=start,label=symbol))
    if guitar_output is not None:
        raw=guitar_model.raw_notes(guitar_output,stems.read_wave(path.parent/'guitar.wav'))
        guitar=guitar_model.score_events(raw,bpm,offset)
        if performance is not None:
            performance['guitar']=raw
    def part(name,notes): return dict(name=name,visible=True,notes=notes)
    def sheet(mode,parts):
        metadata={}
        if mode=='bass':
            metadata.update(bassEngine=bass_engine,review_required=True)
            if bass_engine=='performance': metadata['bassAlignment']=alignment
        if mode=='piano':
            metadata.update(provenance='arrangement',transcriptionStatus='not_run',review_required=True)
        if mode=='guitar':
            metadata.update(instrumentScope='combined',review_required=True)
        return dict(**metadata,mode=mode,keyEstimate=key,keyId=key_id,diatonic=list(degrees),separated=separated,
                    guitarDetected=guitar_output is not None,extended=extended,bpm=bpm,meter=meter,offset=offset,
                    divisions=drum_beat if mode=='drums' else 4,
                    length=length*drum_beat//4 if mode=='drums' else length,parts=parts,
                    chords=chords if mode in ('lead','guitar','piano') else [])
    display=vocal.annotate(melody,words,bpm,offset) if separated else melody
    drums=sheet('drums',[part('Drums',hits)])
    if separated:
        changes=drum_review.apply_to_new_score(full_drums,drums)
        if performance is not None:
            performance.update(drumCorrection=drums['drumCorrection'],drumChanges=changes)
    return dict(lead=sheet('lead',[part('Melody',display)]),
                piano=sheet('piano',piano_arrangement(melody,bass)),
                bass=sheet('bass',[part('Bass',bass_part)]),
                drums=drums,
                guitar=sheet('guitar',[part('Guitar',guitar)]))


