# Narration: Kokoro TTS (model files from the kokoro-onnx GitHub releases). Writes sN.wav and stores durations in script.json.
# kokoro.onnx and voices.bin are read from the folder named by KOKORO_DIR, or from video/tts/ next to this script.
import json, os, sys, soundfile as sf, numpy as np
from kokoro_onnx import Kokoro
TTS = os.environ.get('KOKORO_DIR') or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tts')
k = Kokoro(os.path.join(TTS, 'kokoro.onnx'), os.path.join(TTS, 'voices.bin'))
S = json.load(open('script.json')); only = sys.argv[1:]
for s in S:
    if only and s['id'] not in only and 'dur' in s: continue
    a, sr = k.create(s['text'], voice='af_heart', speed=1.05, lang='en-us')
    a = np.concatenate([np.zeros(int(0.25 * sr), dtype=a.dtype), a, np.zeros(int(0.35 * sr), dtype=a.dtype)])
    sf.write(s['id'] + '.wav', a, sr); s['dur'] = len(a) / sr; print(s['id'], round(s['dur'], 1))
json.dump(S, open('script.json', 'w'), indent=1); print('total', round(sum(s['dur'] for s in S), 1))
