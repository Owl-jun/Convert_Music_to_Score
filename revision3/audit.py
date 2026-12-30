"""Read-only timing audit on one local project. Output counts only."""
from pathlib import Path
import json
import sys
from collections import Counter
from backend import sheets, vocal, stems
from backend.timing import TempoMap, project
from quality.analysis import quantize
from quality.baseline import sha


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def signature(notes):
    return Counter((n['t'],n['d'],n['p']) for n in notes)


def audit(folder, alternative, real):
    settings = read(real/'time.json')
    bpm, offset = settings['bpm'], settings['offset']
    step = sheets.RATE*30/bpm
    def audio(name):
        return stems.read_wave(folder/(name+'.wav'))[round(offset*sheets.RATE):]
    melody = vocal.lead_line(audio('vocals'), sheets.melody_line(audio('other'),step),step)
    old, new = [], []
    for path in (folder/'words-v5.json', alternative):
        words = read(path)
        split = [dict(n) for n in melody]
        vocal.align(split,words,bpm,offset)
        display = vocal.annotate(melody,words,bpm,offset)
        old.append(signature(split))
        new.append(signature(display))
        print('words, before, after, anchors',len(words),len(split),len(display),
              sum(len(n.get('lyricAnchors',[])) for n in display))
    for versions in (old,new):
        a,b = versions
        print('removed, added',sum((a-b).values()),sum((b-a).values()))
    assert new[0] == new[1] == signature(melody)
    for part in ('guitar','piano'):
        raw = [n for n in read(real/'raw.json') if n['instrument']==part]
        old_grid = quantize(raw,bpm,offset)[1]
        new_grid = project(raw,TempoMap([(0,bpm)],offset))
        print(part,len(raw),len(old_grid),len(new_grid))
    before = read(Path('data/quality/project-before.json'))
    changed = [p for p in before if sha(Path(p['Path'])).upper()!=p['Hash'].upper()]
    print('project files, changed',len(before),len(changed))


if __name__ == '__main__':
    audit(*map(Path,sys.argv[1:]))

