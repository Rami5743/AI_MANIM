---
name: recorded-narration
description: >-
  Put the user's own recorded narration into a finished animated video (a
  manim-video project): many recordings (Zoom or camera files, some of them
  false starts or partial), sorted into scenes, the animation of each scene
  re-timed to the user's speech, the user on camera in the first and the last
  scene and their voice alone in the others, each take offered as an option
  beside its scene, and the whole video in their voice. Use when the user
  uploads recordings of themselves reading the narration and asks to add them
  to the video: "הקלטתי את עצמי", "הקול שלי", "הוידאו שלי", "תוסיף את ההקלטות
  לסרטון", "בסצנה הראשונה עם הוידאו שלי", "narrate it myself", "my voice",
  "add my recordings to the video".
---

# The user's own narration in an existing video

The video is a manim-video project: scenes under `scenes/<NN-slug>/`, each
with `timing.json` (its cues), `timeline.py`, `scene.py` and its subtitles.
The user hands over recordings of themselves reading the narration. Each
complete take becomes a version of its scene: the animation **re-rendered** to
the user's speech, never the speech stretched to the animation. In the first
and the last scene the user is also seen. In every other scene they are only heard.

The scripts are in `scripts/`. They need ffmpeg, Manim, `librosa`, and
`opencv-python-headless<5` (OpenCV 5 dropped the face detector). They use the
manim-video skill's `scripts/timing.py` (its `TIMING_JSON`, `TIMING_LAX` and
`warp`): if the project's copy of it is older, update it first.

## 1. Get every file, and say how many arrived

A chat upload may lose files silently. Count what arrived and tell the user
the number before anything else. For many or large files, give them a place to
upload: a release of the project's repository
(`https://github.com/<owner>/<repo>/releases/new`, a new tag each time, up to
2 GB a file, "Publish release" and not "Save draft"). Then read it with
`gh api repos/<owner>/<repo>/releases` and download the asset into a new empty
directory, and unpack a zip with Python's `zipfile`. Duplicates (same bytes) count
once.

## 2. Sort them: which scene, whole or not

```bash
python3 scripts/identify.py --project video/proj REC...
```

For every recording it prints the speech segments, `CUT OFF` if it stops
mid-word, and the best fitting scenes: alignment cost per cue (good: below
about 0.1) and the speaker's rate (speech over planned cue time, usually
0.55-0.8). Decide with three more facts:

- **the recording times** (in the file names): the user records the scenes
  in order, and records again what went wrong. A short file right before a
  long one of the same scene is a false start;
- **the rate**: well below 0.5 means part of the scene is missing (a take that
  stopped). A recording of a few seconds, or with no speech, is waste;
- **the other takes**: `scripts/compare.py A B` matches two takes sentence by
  sentence (the same speaker on the same words scores 3-4, otherwise about
  5). Use it to confirm which segments make which cue. Comparing with a
  synthetic voice does not work.

Tell the user the result as a table: every recording, its scene (or why it
is left out: partial, false start, the first scene again, empty). Keep every
complete take. A scene may have several.

## 3. Map each take's segments to its cues

```bash
python3 scripts/identify.py --project video/proj REC --scene 03-xyz
```

prints the alignment and its `groups`: for each cue, the segments it is
made of. Two cues said in one breath share a segment, and a cue said in two breaths
has two. The alignment judges by lengths only, so check its merges with
`compare.py` against another take (in the PNT video it merged cues 7 and 8
of a take that had merged 8 and 9). Something extra (a repeated word, a short
remark) stays inside its cue: list it for the user to hear.

Where two cues share a segment, find the split: the quietest 150 ms inside the
segment (RMS in dB, about -45 dB against a median of -25), near the point the
planned lengths give. Put it in `splits`.

Write `variants/takes.json` (format in `scripts/takes.py`), the takes of each
scene **in the order they were recorded**: the last one is "the latest".

## 4. Lip sync, for the scenes with the user on screen

A Zoom recording often starts with its picture behind its sound: the frames
stutter, then run fast to catch up, and the first sentence or two are out of
sync. Do not trust one correlation over the whole file: it misses a lag that
only lasts the first seconds.

```bash
python3 scripts/lipsync.py REC freeze                 # repeated frames, then the catch-up
python3 scripts/lipsync.py REC mouth 5.6 8.4 m.png    # the lips against the loudness
```

Read the mouth strip: speech with still lips, then lips moving in silence,
is a lag. Pair moments by eye (the first opening of the lips, a closure on m
or p, the tongue on l) into anchors `(sound time, picture time)`, up to the
point where they agree, and put them in `sync`. After `takes.py`, check
`presenter.mp4` again the same way.

## 5. Room for the user on screen

The manim-video rule 6.7: in the first scene the window is top right, about
half the width, and shrinks to a quarter during one cue (`shrink_cue`) while the
scene, 240 px lower until then, slides back to its place. In the last scene
it is a fixed 30% at the bottom right, above two lines of subtitles. It shows
only from the first word to the end of the last: before and after, the speaker
looks away.

If something of the scene would go under the window, move it, in that version
only: the scene reads `PRESENTER_CORNER=1` (the last scene) and puts the item
in free space. Check by sampling the composite every 0.25 s that no lit pixel
of the scene is under the window, and that the scene stays above the
subtitles. A few stills are not enough.

## 6. Build

```bash
python3 scripts/takes.py --project video/proj 03-rec --burn    # each take
python3 scripts/full.py --project video/proj                   # the whole video, latest takes
```

`takes.py` re-times the scene (pauses and `timeline.py` rows follow through
the `warp` map), renders it, cleans the sound, composes, and re-times the
subtitles of every language. It reports animations the speaker outran
("late steps"): above about half a second, look at that moment. `full.py`
joins the latest take of every scene and cuts dead air as the main video does,
except in the scenes with the user on screen.

Check every take: each sentence starts within about 0.3 s of its subtitle
(silencedetect on the result), and the window rules of step 5 hold.

## 7. Publish

Each take is an option beside its scene, in the order recorded: "בקול
המרצה" for a single take, "(הקלטה 1)", "(הקלטה 2)" for several, "עם המרצה"
for the scenes with the user on screen. The whole video in the user's voice
goes beside the main one. Make it the default only when the user asks. Do not
touch the main video or a scene the user did not ask about.

Report what was checked and how, and list the places only an ear can judge:
an extra word kept in a cue, a late step, a false start kept at a take's
beginning.
