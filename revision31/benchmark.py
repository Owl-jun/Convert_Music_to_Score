"""Run E1/E2 locally against the aligned exports."""
import sys
import time
from pathlib import Path
from backend.tempo import estimate
from backend.timing import project, TempoMap
from quality.analysis import separate, extract, resample
from quality.baseline import peak, write, sha
from quality.metrics import separation
from quality.fixtures import PARTS, RATE, save
from .live import load
from .infer import read


def benchmark(src, dest):
    dest.mkdir(parents=True,exist_ok=False)
    inputs = {k:load(src/(k+'.wav')) for k in (*PARTS,'duo','band')}
    for stage in inputs:
        meta = read(src/'paired'/stage/'input.json')
        if meta['sha256'] != sha(src/(stage+'.wav')):
            raise ValueError('E4 input mismatch: '+stage)
    bpm = estimate(resample(inputs['band'].mean(1),RATE,16000))
    print('estimated bpm',bpm)
    def store(folder,raw):
        write(folder/'raw.json',raw)
        if bpm:
            write(folder/'grid32.json',project(raw,TempoMap([(0,bpm)])))
    for stage,x in inputs.items():
        folder = dest/stage
        folder.mkdir()
        start,cpu = time.perf_counter(),time.process_time()
        stems = {stage:x} if stage in PARTS else separate(x,RATE)
        middle = time.perf_counter()
        raw = []
        for part,y in stems.items():
            raw.extend(extract(y,RATE,part)[0])
        result = dict(seconds=time.perf_counter()-start,splitSeconds=middle-start,
                      cpuSeconds=time.process_time()-cpu,peakMiB=peak()/2**20,bpm=bpm)
        store(folder,raw)
        for part,y in stems.items():
            result[part] = dict(count=sum(e['instrument']==part for e in raw))
            if stage not in PARTS:
                save(folder/(part+'.wav'),y)
                other = PARTS[1-PARTS.index(part)]
                result[part].update(separation(inputs[part],y,x,inputs[other]))
        print(stage,result,flush=True)
        write(folder/'result.json',result)
        e4 = src/'paired'/stage/'current.json'
        (folder/'E4').mkdir()
        store(folder/'E4',read(e4))


if __name__=='__main__':
    benchmark(*map(Path,sys.argv[1:]))
