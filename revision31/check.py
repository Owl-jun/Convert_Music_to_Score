"""Trace vendor events independently of the project decoder and evaluate only labelled cases."""
from collections import Counter
from itertools import zip_longest
from pathlib import Path
import sys
from quality.baseline import sha, write
from quality.metrics import evaluate, rates
from revision3.direct import decode
from revision3.run import ROOT
from .infer import read, ordered, STAGES


def trace(rows,v):
    result = []
    for i,block in enumerate(rows):
        base = i*v['segment']/v['sample_rate']
        for channel,row in enumerate(block):
            header,program,velocity,t = True,None,None,base
            for j,token in enumerate(row):
                typ,value = v['events'][token]
                if typ=='EOS' and j:
                    break
                if typ=='program':
                    program = value
                if typ=='tie':
                    header = False
                if typ=='shift':
                    t = base + value/v['tps']
                if typ=='velocity':
                    velocity = value
                group,name = v['programs'].get(str(program),[None,None])
                action = None
                if typ=='pitch':
                    action = 'tie' if header else ('on' if velocity else 'off')
                elif typ=='drum':
                    action = 'drum'
                result.append(dict(segment=i,channel=channel,index=j,token=token,type=typ,value=value,
                                   rawProgram=program,group=group,name=name,time=t,action=action))
    return result


def independent(events,duration,v):
    # Keep raw program and channel separate until note-off, then reduce to targets.
    active,notes = {},[]
    def finish(key,t):
        n = active.pop(key,None)
        if n and min(t,duration)>n['start']:
            notes.append(dict(n,end=min(t,duration)))
    for e in events:
        k = e['channel'],e['rawProgram'],e['value']
        if e['index']==0:
            for old in list(active):
                if old[0]==k[0]:
                    active[old]['continued']=False
        if e['action']=='tie' and k in active:
            active[k]['continued']=True
        if e['type']=='tie':
            for old in list(active):
                if old[0]==k[0] and not active[old]['continued']:
                    finish(old,e['segment']*v['segment']/v['sample_rate'])
        if e['action'] not in ('on','off'):
            continue
        finish(k,e['time'])
        if e['action']=='on':
            group=e['group']
            part = 'guitar' if group in (24,30) else 'piano' if group in (0,2,80,88) else 'other'
            active[k]=dict(instrument=part,program=group,pitch=e['value'],start=e['time'],
                           rawProgram=e['rawProgram'],channel=e['channel'],continued=False)
    for key in list(active):
        finish(key,duration)
    return [n for n in notes if n['instrument']!='other']


def signature(notes):
    return Counter((n['program'],n['pitch'],round(n['start'],7),round(n['end'],7)) for n in notes)


def compare(manifest,run,dest):
    doc = read(manifest)
    v = read(ROOT/'ymt/vocab.json')
    dest.mkdir(parents=True,exist_ok=False)
    results = []
    for c in ordered(doc):
        folder = run/c['id']
        if not (folder/'input.json').exists():
            continue
        meta = read(folder/'input.json')
        if meta['sha256']!=sha(manifest.parent/c['audio']):
            raise ValueError('audio mismatch')
        out = dest/c['id']
        out.mkdir()
        record = dict(id=c['id'],stage=c['stage'],input=meta)
        labels = manifest.parent/c['labels'] if c.get('labels') else None
        ref = read(labels) if labels and labels.is_file() else None
        if ref is not None:
            for part in ('guitar','piano'):
                present = any(n['instrument']==part for n in ref)
                if present != (c['stage'] in (part,'duo','band')):
                    raise ValueError('incomplete labels or wrong stage')
            if any(not (0<=n['start']<n['end']<=meta['duration'] and type(n['pitch'])==int
                        and 0<=n['pitch']<=127) for n in ref if n['instrument'] in ('piano','guitar')):
                raise ValueError('invalid target labels')
            record['labelHash']=sha(labels)
        rows = [read(folder/name) for name in ('vendor.json','tokens.json')]
        def streams(stream):
            return {(i,j):r for i,b in enumerate(stream) for j,r in enumerate(b)}
        a,b = map(streams,rows)
        record['differentRows']=sum(a.get(k)!=b.get(k) for k in a.keys()|b.keys())
        record['totalRows']=len(a.keys()|b.keys())
        record['tokenDiff']=sum(x!=y for k in a.keys()|b.keys()
                                for x,y in zip_longest(a.get(k,[]),b.get(k,[])))
        sigs = []
        for side,tokens in zip(('vendor','current'),rows):
            events = trace(tokens,v)
            write(out/(side+'-trace.json'),events)
            independent_notes = independent(events,meta['duration'],v)
            write(out/(side+'-events.json'),independent_notes)
            notes = decode(tokens,v,meta['duration'])
            if side=='current' and notes!=read(folder/'current.json'):
                raise ValueError('current decoder drift')
            sigs.append(signature(notes))
            record[side]=dict(programs=dict(Counter(str(e['value']) for e in events if e['type']=='program')),
                              decoderDiff=sum((signature(independent_notes)-sigs[-1]).values())+
                                          sum((sigs[-1]-signature(independent_notes)).values()),
                              metrics=evaluate(ref,notes) if ref is not None else None)
        record['vendorOnly']=sum((sigs[0]-sigs[1]).values())
        record['currentOnly']=sum((sigs[1]-sigs[0]).values())
        results.append(record)
        print(c['id'],record['differentRows'],record['tokenDiff'],record['vendorOnly'],record['currentOnly'],
              *(record[k]['decoderDiff'] for k in ('vendor','current')),record['current']['programs'])
    groups = {}
    for stage in STAGES:
        items = [r for r in results if r['stage']==stage]
        if not items or len(items)!=sum(c['stage']==stage for c in doc['cases']) or any(
                r['current']['metrics'] is None for r in items):
            groups[stage]='BLOCKED'
            print(stage,'BLOCKED')
            continue
        groups[stage]={}
        for side in ('vendor','current'):
            ms = [r[side]['metrics'] for r in items]
            stats = {}
            for part in ('guitar','piano'):
                stats[part]=rates(*(sum(m['parts'][part]['onset'][key] for m in ms)
                                    for key in ('reference','predicted','tp')))
            matrix = sum((Counter(m['confusion']) for m in ms),Counter())
            groups[stage][side]=dict(stats=stats,confusion=dict(matrix))
            print(stage,side,*(stats[p]['f1'] for p in stats),matrix['guitar->piano'],matrix['piano->guitar'],
                  *(stats[p]['fn'] for p in stats))
    write(dest/'summary.json',dict(kind=doc['kind'],cases=results,stages=groups))


if __name__=='__main__':
    compare(*map(Path,sys.argv[1:]))

