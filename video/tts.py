# Narration: Kokoro TTS (model files from the kokoro-onnx GitHub releases), one clip per sentence so the captions can follow the voice.
# kokoro.onnx and voices.bin are read from the folder named by KOKORO_DIR, or from video/tts/ next to this script.
# Reads script.json next to this script; writes <scene>.wav and timing.json (scene length, start and end of each sentence, words per minute)
# into the folder named by WORK (default: the current folder).
import json, os, sys, soundfile as sf, numpy as np
from kokoro_onnx import Kokoro
HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get('WORK', '.')
TTS = os.environ.get('KOKORO_DIR') or os.path.join(HERE, 'tts')
SPEED, LEAD, GAP, TAIL = 0.95, 0.35, 0.45, 0.55          # seconds of silence before, between and after the sentences of a scene
k = Kokoro(os.path.join(TTS, 'kokoro.onnx'), os.path.join(TTS, 'voices.bin'))
S = json.load(open(os.path.join(HERE, 'script.json'))); only = sys.argv[1:]
tpath = os.path.join(WORK, 'timing.json'); T = json.load(open(tpath)) if os.path.exists(tpath) else {}
for s in S:
    if only and s['id'] not in only and s['id'] in T: continue
    sr = 24000; parts = [np.zeros(int(LEAD * sr), dtype=np.float32)]; t = LEAD; sents = []
    for i, x in enumerate(s['sents']):
        a, sr = k.create(x['say'], voice='af_heart', speed=SPEED, lang='en-us')
        nz = np.nonzero(np.abs(a) > 0.004)[0]; a = a[max(0, nz[0] - 480): nz[-1] + 1200]   # trim the silence Kokoro leaves at both ends
        gap = x.get('gap', s.get('gap', GAP)) if i + 1 < len(s['sents']) else s.get('tail', TAIL)
        sents.append({'start': round(t, 3), 'end': round(t + len(a) / sr, 3), 'cap': x['cap']})
        parts += [a.astype(np.float32), np.zeros(int(gap * sr), dtype=np.float32)]; t += len(a) / sr + gap
    a = np.concatenate(parts); sf.write(os.path.join(WORK, s['id'] + '.wav'), a, sr)
    words = sum(len(x['say'].split()) for x in s['sents'])
    T[s['id']] = {'dur': round(len(a) / sr, 3), 'words': words, 'wpm': round(words / (len(a) / sr) * 60), 'sents': sents}
    print(s['id'], T[s['id']]['dur'], 'wpm', T[s['id']]['wpm'])
T = {s['id']: T[s['id']] for s in S}
json.dump(T, open(tpath, 'w'), indent=1); print('total', round(sum(v['dur'] for v in T.values()), 1), 'words', sum(v['words'] for v in T.values()))
