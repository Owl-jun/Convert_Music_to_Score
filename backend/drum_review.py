"""Song-local kick/tom comparisons. Scores are similarities, not probabilities."""
import numpy as np
from .audio import RATE

LOW = {36, 41, 45}


def fingerprint(x, sample, radius):
    # Locate the rising low-frequency body near the printed grid. Suppress
    # hats before alignment and retain the attack, pitch sweep and release.
    left = sample - radius - 640
    right = sample + radius + 2560
    if sample < 0 or sample >= len(x):
        return None
    frame = np.zeros(right-left)
    start = max(0, left)
    stop = min(len(x), right)
    frame[start-left:stop-left] = x[start:stop]
    spectrum = np.fft.rfft(frame)
    freq = np.fft.rfftfreq(len(frame), 1/RATE)
    spectrum[(freq < 30) | (freq > 280)] = 0
    low = np.fft.irfft(spectrum, len(frame))
    power = np.cumsum(np.r_[0., low**2])
    pos = np.arange(640, 641+2*radius, 16)
    rise = power[pos+320] - 2*power[pos] + power[pos-320]
    i = int(rise.argmax())
    if rise[i] < 320*.002**2:
        return None
    at = int(pos[i])
    y = low[at:at+2240]
    parts = [np.abs(np.fft.rfft(y[k:k+960]*np.hanning(960), 2048))[4:35]
             for k in (0, 480, 1120)]
    tail = np.linalg.norm(parts[2])/max(np.linalg.norm(parts[0]), 1e-9)
    feature = np.concatenate(parts)
    feature /= max(np.linalg.norm(feature), 1e-9)
    # Short lag tolerance after alignment. Positive waveform correlation
    # distinguishes repeated samples from unrelated drums of similar pitch.
    wave = low[at-160:at+1760:16]
    wave /= max(np.linalg.norm(wave), 1e-9)
    return feature, wave, tail, (left+at)/RATE


def suggest(x, score, anchors=None):
    anchors = anchors or {}
    beat = score.get('divisions', 4)
    bar = beat*score['meter']
    seconds = 60/(score['bpm']*beat)
    notes = score['parts'][0]['notes']
    hits = {}
    fills = set()
    for index, n in enumerate(notes):
        sounds = {n['p'], *n.get('extra', [])}
        if sounds & {47, 48, 50}:
            fills.add(n['t'])
        bass = sounds & LOW
        if len(bass) != 1 or sounds & {35, 43}:
            continue
        sample = round((score.get('offset', 0)+n['t']*seconds)*RATE)
        fp = fingerprint(x, sample, min(1120, round(seconds*RATE*.5)))
        if fp is not None:
            hits[index] = (bass.pop(), n['t'], fp)
    if not anchors.keys() <= hits.keys():
        raise ValueError('Unusable reference')
    refs = list(anchors) if anchors else [
        i for i,(p,_,f) in hits.items()
        if p==36 and f[2]<.48 and not notes[i].get('autoKick')]
    if not refs:
        return []
    features = np.array([hits[i][2][0] for i in refs])
    ticks = np.array([hits[i][1] for i in refs])
    changes = []
    for i,(pitch,t,(feature,wave,tail,time)) in hits.items():
        if i in anchors:
            if anchors[i] != pitch:
                changes.append(dict(index=i, before=pitch, after=anchors[i], time=time, reason='reference'))
            continue
        if not anchors and (pitch==36 or tail>.48 or any(abs(t-u)<=beat for u in fills)):
            continue
        similarity = np.einsum('ij,j->i',features,feature)
        eligible = similarity>=.90
        if not anchors:
            # Require the same metrical position in other bars. No feedback
            # from suggested changes into the reference population.
            eligible &= (ticks%bar==t%bar) & (ticks//bar!=t//bar)
        matches = []
        for j in np.flatnonzero(eligible):
            k = refs[j]
            other = hits[k][2]
            if abs(other[2]-tail)>.22:
                continue
            center = len(wave)-1
            corr = np.correlate(wave,other[1],'full')[center-10:center+11].max()
            if corr >= .84:
                matches.append((float((similarity[j]+corr)/2),k))
        matches.sort(reverse=True)
        if not matches:
            continue
        best,k = matches[0]
        target = anchors[k] if anchors else 36
        if target==pitch:
            continue
        if anchors:
            if best<.92 or any(anchors[j]!=target and best-v<.06 for v,j in matches):
                continue
        elif len({hits[j][1]//bar for v,j in matches if v>=.90})<3:
            continue
        changes.append(dict(index=i, before=pitch, after=target, time=time,
                            reason='sample' if anchors else 'pattern',
                            similarity=round(best,3), reference=k, referenceTime=hits[k][2][3],
                            support=len(matches)))
    return changes


def apply_to_new_score(x, score):
    """Run one pass over unedited kit labels, preserving timing and other voices."""
    changes = suggest(x, score)
    notes = score['parts'][0]['notes']
    for c in changes:
        n = notes[c['index']]
        pitches = sorted(c['after'] if p==c['before'] else p
                         for p in [n['p'], *n.get('extra', [])])
        n.update(p=pitches[0], extra=pitches[1:], autoKick=dict(c, tick=n['t']))
    score['drumCorrection'] = 'pattern-v1'
    return changes
