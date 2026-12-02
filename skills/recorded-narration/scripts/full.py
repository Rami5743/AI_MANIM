#!/usr/bin/env python3
"""The whole video in the user's own voice: each scene's latest take.

    python3 full.py --project video/proj [--name proj.voice]

The latest take of a scene is the last one of it in variants/takes.json (list
the takes in the order they were recorded). Every scene must have one. The
dead air is cut by the manim-video rule (scripts/trim.py): a stretch where the
picture is frozen and nothing is said, longer than 1.5 s, is cut to 1.5 s.
Scenes with the presenter on screen are not cut: the picture there is never
frozen, and a cut makes the speaker jump.

Writes <project>/final/voice/<name>.mp4 and <name>[.<lang>].srt, for every
language a take has subtitles in.
"""
import argparse, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "manim-video", "scripts"))
import trim as T


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--name")
    a = ap.parse_args()
    P = os.path.abspath(a.project)
    name = a.name or os.path.basename(P) + ".voice"
    takes = json.load(open(os.path.join(P, "variants", "takes.json"), encoding="utf-8"))["takes"]
    keys = sorted(k for k in os.listdir(os.path.join(P, "scenes")) if os.path.exists(os.path.join(P, "scenes", k, "timing.json")))
    chosen = []
    for k in keys:
        mine = [(t, c) for t, c in takes.items() if c["key"] == k]
        if not mine:
            sys.exit(f"full: scene {k} has no take")
        t, c = mine[-1]
        vdir = os.path.join(P, "variants", t)
        chosen.append((k, vdir, os.path.join(vdir, f"{k}.{t.split('-', 1)[1]}.mp4"), bool(c.get("face"))))
    info = []
    for k, vdir, mp4, face in chosen:
        total = T.duration(mp4)
        info.append((total, [] if face else T.intersect(T.frozen(mp4, total), T.silent(mp4, total))))
    cuts, eps, KEEP = [[] for _ in chosen], 0.06, T.KEEP
    for i, (total, s) in enumerate(info):
        for x, y in s:
            if x > eps and y < total - eps and y - x > KEEP:
                cuts[i].append((x + KEEP / 2, y - KEEP / 2))
    for i, (total, s) in enumerate(info):
        tail = next((total - x for x, y in s if y >= total - eps), 0.0)
        head = next((y for x, y in info[i + 1][1] if x <= eps), 0.0) if i + 1 < len(chosen) else 0.0
        if tail + head <= KEEP:
            continue
        keep_tail = min(tail, max(KEEP / 2, KEEP - head))
        keep_head = min(head, KEEP - keep_tail)
        if tail > keep_tail:
            cuts[i].append((total - tail + keep_tail, total))
        if i + 1 < len(chosen) and head > keep_head:
            cuts[i + 1].append((0.0, head - keep_head))
    out = os.path.join(P, "final", "voice")
    os.makedirs(out, exist_ok=True)
    parts, srts, offset = [], {}, 0.0
    for i, (k, vdir, mp4, _) in enumerate(chosen):
        c = sorted(cuts[i])
        part = os.path.join(out, f"_{k}.mp4")
        T.cut_media(mp4, part, c)
        parts.append(part)
        for f in os.listdir(vdir):
            m = re.fullmatch(r"subtitles(\.[a-z]{2})?\.srt", f)
            if m:
                srts.setdefault(m.group(1) or "", []).extend(
                    (x + offset, y + offset, l) for x, y, l in T.cut_srt(os.path.join(vdir, f), None, c))
        d = T.duration(part)
        print(f"{k}: {os.path.basename(mp4)}, {len(c)} cut(s), {sum(y - x for x, y in c):.2f} s -> {d:.2f} s")
        offset += d
    T.concat(parts, os.path.join(out, f"{name}.mp4"))
    for p in parts:
        os.remove(p)
    for suffix, cs in srts.items():
        T.write_srt(os.path.join(out, f"{name}{suffix}.srt"), cs)
    print(f"whole video: {offset:.2f} s -> {os.path.join(out, name + '.mp4')}")


if __name__ == "__main__":
    main()
