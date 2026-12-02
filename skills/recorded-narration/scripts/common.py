"""Shared helpers of the recorded-narration scripts: speech segments of a
recording, a scene's cues, and the alignment of one to the other."""
import json, math, os, re, subprocess, sys
from functools import lru_cache

SILENCE = "silencedetect=n=-35dB:d=0.35"   # a pause between sentences
CLICK = 0.2                                # a "segment" shorter than this is a click


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode:
        sys.exit(r.stderr[-2000:])
    return r


def duration(path):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]).stdout)


def speech(rec):
    """[(start, end)] of the speech in a recording, clicks dropped; and whether
    the recording ends while the speaker is still talking (cut off)."""
    log = subprocess.run(["ffmpeg", "-nostats", "-i", rec, "-af", SILENCE, "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    sil, st = [], None
    for k, v in re.findall(r"silence_(start|end): ([0-9.]+)", log):
        if k == "start":
            st = float(v)
        elif st is not None:
            sil.append((st, float(v))); st = None
    total = duration(rec)
    if st is not None:
        sil.append((st, total))
    # ffmpeg closes a silence that runs to the end at the end: no such silence,
    # and the recording stops mid-word
    cut = not sil or sil[-1][1] < total - 0.1
    m = []
    for a, b in sil:
        if m and a - m[-1][1] < 0.05:
            m[-1] = (m[-1][0], b)
        else:
            m.append((a, b))
    sp = [(m[i][1], m[i + 1][0]) for i in range(len(m) - 1) if m[i + 1][0] - m[i][1] >= CLICK]
    return sp, cut


def scenes(project):
    return sorted(k for k in os.listdir(os.path.join(project, "scenes"))
                  if os.path.exists(os.path.join(project, "scenes", k, "timing.json")))


def cues(project, key):
    return json.load(open(os.path.join(project, "scenes", key, "timing.json"), encoding="utf-8"))["cues"]


def align(sp, cd, rho=None):
    """Align speech segments to cues (planned lengths cd). A cue may take up to
    three segments (pauses inside it), a segment up to three cues (said in one
    breath). Cost: squared log ratio of the lengths, against the speaker's
    overall rate rho; merges cost a little. Returns (cost per cue, rho, path)
    with path = [(segment numbers, cue numbers)], both 1-based."""
    n, m = len(sp), len(cd)
    if not n or not m:
        return math.inf, 0, []
    rho = rho or sum(b - a for a, b in sp) / sum(cd)

    @lru_cache(None)
    def f(i, j):
        if i == n and j == m:
            return 0.0, ()
        if i == n or j == m:
            return math.inf, ()
        best = (math.inf, ())
        for k in range(1, 4):
            for l in range(1, 4):
                if i + k > n or j + l > m or (k > 1 and l > 1):
                    continue
                d, c = sp[i + k - 1][1] - sp[i][0], sum(cd[j:j + l])
                cost = math.log(d / (rho * c)) ** 2 + 0.08 * (k - 1) + 0.25 * (l - 1)
                r = f(i + k, j + l)
                if cost + r[0] < best[0]:
                    best = (cost + r[0], ((tuple(range(i + 1, i + k + 1)), tuple(range(j + 1, j + l + 1))),) + r[1])
        return best
    cost, path = f(0, 0)
    return cost / m, rho, list(path)


def groups(path):
    """For each cue, its segment numbers (a segment shared by cues said in one
    breath appears in each): the form takes.json wants."""
    out = []
    for segs, cs in path:
        for _ in cs:
            out.append(list(segs))
    return out
