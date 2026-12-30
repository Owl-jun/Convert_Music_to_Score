"""Read-only audit of the live export and aligned 30-second controls."""
import sys
import wave
from pathlib import Path
import numpy as np
from quality.baseline import sha, write
from quality.fixtures import RATE, save


def load(path):
    with wave.open(str(path)) as f:
        if (f.getframerate(), f.getnchannels(), f.getsampwidth()) != (RATE, 2, 2):
            raise ValueError(path)
        return np.frombuffer(f.readframes(f.getnframes()), '<i2').reshape(-1, 2).astype('f') / 32767


def correlation(a, b, radius=882):
    a, b = a.astype(float), b.astype(float)
    a -= a.mean()
    b -= b.mean()
    norm = np.sqrt(np.sum(a*a)*np.sum(b*b))
    if not norm:
        return None
    n = 1 << (len(a)+radius).bit_length()
    c = np.fft.irfft(np.fft.rfft(a,n)*np.fft.rfft(b,n).conj(),n)
    lags = np.arange(-radius, radius+1)
    lag = int(lags[np.argmax(abs(c[lags]))])
    return [lag, float(c[lag]/norm)]


def prepare(src, dest):
    paths = sorted(src.glob('*.wav'))
    audio = {p:load(p) for p in paths}
    n = 30*RATE
    if len({len(x) for x in audio.values()}) != 1 or len(audio[paths[0]]) < n:
        raise ValueError('unaligned lengths')
    def track(name):
        x, = [v for p,v in audio.items() if p.stem.endswith(' - '+name)]
        return x[:n]
    band = track('Stereo Out')
    keys = track('YC88')
    guitar = track('마샬 L') + track('마샬 R')
    stems = [v[:n] for p,v in audio.items() if not p.stem.endswith('Stereo Out')]
    residual = float(np.std(band-sum(stems))/np.std(band))
    mono = {p.name:x[:n].mean(1) for p,x in audio.items()}
    report = {}
    for p,x in audio.items():
        y = mono[p.name]
        report[p.name] = dict(sha256=sha(p),frames=len(x),rms=float(np.sqrt(np.mean(y*y))),
                              mix=correlation(y,band.mean(1)),guitar=correlation(y,guitar.mean(1)),
                              piano=correlation(y,keys.mean(1)))
        print(p.stem[-9:],report[p.name]['mix'],report[p.name]['guitar'],report[p.name]['piano'])
    print('relative residual',residual)
    dest.mkdir(parents=True,exist_ok=False)
    write(dest/'audit.json',dict(rate=RATE,tracks=report,residual=residual))
    cases = []
    for stage,x in zip(('guitar','piano','duo','band'),(guitar,keys,guitar+keys,band)):
        if abs(x).max()>1 or not x.any():
            raise ValueError(stage)
        save(dest/(stage+'.wav'),x)
        cases.append(dict(id=stage,stage=stage,audio=stage+'.wav'))
    write(dest/'manifest.json',dict(kind='user-stem',cases=cases))


if __name__=='__main__':
    prepare(*map(Path,sys.argv[1:]))
