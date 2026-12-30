"""Compare identical inputs with the unchanged R2 matcher, never pooling across clips."""
from collections import Counter
import json
from pathlib import Path
import sys
from time import perf_counter

from backend.timing import project, TempoMap
from quality.baseline import write
from quality.bench import case_inputs
from quality.fixtures import PARTS
from quality.metrics import evaluate, rates


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def summarize(rows, part, stage):
    counts = Counter()
    matrix = Counter()
    for row in rows:
        metrics = row[stage]
        matrix.update(metrics['confusion'])
        for key in ('onset','offset'):
            for field in ('reference','predicted','tp'):
                counts[key,field] += metrics['parts'][part][key][field]
    other = 'piano' if part == 'guitar' else 'guitar'
    result = {k:rates(*(counts[k,f] for f in ('reference','predicted','tp'))) for k in ('onset','offset')}
    edits = [row['manualEdits'].get(part) for row in rows]
    result.update(wrong=matrix[part+'->'+other], missing=matrix[part+'->missing'],
                  duplicate=matrix['duplicate:'+part+'->'+other],
                  manualEdits=sum(edits) if stage=='grid32' and None not in edits else None)
    return result


def compare(manifest, runs, output):
    cases = read(manifest)['cases']
    if not cases or len({c['kind'] for c in cases})!=1:
        raise ValueError('use separate real and synthetic manifests')
    output.mkdir(parents=True, exist_ok=False)
    for run in runs:
        engine = run.name.split('-')[0]
        rows = []
        stages = ['raw', 'grid32']
        for c in cases:
            folder = run/c['id']
            result = read(folder/'result.json')
            _, _, labels, hashes = case_inputs(manifest.parent,c)
            if hashes != result['hashes'] or result.get('engine',engine)!=engine:
                raise ValueError(f"input mismatch: {folder}")
            old = 'experiments' in result
            source = folder/engine if old else folder
            raw = read(source/'raw.json')
            start = perf_counter()
            tempo = TempoMap(c['tempoMap'] if 'tempoMap' in c else [(0,c['bpm'])], c['offset'])
            score = project(raw, tempo)
            seconds = perf_counter()-start
            write(output/f"{engine}-{c['id']}.json", score)
            edits = c.get('grid32Edits',{}).get(engine,{})
            if any(k not in PARTS or type(v)!=int or v<0 for k,v in edits.items()):
                raise ValueError('invalid edit count')
            row = dict(id=c['id'], split=c['split'], timbres=c['timbres'], hashes=hashes, manualEdits=edits,
                       raw=evaluate(labels, raw), grid32=evaluate(labels, score),
                       projectionSeconds=seconds, elapsed=result['elapsed'], peakBytes=result['peakProcessBytes'])
            if old:
                row['grid16'] = evaluate(labels,read(source/'quantized.json'))
                if 'grid16' not in stages:
                    stages.insert(1,'grid16')
            rows.append(row)
        groups = {}
        for split in sorted(set(c['split'] for c in cases)):
            subset = [r for r in rows if r['split']==split]
            for i,part in enumerate(PARTS):
                for tone in ['all',*sorted({r['timbres'][i] for r in subset if r['timbres'][i]})]:
                    items = [r for r in subset if tone=='all' or r['timbres'][i]==tone]
                    key = f'{split}/{part}/{tone}'
                    groups[key] = {stage:summarize(items,part,stage) for stage in stages}
                    m = groups[key]['raw']
                    print(engine,key,*(round(g['onset']['f1'],3) if g['onset']['f1'] is not None else '-' for g in groups[key].values()),
                          m['wrong'],m['missing'],m['onset']['fp'],m['onset']['fn'])
        elapsed = sum(r['elapsed'] for r in rows)
        memory = max(r['peakBytes'] for r in rows)
        print(engine,round(elapsed,2), round(memory/2**20),sum(r['projectionSeconds'] for r in rows))
        write(output/f'{engine}.json', dict(run=str(run), kind=cases[0]['kind'], groups=groups, cases=rows,
              elapsed=elapsed, peakBytes=memory, adoption='BLOCKED'))


if __name__=='__main__':
    compare(Path(sys.argv[1]),list(map(Path,sys.argv[3:])),Path(sys.argv[2]))

