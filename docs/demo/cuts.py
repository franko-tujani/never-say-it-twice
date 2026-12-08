#!/usr/bin/env python3
"""cuts.py <scene-n.tape> <freeze log> <take length in seconds>: prints a draft cut list for one take.

A take alternates between action (typing, then Claude working) and holds (a finished answer sitting on
screen). ffmpeg's freezedetect finds the still stretches; a still stretch of HOLD_MIN seconds or more is
a hold. Each action span belongs to one Type line of the tape, in order: its first part is typing, the
rest is waiting. The draft keeps typing at TYPE_SPEED, squeezes the waiting into WORK_MAX seconds and
keeps HOLD seconds of each hold. Lines are "start end speed  # label"; speed 0 cuts the stretch.
The draft is checked against frames and corrected by hand where a span holds two Type lines.
"""
import re, sys

HOLD_MIN, HOLD, TYPE_SPEED, WORK_MAX, WORK_MIN_SPEED, SECS_PER_CHAR = 3.3, 3.0, 2.5, 3.5, 3.0, 0.044

def typed(tape):
    out, hidden = [], False
    for line in open(tape):
        line = line.strip()
        if line == "Hide": hidden = True
        elif line == "Show": hidden = False
        elif line.startswith('Type "') and not hidden: out.append(line[6:-1])
    return out

def stills(log, total):
    nums = [float(x) for x in re.findall(r"freeze_(?:start|end): ([0-9.]+)", open(log).read())]
    if len(nums) % 2: nums.append(total)
    merged = []
    for s, e in zip(nums[::2], nums[1::2]):
        if merged and s - merged[-1][1] < 0.15: merged[-1][1] = e
        else: merged.append([s, e])
    return merged

def main(tape, log, total):
    total = float(total)
    holds = [(s, e) for s, e in stills(log, total) if e - s >= HOLD_MIN or e >= total - 0.05]
    texts, t, k = typed(tape), 0.0, 0
    for s, e in holds + [(total, total)]:
        if s - t > 0.05:
            text = texts[k] if k < len(texts) else ""
            k += 1
            typing = min(s - t, len(text) * SECS_PER_CHAR)
            if typing > 0.3:
                print(f"{t:.2f} {t + typing:.2f} {TYPE_SPEED}  # type: {text[:50]}")
            rest = s - t - typing
            if rest > 0.05:
                print(f"{t + typing:.2f} {s:.2f} {max(WORK_MIN_SPEED, rest / WORK_MAX):.2f}  # wait")
        if e > s:
            keep = min(HOLD, e - s)
            print(f"{s:.2f} {s + keep:.2f} 1  # hold")
            if e - s - keep > 0.05: print(f"{s + keep:.2f} {e:.2f} 0  # cut")
        t = e

main(*sys.argv[1:4])
