#!/usr/bin/env python3
"""Two takes of one scene, sentence by sentence: which segment of take A says
what segment of take B says.

    python3 compare.py TAKE_A TAKE_B

Prints the matrix of distances (MFCC, dynamic time warping, per step) between
every speech segment of A and every one of B, and the closest B for each A.
The same speaker saying the same words scores about 3-4, different words
about 5. Comparing with a synthetic voice does not work: cross-speaker
distances are all about 5. Needs librosa (pip install librosa).
"""
import os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import speech
import numpy as np
import librosa


def load(rec):
    with tempfile.TemporaryDirectory() as d:
        wav = os.path.join(d, "a.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", rec, "-ac", "1", "-ar", "16000", wav], check=True)
        return librosa.load(wav, sr=16000)[0]


def feat(y, a, b):
    f = librosa.feature.mfcc(y=y[int(a * 16000):int(b * 16000)], sr=16000, n_mfcc=20)[1:]
    return (f - f.mean(1, keepdims=True)) / (f.std(1, keepdims=True) + 1e-6)


def dist(x, y):
    D, wp = librosa.sequence.dtw(X=x, Y=y, metric="euclidean")
    return D[-1, -1] / len(wp)


def main():
    A, B = sys.argv[1:3]
    sa, sb = speech(A)[0], speech(B)[0]
    ya, yb = load(A), load(B)
    fa, fb = [feat(ya, *s) for s in sa], [feat(yb, *s) for s in sb]
    M = np.array([[dist(x, y) for y in fb] for x in fa])
    np.set_printoptions(precision=1, suppress=True, linewidth=200)
    print("rows: segments of", os.path.basename(A), [(round(a, 2), round(b - a, 2)) for a, b in sa])
    print("cols: segments of", os.path.basename(B), [(round(a, 2), round(b - a, 2)) for a, b in sb])
    print(M)
    print("closest column for each row:", list(M.argmin(1) + 1))


if __name__ == "__main__":
    main()
