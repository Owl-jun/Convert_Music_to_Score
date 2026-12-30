import subprocess
import wave
import numpy as np

RATE = 16000
VERSION = 'fft-200-v1'

def decode(path):
    p = subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-protocol_whitelist','file,pipe',
        '-format_whitelist','wav,mp3,flac,mov','-i',str(path),'-map','0:a:0','-t','301',
        '-ar',str(RATE),'-ac','1','-f','s16le','pipe:1'],capture_output=True,timeout=120)
    if p.returncode or not p.stdout:
        raise ValueError('오디오 디코딩 실패 • WAV, MP3, FLAC, MP4 오디오 트랙 확인')
    if len(p.stdout)>600*RATE:
        raise ValueError('5분 이하 파일을 선택하세요')
    return np.frombuffer(p.stdout,'<i2').astype(float)/32768

def save(path,x):
    with wave.open(str(path),'wb') as f:
        f.setparams((1,2,RATE,0,'NONE',''))
        f.writeframes((np.clip(x,-1,1)*32767).astype('<i2').tobytes())

def separate(x):
    # Overlap-add with a cosine transition across the crossover.
    low = np.zeros_like(x)
    window = np.hanning(4097)[:-1]
    mask = np.clip((230-np.fft.rfftfreq(4096,1/RATE))/60,0,1)
    for i in range(-2048,len(x),2048):
        a,b=max(i,0),min(i+4096,len(x))
        section=slice(a-i,b-i)
        frame=np.zeros(4096)
        frame[section]=x[a:b]
        low[a:b]+=(window*np.fft.irfft(np.fft.rfft(frame)*mask))[section]
    return low,x-low

def detect(x):
    events=[]
    previous=None
    for i in range(0,len(x),800):
        frame=x[max(0,i-400):i+1200]
        pitch=None
        if np.mean(frame**2)>1e-5:
            mag=np.abs(np.fft.rfft(frame*np.hanning(len(frame)),8192))
            k=int(mag.argmax())
            if 40<k*RATE/8192<1600 and mag[k]**2>.055*np.sum(mag**2):
                pitch=round(69+12*np.log2(k*RATE/8192/440))
        if pitch is not None:
            if previous!=pitch:
                events.append(dict(start=i/RATE,pitch=pitch,review=True))
            events[-1]['end']=min(i+800,len(x))/RATE
        previous=pitch
    return [e for e in events if e['end']-e['start']>=.09]

def score(raw,bpm=120,meter=4,offset=0):
    parts=[]
    for name,events in zip(['Low','High'],raw):
        notes=[]
        for e in events:
            start=max(0,round((e['start']-offset)*bpm/15))
            end=round((e['end']-offset)*bpm/15)
            if end>start:
                notes.append(dict(t=start,d=end-start,p=e['pitch']))
        parts.append(dict(name=name,notes=notes,visible=True))
    return dict(bpm=bpm,meter=meter,parts=parts)

