#!/usr/bin/env python3
"""A scene of a manim-video project told by the user: their recording of its
narration, the animation re-timed to it. The first and the last scene show the
user on camera; every other scene takes only the recording's sound.

    python3 takes.py --project video/proj TAKE                   all the steps
    python3 takes.py --project video/proj TAKE --only STEP       one of them
    python3 takes.py --project video/proj TAKE --burn            also a preview with subtitles burned in

A take is an entry of <project>/variants/takes.json and a directory
<project>/variants/<TAKE>/ (TAKE is "<scene number>-<suffix>": 03-rec, 03-rec2):

  {"crop": "crop=1440:780:290:300",          the person, in the recording's frame
   "takes": {
     "01-rec": {"key": "01-intro", "recording": "/path/a.mp4", "face": "top",
                "shrink_cue": 12, "sync": [[5.91, 7.40], [6.64, 7.90], [10.37, 10.37]]},
     "03-rec": {"key": "03-window", "recording": "/path/b.mp4",
                "groups": [[1], [2], [3], [3], [4]], "splits": {"3": 12.80}},
     "15-rec": {"key": "15-end", "recording": "/path/c.mp4", "face": "corner"}}}

  groups   for each cue, the speech segments (1-based) it is made of: a cue
           in two breaths has two, two cues in one breath share one (default:
           one segment per cue). identify.py --scene prints them.
  splits   segment -> where to split it between the two cues that share it
           (the dip in loudness between them); default: by planned lengths
  sync     lip-sync anchors, (sound time, picture time) in the recording's own
           seconds; see lipsync.py
  face     "top": the first scene, the window top right at about half the
           width, shrinking to a quarter during cue shrink_cue while the scene
           slides back up from 240 px lower; "corner": the last scene, a fixed
           window of 30% at the bottom right, the scene keeping that corner
           free (it reads PRESENTER_CORNER=1); none: sound only

Steps:
  timing     the speech segments become the cues of a copy of the scene's
             timing.json, from 0.8 s before the first word (t0); the scene's
             pauses and timeline rows are mapped with it ("warp", read by the
             manim-video timing.py); subtitles of every language re-timed
  render     the scene rendered with that timing (TIMING_JSON; TIMING_LAX lets
             an animation the speaker outruns finish late, and reports it)
  presenter  face: the recording cropped to the person, its picture re-timed by
             the anchors, its sound cleaned -> presenter.mp4;
             otherwise the cleaned sound -> voice.m4a
  composite  -> <key>.<suffix>.mp4 (the window shows from the first word to
             the end of the last, fading in and out over a quarter second)
  subs       (with --burn) <key>.<suffix>-subtitled.mp4
"""
import argparse, json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import run, speech

SKILLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SUBFONT = os.path.join(SKILLS, "manim-video", "scripts", "subfont.py")
MANIM = os.environ.get("MANIM", "manim")
HEAD, TAIL = 0.8, 0.9                 # before the first word, after the last
CLEAN = "highpass=f=80,afftdn=nf=-25,loudnorm=I=-16:TP=-1.5"
TOP_W, TOP_SHIFT = 940, 240           # the first scene: the window, and how far the scene sits lower
CORNER_W, CORNER_BOTTOM = 576, 895    # the last scene: 30% of 1920, above two lines of subtitles
P = K = None                          # the project and the scene key


def fmt(t):
    ms = int(round(max(t, 0) * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def scene_dir():
    return os.path.join(P, "scenes", K)


def spans(sp, groups, durations, splits):
    out = [[sp[g[0] - 1][0], sp[g[-1] - 1][1]] for g in groups]
    for j in range(len(groups) - 1):
        if groups[j][-1] == groups[j + 1][0]:
            a, b = sp[groups[j][-1] - 1]
            x = out[j][0] + (out[j + 1][1] - out[j][0]) * durations[j] / (durations[j] + durations[j + 1])
            x = splits.get(str(groups[j][-1]), x)
            x = min(max(x, a + 0.1), b - 0.1)
            out[j][1], out[j + 1][0] = x, x
    return out


def remap(t, old, new):
    for (o1, n1), (o2, n2) in zip(zip(old, new), zip(old[1:], new[1:])):
        if o1 <= t <= o2:
            return n1 + (t - o1) * (n2 - n1) / (o2 - o1) if o2 > o1 else n1
    return new[-1] + t - old[-1] if t > old[-1] else t


def srt_blocks(path):
    return [b.split("\n")[2:] for b in open(path, encoding="utf-8").read().strip().split("\n\n")]


def timing(vdir, cfg):
    tj = json.load(open(os.path.join(scene_dir(), "timing.json"), encoding="utf-8"))
    sp, _ = speech(cfg["recording"])
    groups = cfg.get("groups") or [[i + 1] for i in range(len(sp))]
    flat = [i for g in groups for i in g]
    if sorted(set(flat)) != list(range(1, len(sp) + 1)) or flat != sorted(flat) or len(groups) != len(tj["cues"]):
        sys.exit(f"{len(sp)} speech segments, {len(tj['cues'])} cues: groups do not fit; see identify.py --scene")
    sp = spans(sp, groups, [c["end"] - c["start"] for c in tj["cues"]], cfg.get("splits", {}))
    old_tail = tj["duration"] - tj["cues"][-1]["end"]
    t0, end = sp[0][0] - HEAD, sp[-1][1] + max(TAIL, old_tail)
    old, new = [0.0], [0.0]
    for c, (a, b) in zip(tj["cues"], sp):
        old += [c["start"], c["end"]]; new += [a - t0, b - t0]
    old.append(tj["duration"]); new.append(end - t0)
    for c, (a, b) in zip(tj["cues"], sp):
        o, n = c["end"] - c["start"], b - a
        c["start"], c["end"] = round(a - t0, 3), round(b - t0, 3)
        if "words" in c:
            c["words"] = [[i, round(t * n / o, 2)] for i, t in c["words"]]
    pauses = [dict(e, start=round(remap(e["start"], old, new), 3), end=round(remap(e["end"], old, new), 3))
              for e in tj["events"] if e["kind"] == "pause"]
    tj["events"] = sorted([{"kind": "cue", "n": c["n"], "start": c["start"], "end": c["end"]} for c in tj["cues"]]
                          + pauses, key=lambda e: e["start"])
    tj["duration"] = round(end - t0, 3)
    w = [(o, n) for i, (o, n) in enumerate(zip(old, new)) if i == 0 or o > old[i - 1]]
    tj["warp"] = {"old": [round(o, 3) for o, _ in w], "new": [round(n, 3) for _, n in w]}
    tj["source"] = {"recording": os.path.basename(cfg["recording"]), "t0": round(t0, 3), "end": round(end, 3)}
    json.dump(tj, open(os.path.join(vdir, "timing.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # a subtitle stays until shortly before the next one (the speaker is faster than the plan)
    cs = tj["cues"]
    times = []
    for i, c in enumerate(cs):
        e = (cs[i + 1]["start"] - 0.15) if i + 1 < len(cs) else tj["duration"] - 0.3
        times.append((c["start"], max(c["end"], min(e, c["end"] + 2.5))))
    for name in sorted(os.listdir(scene_dir())):
        if re.fullmatch(r"subtitles(\.[a-z]{2})?\.srt", name):
            blocks = srt_blocks(os.path.join(scene_dir(), name))
            if len(blocks) != len(cs):
                sys.exit(f"{name}: {len(blocks)} subtitles, {len(cs)} cues")
            with open(os.path.join(vdir, name), "w", encoding="utf-8") as f:
                for i, ((a, b), lines) in enumerate(zip(times, blocks), 1):
                    f.write(f"{i}\n{fmt(a)} --> {fmt(b)}\n" + "\n".join(lines) + "\n\n")
    print("timing: t0", round(t0, 3), "duration", tj["duration"])


def render(vdir, cfg):
    cls = re.search(r"^class (\w+)\(\w*Scene\)", open(os.path.join(scene_dir(), "scene.py"), encoding="utf-8").read(),
                    re.M).group(1)
    media = os.path.join(vdir, "_media")
    env = dict(os.environ, TIMING_JSON=os.path.join(vdir, "timing.json"), TIMING_LAX="1")
    if cfg.get("face") == "corner":
        env["PRESENTER_CORNER"] = "1"
    r = run([MANIM, "-qh", "--media_dir", media, "scene.py", cls], cwd=scene_dir(), env=env)
    late = [l.split("TIMING_LAX ")[1] for l in (r.stderr + r.stdout).splitlines() if "TIMING_LAX late" in l]
    if late:
        print("render: late steps:", "; ".join(late))
    os.replace(os.path.join(media, "videos", "scene", "1080p60", f"{cls}.mp4"), os.path.join(vdir, "scene.mp4"))
    run(["rm", "-rf", media])
    print("render: scene.mp4")


def pieces(t0, dur, sync):
    if not sync:
        return [(t0, t0 + dur, t0, t0 + dur)]
    lag0 = sync[0][1] - sync[0][0]
    pts = [(t0, t0 + lag0)] + [tuple(p) for p in sync if t0 < p[0] < t0 + dur] + [(t0 + dur, t0 + dur)]
    return [(v1, v2, a1, a2) for (a1, v1), (a2, v2) in zip(pts, pts[1:])]


def presenter(vdir, cfg, crop):
    src = json.load(open(os.path.join(vdir, "timing.json"), encoding="utf-8"))["source"]
    t0, dur, rec = src["t0"], src["end"] - src["t0"], cfg["recording"]
    if not cfg.get("face"):
        run(["ffmpeg", "-v", "error", "-y", "-i", rec, "-vn", "-af",
             f"atrim=start={t0:.3f}:end={t0 + dur:.3f},asetpts=PTS-STARTPTS,{CLEAN}",
             "-c:a", "aac", "-b:a", "160k", "-ar", "48000", os.path.join(vdir, "voice.m4a")])
        print("presenter: voice.m4a")
        return
    ps = pieces(t0, dur, cfg.get("sync", []))
    fc = [f"[0:v]trim=start={v1:.3f}:end={v2:.3f},setpts=(PTS-STARTPTS)*{(a2 - a1) / (v2 - v1):.5f},{crop},fps=60[p{i}]"
          for i, (v1, v2, a1, a2) in enumerate(ps)]
    fc.append("".join(f"[p{i}]" for i in range(len(ps))) + f"concat=n={len(ps)}:v=1:a=0[v]")
    fc.append(f"[0:a]atrim=start={t0:.3f}:end={t0 + dur:.3f},asetpts=PTS-STARTPTS,{CLEAN}[a]")
    run(["ffmpeg", "-v", "error", "-y", "-i", rec, "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]",
         "-t", f"{dur:.3f}", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "160k", "-ar", "48000", os.path.join(vdir, "presenter.mp4")])
    for v1, v2, a1, a2 in ps:
        print(f"presenter: sound {a1:6.2f}-{a2:6.2f} <- picture {v1:6.2f}-{v2:6.2f} (x{(a2 - a1) / (v2 - v1):.2f})")


def composite(vdir, cfg, name):
    tj = json.load(open(os.path.join(vdir, "timing.json"), encoding="utf-8"))
    out = os.path.join(vdir, f"{K}.{name}.mp4")
    scene, pres = os.path.join(vdir, "scene.mp4"), os.path.join(vdir, "presenter.mp4")
    face = cfg.get("face")
    if not face:
        run(["ffmpeg", "-v", "error", "-y", "-i", scene, "-i", os.path.join(vdir, "voice.m4a"), "-map", "0:v",
             "-map", "1:a", "-c:v", "copy", "-af", "apad", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
             "-shortest", out])
        print(f"composite: {os.path.basename(out)}")
        return
    S, E = tj["cues"][0]["start"], tj["cues"][-1]["end"]
    fades = f"format=yuva420p,fade=in:st={S:.3f}:d=0.25:alpha=1,fade=out:st={E - 0.25:.3f}:d=0.25:alpha=1"
    on = f"enable='between(t,{S:.3f},{E:.3f})'"
    if face == "top":
        A = next(c["start"] for c in tj["cues"] if c["n"] == cfg["shrink_cue"]); B = A + 1.5
        fc = (f"color=black:s=1920x1080:r=60[blk];[blk][0:v]overlay=x=0:"
              f"y='if(lt(t,{A}),{TOP_SHIFT},if(lt(t,{B}),{TOP_SHIFT}-{TOP_SHIFT}*(t-{A})/1.5,0))':eval=frame:shortest=1[bg];"
              f"[1:v]scale=w='if(lt(t,{A}),{TOP_W},if(lt(t,{B}),{TOP_W}-{TOP_W // 2}*(t-{A})/1.5,{TOP_W // 2}))'"
              f":h=-2:eval=frame,{fades}[p];[bg][p]overlay=x='W-w-16':y=16:eval=frame:shortest=1:{on}[v]")
    else:
        h = round(CORNER_W * 780 / 1440 / 2) * 2
        fc = (f"[1:v]scale={CORNER_W}:{h},{fades}[p];"
              f"[0:v][p]overlay=x=W-w-16:y={CORNER_BOTTOM - h}:shortest=1:{on}[v]")
    run(["ffmpeg", "-v", "error", "-y", "-i", scene, "-i", pres, "-filter_complex", fc, "-map", "[v]", "-map", "1:a",
         "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "copy", out])
    print(f"composite: {os.path.basename(out)}")


def subs(vdir, name):
    burn = os.path.join(vdir, "_burn.srt")
    run(["python3", SUBFONT, "--burnable", os.path.join(vdir, "subtitles.srt"), burn])
    style = ("FontName=Subtitle Sans,FontSize=16,Encoding=-1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
             "BorderStyle=1,Outline=1.2,Shadow=0,MarginV=8")
    run(["ffmpeg", "-y", "-v", "error", "-i", os.path.join(vdir, f"{K}.{name}.mp4"),
         "-vf", f"subtitles={burn}:fontsdir={os.path.join(P, 'fonts')}:force_style='{style}'",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-c:a", "copy",
         os.path.join(vdir, f"{K}.{name}-subtitled.mp4")])
    os.remove(burn)
    print(f"subs: {K}.{name}-subtitled.mp4")


def main():
    global P, K
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("take")
    ap.add_argument("--only")
    ap.add_argument("--burn", action="store_true")
    a = ap.parse_args()
    P = os.path.abspath(a.project)
    conf = json.load(open(os.path.join(P, "variants", "takes.json"), encoding="utf-8"))
    cfg = conf["takes"][a.take]
    K = cfg["key"]
    vdir = os.path.join(P, "variants", a.take)
    os.makedirs(vdir, exist_ok=True)
    name = a.take.split("-", 1)[1]
    steps = ["timing", "render", "presenter", "composite"] + (["subs"] if a.burn else [])
    for s in [a.only] if a.only else steps:
        if s == "timing": timing(vdir, cfg)
        if s == "render": render(vdir, cfg)
        if s == "presenter": presenter(vdir, cfg, conf.get("crop", "crop=1440:780:290:300"))
        if s == "composite": composite(vdir, cfg, name)
        if s == "subs": subs(vdir, name)


if __name__ == "__main__":
    main()
