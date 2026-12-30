"""Local YourMT3+ noPS, with a target-family decoder for the R2 benchmark."""
import json
import types
import numpy as np
from .run import ROOT, verified, resample, write


def decode(rows, vocab, duration):
    notes = []
    active = {}
    families = {0:'piano', 2:'piano', 80:'piano', 88:'piano', 24:'guitar', 30:'guitar'}

    def close(key, end):
        start = active.pop(key, None)
        if start is not None and start < min(end, duration):
            program, pitch = key
            notes.append(dict(instrument=families[program], pitch=pitch, program=program,
                              start=start, end=min(end, duration), provenance='YourMT3+ noPS'))

    for i, channels in enumerate(rows):
        base = i*vocab['segment']/vocab['sample_rate']
        ties, events = set(), []
        for tokens in channels:
            header, program, velocity, t = True, None, None, base
            for token in tokens:
                kind, value = vocab['events'][token]
                if kind == 'EOS':
                    break
                if kind == 'tie':
                    header = False
                elif kind == 'program':
                    program = vocab['programs'].get(str(value), [None])[0]
                elif kind == 'velocity':
                    velocity = value
                elif kind == 'shift':
                    t = base + value/vocab['tps']
                elif kind == 'pitch' and program in families:
                    key = program, value
                    if header:
                        ties.add(key)
                    elif velocity is not None:
                        events.append((t, key, velocity))
        for key in active.keys() - ties:
            close(key, base)
        for t, key, velocity in sorted(events):
            close(key, t)
            if velocity:
                active[key] = t
    for key in list(active):
        close(key, duration)
    return sorted(notes, key=lambda n:n['start'])


def runtime():
    verified('ymt/encoder.onnx','c1bd9de8bb59e6320b6eaec51ae730ac22636024efd17c6329670bb82cddb307')
    verified('ymt/decoder_step.onnx','cf03a33ffaaa54402b712df8637b2de0d03fb82600628edf958e1ae8ee5cb3f6')
    vocab = json.loads(verified('ymt/vocab.json','b7e3ed53004cf0030e8344ac19d0d4f5ff36bef24694c764203a13ebc40cdfeb').read_bytes())
    # Only the reviewed numpy/ORT adapter. Never import a model repository or load its bytecode.
    adapter = types.ModuleType('ort_infer')
    source = verified('ymt/ort_infer.py','7867ca96f2a87a8c58966b452ee2a7d2e811c35fb03c4e732e53946781ef0f03')
    exec(compile(source.read_bytes(), str(source), 'exec'), adapter.__dict__)
    sessions = adapter.make_sessions(ROOT/'ymt', threads=4)
    return adapter, sessions, vocab


def direct(context=None):
    adapter, sessions, vocab = context or runtime()

    def predict(x, rate, folder):
        audio = resample(x.mean(axis=1), rate, vocab['sample_rate'])
        n = vocab['segment']
        segments = np.pad(audio, (0, -len(audio)%n)).reshape(-1,n)
        rows, _ = adapter.transcribe_segments(*sessions, segments)
        write(folder/'tokens.json', rows)
        return decode(rows, vocab, len(x)/rate)
    return predict

