# Narration: Kokoro TTS (model files from the kokoro-onnx GitHub releases). Writes sN.wav and stores durations in script.json.
import json, sys, soundfile as sf, numpy as np
from kokoro_onnx import Kokoro
k = Kokoro('/home/claude/tts/kokoro.onnx', '/home/claude/tts/voices.bin')
S = json.load(open('script.json')); only = sys.argv[1:]
for s in S:
    if only and s['id'] not in only and 'dur' in s: continue
    a, sr = k.create(s['text'], voice='af_heart', speed=1.05, lang='en-us')
    a = np.concatenate([np.zeros(int(0.35 * sr), dtype=a.dtype), a, np.zeros(int(0.55 * sr), dtype=a.dtype)])
    sf.write(s['id'] + '.wav', a, sr); s['dur'] = len(a) / sr; print(s['id'], round(s['dur'], 1))
json.dump(S, open('script.json', 'w'), indent=1); print('total', round(sum(s['dur'] for s in S), 1))
