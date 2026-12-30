"""Offline comparisons only. No model discovery or downloads."""
import json
import sys
import time
from pathlib import Path
import numpy as np
import torch
from quality.analysis import extract, resample, separate
from quality.baseline import peak, sha, write
from quality.fixtures import load, PARTS

ROOT = Path('data/revision3')


def verified(name, digest):
    path = ROOT / name
    if sha(path).lower() != digest:
        raise ValueError(name)
    return path


def sw6():
    import onnxruntime as ort
    path = verified('bs_roformer_sw6.onnx', 'f8b5d6cf72a4ee6e16e007dca423e9fcab0f64bcafd0b77f55cbb2b34cd72169')
    opts = ort.SessionOptions()
    opts.enable_cpu_mem_arena = False
    opts.intra_op_num_threads = 4
    net = ort.InferenceSession(str(path), opts, providers=['CPUExecutionProvider'])

    def split(x, rate):
        chunk, step, fade = 588800, 294400, 58880
        signal = resample(x, rate, 44100)
        padded = np.pad(signal, ((step, step), (0, 0)), mode='reflect')
        out = np.zeros((2, len(padded), 2), np.float32)
        weight = np.zeros(len(padded), np.float32)
        window = torch.hann_window(2048)
        ramp = np.ones(chunk, np.float32)
        ramp[:fade] = np.linspace(0, 1, fade)
        ramp[-fade:] = ramp[:fade][::-1].copy()
        for i in range(0, len(signal)+step, step):
            block = padded[i:i+chunk]
            n = len(block)
            data = torch.from_numpy(np.pad(block, ((0, chunk-n), (0, 0)), mode='reflect').T.copy())
            stft = torch.stft(data, 2048, 512, window=window, return_complex=True)
            packed = torch.view_as_real(stft).permute(1,0,3,2).reshape(4100,1151)
            masks = net.run(None, {'stft_chunk': packed.numpy()})[0]
            for j, idx in enumerate((4,5)):
                m = torch.from_numpy(masks[:,idx].copy()).reshape(1025,2,2,1151)
                spectrum = stft * torch.view_as_complex(m.permute(1,0,3,2).contiguous())
                spectrum[:,0] = 0
                wave = torch.istft(spectrum, 2048, 512, window=window, length=chunk)
                out[j,i:i+n] += wave.numpy().T[:n] * ramp[:n,None]
            weight[i:i+n] += ramp[:n]
            if i+chunk >= len(signal)+step+fade:
                break
        result = out[:,step:-step] / weight[step:-step,None]
        return {k:resample(y,44100,rate)[:len(x)] for k,y in zip(PARTS,result)}
    return split


def run(engine, manifest, dest):
    torch.set_num_threads(4)
    dest.mkdir(parents=True, exist_ok=False)
    start = time.perf_counter()
    if engine == 'SW6':
        split = sw6()
    elif engine == 'E4':
        from revision3.direct import direct
        predict = direct()
    elif engine == 'E2':
        split = separate
    elif engine != 'E1':
        raise ValueError(engine)
    for case in json.loads(manifest.read_text(encoding='utf8'))['cases']:
        folder = dest / case['id']
        folder.mkdir()
        files = {k:manifest.parent/case['files'][k] for k in ('mix', *PARTS)}
        hashes = {k:sha(p) for k,p in files.items()}
        hashes['labels'] = sha(manifest.parent/case['labels'])
        x, rate = load(files['mix'])
        if engine == 'E4':
            raw = predict(x, rate, folder)
        else:
            if engine == 'E1':
                stems = {}
                for k in PARTS:
                    y, sr = load(files[k])
                    if sr != rate or y.shape != x.shape:
                        raise ValueError(k)
                    stems[k] = y
            else:
                stems = split(x, rate)
            raw = [note for k in PARTS for note in extract(stems[k], rate, k)[0]]
        write(folder/'raw.json', raw)
        elapsed = time.perf_counter()-start
        write(folder/'result.json', dict(hashes=hashes, elapsed=elapsed, peakProcessBytes=peak(), engine=engine))
        print(engine, case['id'], len(raw), round(elapsed,2), flush=True)
        start = time.perf_counter()


if __name__ == '__main__':
    run(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))

