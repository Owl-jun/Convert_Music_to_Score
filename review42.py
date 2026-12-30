"""Create blank human review columns alongside observations. Never update projects."""
import csv
import json
import sys
from pathlib import Path
from backend import sheets,audio,drumtrack
from quality.baseline import sha

def prepare(dest):
    src=Path('data/r4smoke')
    if sha(src/'input')!=sha(Path('data/live/band.wav')):
        raise ValueError('Source mismatch')
    perf={}
    score=sheets.build(src/'mix.wav',155,4,words=json.loads((src/'words-v5.json').read_bytes()),
                       performance=perf)
    dest.mkdir(parents=True,exist_ok=False)
    with (dest/'drums.csv').open('x',encoding='utf-8-sig',newline='') as f:
        rows=csv.writer(f)
        rows.writerow(['source','seconds','candidate_GM','detector','reviewed_seconds','reviewed_GM','accept_reject_missing','notes'])
        for n in sorted(perf['drums'],key=lambda e:e['sample']):
            rows.writerow(['band drums',n['sample']/16000,n['pitch'],n['detector'],'','','',''])
        for mic in (5,9,10,8):
            path,=Path('valid_source').glob(f'*{mic:04d}*wav')
            for t,p,_ in sorted(drumtrack.raw_hits(audio.decode(path)[:480000])):
                rows.writerow([f'mic {mic:04d}',t/16000,p,'bleed possible','','','',''])
    with (dest/'chords.csv').open('x',encoding='utf-8-sig',newline='') as f:
        rows=csv.writer(f)
        rows.writerow(['start_est_s','end_est_s','candidate','coverage','reviewed_start','reviewed_end','reviewed_chord','notes'])
        chords=score['lead']['chords']
        for n,next_n in zip(chords,chords[1:]+[None]):
            rows.writerow([n['t']*15/155,next_n['t']*15/155 if next_n else 30,
                           n['label'],n.get('coverage',''),'','','',''])

if __name__=='__main__':
    prepare(Path(sys.argv[1]))
