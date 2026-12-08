#!/usr/bin/env bash
# edit.sh: cuts the seven takes by docs/demo/cuts/scene-<n>.txt, burns one caption per scene into a bar at
# the bottom, and joins them between a title card and an end card.
# Reads  ~/Projects/nsit/demo-out/takes/scene-<n>.mp4
# Writes ~/Projects/nsit/demo-out/nsit-demo.mp4   (H.264, yuv420p, 30 fps, no audio)
# Needs ffmpeg: nix shell nixpkgs#ffmpeg -c docs/demo/edit.sh
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
out="${DEMO_OUT:-$HOME/Projects/nsit/demo-out}"; takes="$out/takes"; work="$out/work"; mkdir -p "$work"
sans=/System/Library/Fonts/Helvetica.ttc; mono=/System/Library/Fonts/Menlo.ttc
enc=(-an -r 30 -c:v libx264 -preset medium -crf 20 -pix_fmt yuv420p -video_track_timescale 15360)

# One scene: every kept stretch is trimmed and re-timed, then joined, then captioned.
scene() {
  local n="$1" parts="" labels="" k=0 start end speed
  while read -r start end speed _; do
    case "${start:-}" in ''|\#*) continue ;; esac
    case "$speed" in 0|0.0|0.00) continue ;; esac
    parts+="[0:v]trim=start=$start:end=$end,setpts=(PTS-STARTPTS)/$speed[p$k];"
    labels+="[p$k]"; k=$((k + 1))
  done < "$here/cuts/scene-$n.txt"
  grep "^$n|" "$here/captions.txt" | cut -d'|' -f2- | tr -d '\n' > "$work/caption-$n.txt"
  ffmpeg -v error -y -i "$takes/scene-$n.mp4" -filter_complex \
    "${parts}${labels}concat=n=$k:v=1:a=0,fps=30,drawbox=x=0:y=ih-60:w=iw:h=60:color=0x1f6feb:t=fill,drawtext=fontfile=$sans:textfile=$work/caption-$n.txt:fontcolor=white:fontsize=30:x=(w-text_w)/2:y=h-60+(60-text_h)/2[v]" \
    -map "[v]" "${enc[@]}" "$work/scene-$n.mp4"
}

# A card: lines of text on the terminal's background. card <file> <seconds> <font> <size> <line>...
card() {
  local file="$1" secs="$2"; shift 2
  local filter="" y=330 i=0 font size line
  while [ $# -gt 0 ]; do
    font="$1"; size="$2"; line="$3"; shift 3
    printf '%s' "$line" > "$work/card-$i.txt"
    filter+="drawtext=fontfile=$font:textfile=$work/card-$i.txt:fontcolor=white:fontsize=$size:x=(w-text_w)/2:y=$y,"
    y=$((y + size + 34)); i=$((i + 1))
  done
  ffmpeg -v error -y -f lavfi -i "color=c=0x171717:s=1920x1080:r=30:d=$secs" -vf "${filter%,}" "${enc[@]}" "$file"
}

card "$work/title.mp4" 3 \
  "$sans" 64 "nsit: never say it twice" \
  "$sans" 34 "A Claude Code plugin that gives Claude a project memory" \
  "$sans" 30 " " \
  "$sans" 30 "Shown on a copy of habitat, with habitat's own agent hooks switched off:" \
  "$sans" 30 "everything caught on screen is nsit." \
  "$sans" 30 " " \
  "$sans" 30 "Real Claude Code, live answers. Waiting is shortened; nothing Claude wrote is edited."
for n in 1 2 3 4 5 6 7; do scene "$n"; done
card "$work/end.mp4" 4 \
  "$sans" 56 "nsit: never say it twice" \
  "$sans" 30 " " \
  "$mono" 34 "/plugin marketplace add franko-tujani/never-say-it-twice" \
  "$mono" 34 "/plugin install nsit@never-say-it-twice" \
  "$sans" 30 " " \
  "$sans" 32 "github.com/franko-tujani/never-say-it-twice"

: > "$work/list.txt"
for f in title scene-1 scene-2 scene-3 scene-4 scene-5 scene-6 scene-7 end; do echo "file '$work/$f.mp4'" >> "$work/list.txt"; done
ffmpeg -v error -y -f concat -safe 0 -i "$work/list.txt" -c copy -movflags +faststart "$out/nsit-demo.mp4"
ffprobe -v error -show_entries format=duration -of csv=p=0 "$out/nsit-demo.mp4" | awk '{printf "nsit-demo.mp4: %.1f s\n", $1}'
