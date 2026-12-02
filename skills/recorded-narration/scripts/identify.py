#!/usr/bin/env python3
"""Which scene is each recording, and is it whole?

    python3 identify.py --project video/proj REC...              a table
    python3 identify.py --project video/proj REC --scene 03-xyz  one alignment, cue by cue

For every recording: its speech segments, whether it ends mid-word (cut off),
and the scenes whose cues its sentence lengths fit best. A fit is judged by
the cost of the alignment (common.align; below about 0.1 per cue is a good
fit) and by the speaker's rate rho (speech time over planned cue time): a
recording of the user is usually at 0.55-0.8 of the planned cues, and a rate
far below that means a part of the scene is missing.

This is evidence, not a verdict. Read it with the recordings' times (the user
records the scenes in order, and takes again what went wrong) and, for two
takes of one scene, with compare.py.
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import speech, scenes, cues, align, groups


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--scene")
    ap.add_argument("recordings", nargs="+")
    a = ap.parse_args()
    keys = scenes(a.project)
    for rec in a.recordings:
        sp, cut = speech(rec)
        name = os.path.basename(rec)
        if a.scene:
            cs = cues(a.project, a.scene)
            cost, rho, path = align(sp, [c["end"] - c["start"] for c in cs])
            print(f"{name} -> {a.scene}: cost {cost:.3f} per cue, rate {rho:.2f}{', CUT OFF' if cut else ''}")
            for segs, cn in path:
                d = sp[segs[-1] - 1][1] - sp[segs[0] - 1][0]
                text = " | ".join(cs[n - 1]["text"] for n in cn)
                print(f"  segments {list(segs)} {d:5.2f} s  <->  cues {list(cn)}  {text}")
            print("  groups:", groups(path))
            continue
        fits = []
        for k in keys:
            cd = [c["end"] - c["start"] for c in cues(a.project, k)]
            cost, rho, _ = align(sp, cd)
            fits.append((cost, k, rho))
        fits.sort()
        total = sum(e - s for s, e in sp)
        print(f"{name}: {len(sp)} segments, {total:.1f} s of speech{', CUT OFF' if cut else ''}")
        for cost, k, rho in fits[:3]:
            print(f"    {k:24s} cost {cost:.3f}  rate {rho:.2f}")


if __name__ == "__main__":
    main()
