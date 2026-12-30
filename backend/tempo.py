"""Estimate one global pulse from the positive spectral flux of the mix."""
import numpy as np
from .audio import RATE

def estimate(x):
    hop=RATE//200
    if len(x)<RATE*5: return None
    frames=np.lib.stride_tricks.sliding_window_view(x,512)[::hop]
    window=np.hanning(512)
    previous=np.zeros(257)
    chunks=[]
    for i in range(0,len(frames),512):
        logmag=np.log1p(np.abs(np.fft.rfft(frames[i:i+512]*window))*4)
        chunks.append(np.maximum(np.diff(logmag,axis=0,prepend=previous[None,:]),0).sum(axis=1))
        previous=logmag[-1]
    flux=np.concatenate(chunks)
    # Avoid treating the abrupt end of a sustained tone as a new attack.
    level=np.mean(frames[:,::8]**2,axis=1)
    flux[8:][level[8:]<.65*level[:-8]]=0
    flux=np.maximum(flux-np.median(flux),0)
    if flux.max()<1 or np.count_nonzero(flux>.15*flux.max())<8: return None
    flux=np.convolve(flux,[1,2,3,2,1],mode='same')
    flux-=flux.mean()
    size=1<<(2*len(flux)-1).bit_length()
    ac=np.fft.irfft(abs(np.fft.rfft(flux,size))**2,size)[:len(flux)]
    if ac[0]<=0: return None
    ac/=ac[0]
    bpms=np.arange(55,206,.1)
    period=12000/bpms
    idx=np.arange(len(ac))
    # Use several cycles for sub-frame precision and penalize missing beats.
    scores=sum(w*np.interp(period*n,idx,ac,right=0)
               for n,w in enumerate([0,1,.75,.55,.4,.3,.2]) if n)
    scores*=1-.035*np.abs(np.log2(bpms/115))
    scores*=np.where(np.interp(period/2,idx,ac)>.75*ac[0],.9,1.)
    best=scores.argmax()
    if scores[best]<.38 or np.interp(period[best],idx,ac)<.09: return None
    return round(float(bpms[best]))

