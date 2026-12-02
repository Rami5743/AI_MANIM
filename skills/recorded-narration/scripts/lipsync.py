#!/usr/bin/env python3
"""Does the picture keep up with the sound? Two views of a recording's start.

    python3 lipsync.py REC freeze [--to 20]
    python3 lipsync.py REC mouth FROM TO OUT.png [--step 2]

freeze: one character per frame for the first seconds, a line per second:
'0' the frame repeats the last one, '.' small change, 'o'/'O' large change.
A Zoom recording often starts with its picture behind its sound: repeated
frames (0 and . alternating), then a stretch of large changes (the picture
running fast to catch up).

mouth: the mouth, cropped from every STEP-th frame between FROM and TO
(seconds), each tile with its time and a red bar for the loudness of the sound
at that moment. Where the bar is long and the lips are still, and the lips move
later in silence, the picture lags: the anchor is (sound time, picture time)
of the same moment, e.g. the first opening of the lips, a closure on m or p,
the tongue on l. Needs opencv-python-headless<5 (its face detector).
"""
import subprocess, sys
import numpy as np


def frames(rec, a, b, w, h, fmt="gray"):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", rec,
                          "-vf", f"fps=25,scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", fmt, "-"],
                         capture_output=True).stdout
    c = 1 if fmt == "gray" else 3
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w, c) if c > 1 else np.frombuffer(raw, np.uint8).reshape(-1, h, w)


def freeze(rec, to):
    v = frames(rec, 0, to, 320, 180).astype(float)
    d = np.abs(np.diff(v, axis=0)).mean(axis=(1, 2))
    s = ""
    for i, x in enumerate(d, 1):
        s += "0" if x < 0.15 else "." if x < 1 else "o" if x < 3 else "O"
        if i % 25 == 0:
            s += f" {i // 25}\n"
    print(s)


def mouth(rec, a, b, out, step):
    import cv2
    from PIL import Image, ImageDraw
    W, H = 960, 540
    v = frames(rec, a, b, W, H, "rgb24")
    au = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", rec, "-ac", "1",
                         "-ar", "16000", "-f", "s16le", "-"], capture_output=True).stdout
    au = np.frombuffer(au, np.int16).astype(float)
    lv = np.array([np.log1p(np.sqrt((au[i * 640:(i + 1) * 640] ** 2).mean())) if len(au[i * 640:(i + 1) * 640]) else 0
                   for i in range(len(v))])
    lo, hi = np.percentile(lv, 5), np.percentile(lv, 99) + 1e-6
    cas = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    box, tiles = None, []
    for i in range(0, len(v), step):
        fr = v[i]
        f = cas.detectMultiScale(cv2.cvtColor(fr, cv2.COLOR_RGB2GRAY), 1.15, 5, minSize=(80, 80))
        if len(f):
            box = max(f, key=lambda q: q[2] * q[3])
        if box is None:
            continue
        x, y, w, h = box
        im = Image.fromarray(fr[int(y + .5 * h):int(y + 1.05 * h), int(x + .15 * w):int(x + .85 * w)]).resize((120, 94))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, int(120 * max(0, min(1, (lv[i] - lo) / (hi - lo)))), 6], fill=(255, 0, 0))
        d.text((2, 8), f"{a + i / 25:.2f}", fill=(255, 255, 0))
        tiles.append(im)
    c = 12
    S = Image.new("RGB", (120 * c, 94 * ((len(tiles) + c - 1) // c)))
    for i, im in enumerate(tiles):
        S.paste(im, (120 * (i % c), 94 * (i // c)))
    S.save(out)
    print(out)


if __name__ == "__main__":
    rec, what = sys.argv[1], sys.argv[2]
    if what == "freeze":
        freeze(rec, float(sys.argv[sys.argv.index("--to") + 1]) if "--to" in sys.argv else 20)
    else:
        step = int(sys.argv[sys.argv.index("--step") + 1]) if "--step" in sys.argv else 2
        mouth(rec, float(sys.argv[3]), float(sys.argv[4]), sys.argv[5], step)
