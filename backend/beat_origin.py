"""Estimate audible entry, without pretending the first sound is a verified downbeat."""
import numpy as np
from .audio import RATE


def audible_entry(x,rate=RATE):
    """First meaningful signal frame; no cutting/normalizing of the input."""
    x=np.asarray(x,dtype=float)
    if x.ndim==2:
        x=np.sqrt(np.mean(x*x,axis=1))
    hop=max(1,round(rate*.02))
    n=len(x)//hop
    if n<4: return None
    rms=np.sqrt(np.mean(x[:n*hop].reshape(n,hop)**2,axis=1))
    typical=float(np.percentile(rms,90))
    if typical<.0005 and float(rms.max())<.003: return None
    threshold=max(typical*.08,.0005)
    active=rms>threshold
    regular=np.flatnonzero(np.convolve(active.astype(int),np.ones(4,dtype=int),'valid')>=3)
    # A qualifying window can start with one silent frame. Anchor it to
    # the first active frame before tracing back through a quiet attack.
    regular=regular+(~active[regular])
    # A short count-in click matters too; require a strong rise with a second
    # above-floor frame, so isolated low-level electrical ticks are rejected.
    clicks=np.flatnonzero((rms[:-1]>threshold*2.5)&(rms[1:]>threshold*.8))
    candidates=np.r_[regular,clicks]
    if not len(candidates): return None
    i=int(candidates.min())
    while i and rms[i-1]>threshold*.35: i-=1
    return round(i*hop/rate,3)


def estimate(x,bpm=None,tracks=None,rate=RATE):
    first=audible_entry(x,rate)
    entries={k:audible_entry(y,rate) for k,y in (tracks or {}).items()}
    harmonic=[entries[k] for k in ('bass','other') if entries.get(k) is not None]
    ensemble=max(harmonic) if len(harmonic)==2 else None
    # If leading silence is measurable, suggest the onset-frame boundary with
    # a 10 ms safety margin; this is a crop/grid candidate, not beat-1 proof.
    offset=round(max(0.,first-.01),3) if first is not None and first>=.10 else 0.
    lead=round(ensemble-first,3) if ensemble is not None and first is not None else None
    beats=round(lead*bpm/60,2) if lead is not None and bpm else None
    return dict(offset=offset,firstSignal=first,ensembleEntry=ensemble,entries=entries,
                leadInSeconds=lead,leadInBeats=beats,method='audible-entry',
                reviewRequired=True,downbeatVerified=False,
                autoApply=first is not None and first>=.10)


def phase_origin(phase,bpm,entry):
    """Lift modulo-beat phase to the earliest audible region, not time zero."""
    if phase is None or bpm is None or entry is None: return None
    period=60/bpm
    candidate=phase+round((entry-phase)/period)*period
    return round(max(0.,candidate),3) if abs(candidate-entry)<=min(.12,period*.35) else None
