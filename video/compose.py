"""Builds the video from the recorded scenes: WORK=<folder> python video/compose.py out.mp4   (or: compose.py --stills 3,12.5,40 folder; compose.py --check 3 lists stretches where the picture stands still)

For every output frame (1920x1080, 30 a second) it takes the page frame of that moment from frames/<id>/, zooms onto the part
rec.py marked, draws the pointer and its clicks, and sets the page in a window with the caption of the sentence being spoken
(timing.json, from tts.py) on a dark band under it, so a caption never covers the app. The cards fill the frame, one still per sentence.
The scenes' narration (<id>.wav) is joined, brought to -16 LUFS and muxed in as AAC."""
import bisect, json, os, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent; WORK = Path(os.environ.get('WORK', '.'))
S = json.load(open(HERE / 'script.json')); T = json.load(open(WORK / 'timing.json'))
OW, OH, FPS, DSF, PW, PH = 1920, 1080, 30, 1.5, 1280, 720
FONT = '/usr/share/fonts/opentype/inter/Inter-SemiBold.otf'
font = ImageFont.truetype(FONT, 48)
FADE = 0.3
VW, VH, VX, VY = 1600, 900, 160, 16          # the window the app is shown in; the captions sit under it
BG = (24, 17, 13)
MASK = Image.new('L', (VW, VH), 0); ImageDraw.Draw(MASK).rounded_rectangle((0, 0, VW - 1, VH - 1), 16, fill=255)


def ease(p): p = min(1.0, max(0.0, p)); return p * p * (3 - 2 * p)


def wrap(text, width):
    """Greedy lines; two lines are then balanced so that no single word is left alone on the second."""
    lines, cur = [], ''
    for w in text.split():
        if cur and font.getlength(cur + ' ' + w) > width: lines.append(cur); cur = w
        else: cur = (cur + ' ' + w).strip()
    lines.append(cur)
    if len(lines) == 2:
        w = text.split(); k = min(range(1, len(w)), key=lambda i: max(font.getlength(' '.join(w[:i])), font.getlength(' '.join(w[i:]))))
        lines = [' '.join(w[:k]), ' '.join(w[k:])]
    return lines


def chunks(text, width=1560):
    """A sentence as one caption of at most two lines, or split at its punctuation into several."""
    if len(wrap(text, width)) <= 2: return [text]
    best = None
    for i, ch in enumerate(text[:-1]):
        if ch in '.:;,' and text[i + 1] == ' ':
            a, b = text[:i + 1], text[i + 2:]; score = abs(len(a) - len(b)) + (0 if ch in '.:;' else 25)
            if best is None or score < best[0]: best = (score, a, b)
    if best is None:
        w = text.split(); best = (0, ' '.join(w[:len(w) // 2]), ' '.join(w[len(w) // 2:]))
    return chunks(best[1], width) + chunks(best[2], width)


def caption_image(text, boxed=False):
    """White on the dark band; on a card (boxed) the same text in a dark box."""
    lines = wrap(text, 1560); lh = 62; w = int(max(font.getlength(l) for l in lines)) + 72; h = lh * len(lines) + 30
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    if boxed: d.rounded_rectangle((0, 0, w - 1, h - 1), 22, fill=BG + (235,))
    for i, l in enumerate(lines): d.text((w / 2, 15 + lh * i + lh / 2), l, font=font, fill=(255, 255, 255, 255), anchor='mm')
    return im


def captions(t, boxed=False):
    """[(start, end, image)] for a scene: each sentence, split by length where it needs more than two lines."""
    out = []
    for i, s in enumerate(t['sents']):
        parts = chunks(s['cap']); total = sum(len(p) for p in parts); a = s['start']
        hold = (t['sents'][i + 1]['start'] - 0.12) if i + 1 < len(t['sents']) else min(t['dur'], s['end'] + 1.5)
        for j, p in enumerate(parts):
            b = a + (s['end'] - s['start']) * len(p) / total
            out.append((a - 0.1, hold if j == len(parts) - 1 else b - 0.02, caption_image(p, boxed))); a = b
    return out


def pointer():
    s = 4; im = Image.new('RGBA', (30 * s, 44 * s), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    pts = [(2, 2), (2, 34), (10, 27), (16, 41), (22, 38), (16, 25), (27, 25)]
    d.polygon([(x * s, y * s) for x, y in pts], fill=(255, 255, 255, 255)); d.line([(x * s, y * s) for x, y in pts + pts[:1]], fill=(20, 14, 10, 255), width=3 * s, joint='curve')
    return im.resize((39, 57), Image.LANCZOS)
PTR = pointer()


class Clip:
    def __init__(self, s):
        self.id = s['id']; self.t = T[self.id]; self.dir = WORK / 'frames' / self.id; self.m = json.load(open(self.dir / 'meta.json'))
        self.card = self.m.get('card'); self.dur = self.t['dur']; self.caps = captions(self.t, self.card); self.cache = (None, None)

    def src(self, t):
        i = max(0, bisect.bisect_right(self.m['frames'], t) - 1)
        if self.cache[0] != i: self.cache = (i, Image.open(self.dir / (f'{i:05d}.png' if self.card else f'{i:05d}.jpg')).convert('RGB'))
        return i, self.cache[1]

    def zoom(self, t):
        cx, cy, z = PW / 2, PH / 2, 1.0
        for i, (t0, x, y, s, d) in enumerate(self.m['zooms']):
            if t < t0: break
            p = ease((t - t0) / d); cx, cy, z = cx + (x - cx) * p, cy + (y - cy) * p, z + (s - z) * p
        if self.card: z = 1.0 + 0.025 * t / self.dur
        w, h = PW / z, PH / z
        return min(max(cx - w / 2, 0), PW - w), min(max(cy - h / 2, 0), PH - h), z

    def mouse(self, t):
        if not self.m['moves']: return None
        x, y = self.m['moves'][0][2:4]
        for t0, t1, x0, y0, x1, y1 in self.m['moves']:
            if t < t0: break
            p = ease((t - t0) / max(0.01, t1 - t0)); x, y = x0 + (x1 - x0) * p, y0 + (y1 - y0) * p
        return x, y

    def frame(self, t, caption=True):
        i, im = self.src(t); x0, y0, z = self.zoom(t)
        cap = next((k for k, (a, b, _) in enumerate(self.caps) if a <= t < b), None) if caption else None
        m = self.mouse(t); click = next(((t - c, x, y) for c, x, y in self.m['clicks'] if 0 <= t - c < 0.45), None)
        key = (i, round(x0, 1), round(y0, 1), round(z, 3), cap, m and (round(m[0]), round(m[1])), click and round(click[0], 2))
        if self.card: view, k = im.resize((OW, OH), Image.BICUBIC, box=(x0 * DSF, y0 * DSF, (x0 + PW / z) * DSF, (y0 + PH / z) * DSF)), OW / PW
        else: view, k = im.resize((VW, VH), Image.LANCZOS, box=(x0 * DSF, y0 * DSF, (x0 + PW / z) * DSF, (y0 + PH / z) * DSF)), VW / PW
        if m:
            px, py = (m[0] - x0) * z * k, (m[1] - y0) * z * k
            if click is not None:
                e = click[0] / 0.45; r = 14 + 52 * e; a = int(210 * (1 - e)); ov = Image.new('RGBA', (int(2 * r + 12),) * 2, (0, 0, 0, 0)); cx, cy = (click[1] - x0) * z * k, (click[2] - y0) * z * k
                ImageDraw.Draw(ov).ellipse((4, 4, 2 * r + 4, 2 * r + 4), outline=(221, 90, 27, a), width=7, fill=(221, 90, 27, a // 4)); view.paste(ov, (int(cx - r - 4), int(cy - r - 4)), ov)
            view.paste(PTR, (int(px) - 3, int(py) - 3), PTR)
        if self.card: im = view
        else: im = Image.new('RGB', (OW, OH), BG); im.paste(view, (VX, VY), MASK)
        if cap is not None: self.put(im, self.caps[cap][2])
        return key, im

    def put(self, im, c):
        """The caption: centred in the band under the window, or near the foot of a card."""
        im.paste(c, ((OW - c.width) // 2, OH - 150 - c.height // 2 if self.card else (VY + VH + OH - c.height) // 2), c)


def run(out=None, stills=None, folder=None, check=None):
    clips = [Clip(s) for s in S]; starts = [0]
    for c in clips: starts.append(starts[-1] + round(c.dur * FPS) / FPS)
    total = starts[-1]; print('total %.2f s' % total, [(c.id, round(a, 2)) for c, a in zip(clips, starts)])
    def at(g):
        k = min(len(clips) - 1, bisect.bisect_right(starts, g) - 1); c = clips[k]; t = g - starts[k]
        key, im = c.frame(t)
        if k and t < FADE:
            _, prev = clips[k - 1].frame(clips[k - 1].dur - 0.02, caption=False); _, bare = c.frame(t, caption=False)
            mix = Image.blend(prev, bare, ease(t / FADE)); key = None
            cap = next((x for x in c.caps if x[0] <= t < x[1]), None)
            if cap: c.put(mix, cap[2])
            im = mix
        return (k, key), im
    if check:
        # One frame a second, compared with the one before: a run of equal pictures longer than `check` seconds is a still stretch.
        from PIL import ImageChops, ImageStat
        prev, run_, bad = None, 0, []
        for g in range(int(total)):
            im = at(float(g))[1].resize((480, 270), Image.BILINEAR)
            same = prev is not None and max(ImageStat.Stat(ImageChops.difference(prev, im)).mean) < 0.02
            run_ = run_ + 1 if same else 0; prev = im
            if run_ >= check: bad.append(g)
        print('still stretches over %.0f s end at second:' % check, bad or 'none'); return
    if stills:
        Path(folder).mkdir(exist_ok=True)
        for g in stills: at(g)[1].save(Path(folder) / f'still_{g:06.1f}.jpg', quality=80)
        return
    wavs = WORK / 'wavs.txt'; wavs.write_text(''.join(f"file '{(WORK / (c.id + '.wav')).resolve()}'\n" for c in clips))
    voice = WORK / 'voice.wav'
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', str(wavs), '-af', 'loudnorm=I=-16:TP=-1.5:LRA=11', '-ar', '48000', '-ac', '2', str(voice)], check=True)
    ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{OW}x{OH}', '-r', str(FPS), '-i', '-', '-i', str(voice),
                           '-c:v', 'libx264', '-preset', 'medium', '-crf', '19', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-ar', '48000', '-t', f'{total:.3f}', '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    last = (None, None)
    for n in range(round(total * FPS)):
        key, im = at(n / FPS)
        if key[1] is None or key != last[0]: last = (key, im.tobytes())
        ff.stdin.write(last[1])
        if n % 600 == 0: print('frame', n, flush=True)
    ff.stdin.close(); ff.wait(); print('wrote', out)


if __name__ == '__main__':
    if sys.argv[1] == '--check': run(check=float(sys.argv[2]) if len(sys.argv) > 2 else 3.0)
    elif sys.argv[1] == '--stills': run(stills=[float(x) for x in sys.argv[2].split(',')], folder=sys.argv[3])
    else: run(out=sys.argv[1])
