"""Local GM sample playback for original scale drills. No bank export."""
from pathlib import Path
from struct import pack, unpack_from as unpack
import os
import sys
import numpy as np
from quality.fixtures import save, RATE
from quality.baseline import write, sha

BANK = Path(os.environ.get('WINDIR','C:/Windows'))/'System32/drivers/gm.dls'
STAGES = ('guitar','piano','duo','band')


def chunks(data):
    pos = 0
    while pos+8 <= len(data):
        key, size = unpack('<4sI',data,pos)
        body = data[pos+8:pos+8+size]
        yield (body[:4], body[4:]) if key==b'LIST' else (key,body)
        pos += 8+size+size%2


class Sampler:
    def __init__(self):
        bank = dict(chunks(BANK.read_bytes()[12:]))
        self.regions = {}
        for _,body in chunks(bank[b'lins']):
            ins = dict(chunks(body))
            _,bank_id,prog = unpack('<III',ins[b'insh'])
            if bank_id not in (0,2**31):
                continue
            number = 128 if bank_id and prog==0 else prog
            if bank_id and prog:
                continue
            self.regions[number] = [dict(chunks(r)) for _,r in chunks(ins[b'lrgn'])]
        table = bank[b'ptbl']
        size,count = unpack('<II',table)
        self.pool = bank[b'wvpl']
        self.offsets = unpack(f'<{count}I',table,size)

    def note(self, program, pitch, length):
        for region in self.regions[program]:
            lo,hi = unpack('<HH',region[b'rgnh'])
            if lo <= pitch <= hi:
                break
        else:
            raise ValueError((program,pitch))
        index, = unpack('<I',region[b'wlnk'],8)
        pos = self.offsets[index]
        _,body = next(chunks(self.pool[pos:]))
        wave = dict(chunks(body))
        fmt,channels,sr,_,_,bits = unpack('<HHIIHH',wave[b'fmt '])
        if (fmt,channels,bits)!=(1,1,16):
            raise ValueError('requires PCM16 mono bank')
        samples = np.frombuffer(wave[b'data'],dtype='<i2').astype(float)
        wsmp = region.get(b'wsmp',wave[b'wsmp'])
        header,root,cents,_,_,loops = unpack('<IHhiII',wsmp)
        t = np.arange(length)/RATE
        x = t*sr*2**((pitch-root+cents/100)/12)
        if loops:
            start,size = unpack('<II',wsmp,header+8)
            x = np.where(x>=start,start+(x-start)%size,x)
        y = np.interp(x,np.arange(len(samples)),samples,right=0)
        y *= np.minimum(1,(length/RATE-t)/.025)
        if program in (0,4,27,30,33):
            y *= np.exp(-1.4*t)
        return y/max(1,np.max(np.abs(y)))


def vlq(n):
    out = [n & 127]
    while n >= 128:
        n >>= 7
        out.insert(0,128 | (n & 127))
    return bytes(out)


def midi(events):
    # 480 ticks/quarter at 120 BPM, default MIDI tempo.
    data = bytearray()
    last = 0
    for tick,event in sorted(events):
        data.extend(vlq(tick-last)+event)
        last = tick
    data.extend(bytes([0,255,47,0]))
    return b'MThd'+pack('>IHHH',6,0,1,480)+b'MTrk'+pack('>I',len(data))+data


def generate(dest):
    dest.mkdir(parents=True,exist_ok=False)
    sampler = Sampler()
    cases = []
    for stage in STAGES:
        for g,p in [(27,0),(30,4),(27,80)]:
            if stage=='guitar' and p==80:
                continue
            name = f'{stage}-{g}-{p}'
            folder = dest/name
            folder.mkdir()
            events,labels = [],[]
            mix = np.zeros(RATE*8)
            parts = [(0,g,'guitar'),(1,p,'piano'),(2,33,'bass'),(9,128,'drums')]
            for ch,program,part in parts:
                if not (stage==part or stage=='band' or stage=='duo' and ch<2):
                    continue
                events.append((0,bytes([192+ch,program%128])))
                for i in range(12):
                    step = (0,2,4,5,7,9,11,12,11,9,7,5)[i]
                    pitch = (48+step,67+step,36+step)[ch] if ch<3 else (36,38)[i%2]
                    a = 480+480*i+(120 if ch==1 else 0)
                    b = a+(360 if ch!=9 else 210)
                    events.extend([(a,bytes([144+ch,pitch,90])),(b,bytes([128+ch,pitch,0]))])
                    start,end = round(a*RATE/960),round(b*RATE/960)
                    mix[start:end] += (.22 if ch<2 else .13)*sampler.note(program,pitch,end-start)
                    if ch<2:
                        labels.append(dict(instrument=part,pitch=pitch,start=a/960,end=b/960))
            (folder/'practice.mid').write_bytes(midi(events))
            save(folder/'input.wav',np.column_stack((mix,mix)))
            write(folder/'labels.json',labels)
            cases.append(dict(id=name,stage=stage,audio=name+'/input.wav',labels=name+'/labels.json',
                              programs=[g if stage!='piano' else None,p if stage!='guitar' else None]))
    write(dest/'manifest.json',dict(kind='sampled-midi',bankHash=sha(BANK),cases=cases))


if __name__=='__main__':
    generate(Path(sys.argv[1]))

