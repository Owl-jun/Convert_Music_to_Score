"""Replay the project path on the exact vendor samples, without downmix or SRC."""
from pathlib import Path
import sys
from quality.baseline import sha, write
from revision3.direct import direct, runtime, decode
from .infer import read, ordered, vendor_audio


def control(manifest, paired, dest):
    dest.mkdir(parents=True,exist_ok=False)
    context = runtime()
    predict = direct(context)
    for case in ordered(read(manifest)):
        if case['stage']!='guitar':
            continue
        path = manifest.parent/case['audio']
        folder = paired/case['id']
        if not (folder/'input.json').is_file():
            print(case['id'],'BLOCKED')
            continue
        if sha(path)!=read(folder/'input.json')['sha256']:
            raise ValueError('different input')
        audio = vendor_audio(path)
        target = dest/case['id']
        target.mkdir()
        notes = predict(audio[:,None],16000,target)
        rows = read(folder/'vendor.json')
        same = dict(tokens=rows==read(target/'tokens.json'),
                    notes=notes==decode(rows,context[2],len(audio)/16000))
        write(target/'equal.json',same)
        print(case['id'],same)


if __name__=='__main__':
    control(*map(Path,sys.argv[1:]))

