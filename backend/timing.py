"""Project absolute performance times to independent score endpoints."""
from bisect import bisect_right
from math import isfinite


class TempoMap:
    def __init__(self, changes, offset=0):
        self.times, self.bpms, self.beats = [], [], []
        for time, bpm in changes:
            if not isfinite(time) or not isfinite(bpm) or bpm <= 0:
                raise ValueError('invalid tempo')
            if self.times and time <= self.times[-1]:
                raise ValueError('tempo changes must increase')
            self.beats.append(self.beat(time) if self.times else 0.)
            self.times.append(time)
            self.bpms.append(bpm)
        if not self.times or not isfinite(offset):
            raise ValueError('missing tempo or invalid offset')
        self.origin = self.beat(offset)

    def beat(self, time):
        i = max(0, bisect_right(self.times, time)-1)
        return self.beats[i] + (time-self.times[i])*self.bpms[i]/60

    def seconds(self, beat):
        i = max(0, bisect_right(self.beats, beat)-1)
        return self.times[i] + (beat-self.beats[i])*60/self.bpms[i]


def project(raw, tempo):
    """32nd-note grid. The index points to exact attacks and releases in raw."""
    score = []
    for i, note in enumerate(raw):
        a, b = note['start'], note['end']
        if not (isfinite(a) and isfinite(b) and b > a):
            raise ValueError('invalid performance interval')
        start = round((tempo.beat(a)-tempo.origin)*8)
        end = max(start+1, round((tempo.beat(b)-tempo.origin)*8))
        score.append(dict(sourceIndex=i, instrument=note['instrument'], pitch=note['pitch'],
                          tick=start, duration=end-start, ppq=8,
                          start=tempo.seconds(tempo.origin+start/8),
                          end=tempo.seconds(tempo.origin+end/8)))
    return score

