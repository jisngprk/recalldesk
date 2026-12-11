#!/bin/bash
# RecallDesk demo video — slideshow from REAL screenshots of the local UI.
# No screen recording was possible in this VM (no display recorder); every
# frame is a real headless-Chromium capture of the running RecallDesk server
# (local mode, fresh DB, handle-all executed). No AI voiceover: the mp4 is
# silent with burned-in captions; narration text lives in
# docs/DEMO_VIDEO_SCRIPT.md and submission-assets/demo-video-narration.srt.
# Park may replace this with a real screen recording + his own voiceover
# before submitting (recommended — see DEMO-VIDEO-SCRIPT.md checklist).
set -euo pipefail
cd ~/workspace/hackathons/contextcon
S=submission-assets/screenshots
V=submission-assets/video
mkdir -p "$V/slides"
FONT=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf
FONTB=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf

txt() { printf '%s' "$2" > "$V/slides/.t$1.txt"; }
mkcard() { # $1=out $2=line1 $3=line2 $4=line3
  txt a "$2"; txt b "$3"; txt c "$4"
  ffmpeg -y -v error -f lavfi -i "color=c=0x0f2a4a:s=1280x720:d=1" \
    -vf "drawtext=fontfile=$FONTB:fontsize=54:fontcolor=white:x=(w-text_w)/2:y=250:textfile=$V/slides/.ta.txt,drawtext=fontfile=$FONT:fontsize=30:fontcolor=0xbfd6ee:x=(w-text_w)/2:y=340:textfile=$V/slides/.tb.txt,drawtext=fontfile=$FONT:fontsize=24:fontcolor=0x8fb0d0:x=(w-text_w)/2:y=400:textfile=$V/slides/.tc.txt" \
    -frames:v 1 "$1"
}
mkcard "$V/slides/s1-title.png" "RecallDesk" "Never solve it twice - shared memory for support agents" "ContextCon - Track 02 Agentic Support + Track 08 Token Efficiency"
mkcard "$V/slides/s6-numbers.png" "1,771 - 431 tokens (5 tickets)" "67.9-71.5% estimated saving (15 tickets, A+B)" "Local-mode estimates, char/word/BPE - see docs/benchmark-v0.4.json"
mkcard "$V/slides/s7-end.png" "RecallDesk - ContextCon" "One Meko datapack - Triage, Resolver, Auditor" "github.com/jisngprk/recalldesk  (repo to be published by Park)"

# Real UI crops (1280x720 slices of the real screenshots)
ffmpeg -y -v error -i "$S/desk-1280.png" -vf "crop=1280:720:0:0" -frames:v 1 "$V/slides/s2-top.png"
ffmpeg -y -v error -i "$S/desk-full-1280.png" -vf "crop=1280:720:0:1180" -frames:v 1 "$V/slides/s3-tickets.png"
ffmpeg -y -v error -i "$S/desk-full-1280.png" -vf "crop=1280:720:0:1880" -frames:v 1 "$V/slides/s4-memory.png"
ffmpeg -y -v error -i "$S/desk-1280.png" -vf "crop=1280:720:0:180" -frames:v 1 "$V/slides/s5-metrics.png"

# Caption per slide (burned in, bottom bar). Keep text short; full narration in .srt.
cap() { # $1=in $2=out $3=text
  printf '%s' "$3" > "$V/slides/.cap.txt"
  ffmpeg -y -v error -i "$1" -vf "drawbox=x=0:y=660:w=1280:h=60:color=black@0.72:t=fill,drawtext=fontfile=$FONT:fontsize=24:fontcolor=white:x=24:y=676:textfile=$V/slides/.cap.txt" -frames:v 1 "$2"
}
cap "$V/slides/s1-title.png"  "$V/slides/c1.png" "RecallDesk: three agents share one Meko datapack."
cap "$V/slides/s2-top.png"   "$V/slides/c2.png" "Support teams solve the same problem over and over."
cap "$V/slides/s3-tickets.png" "$V/slides/c3.png" "T-101 is learned once; T-102 reuses the fix from T-101."
cap "$V/slides/s4-memory.png" "$V/slides/c4.png" "The Auditor promotes only verified fixes, with source ticket."
cap "$V/slides/s5-metrics.png" "$V/slides/c5.png" "Metrics: 5/5 resolved, 1,771 to 431 tokens on 5 tickets."
cap "$V/slides/s6-numbers.png" "$V/slides/c6.png" "15 tickets: 11 reuse shared memory, 67.9-71.5% fewer tokens."
cap "$V/slides/c7.png" "$V/slides/c7.png" "One datapack, three agents, every answer shows its work." 2>/dev/null || true
cap "$V/slides/s7-end.png"  "$V/slides/c7.png" "One datapack, three agents, every answer shows its work."

# Segment durations (seconds) — total 165s = 2:45, limit < 5:00
ffmpeg -y -v error -loop 1 -t 12 -i "$V/slides/c1.png" -loop 1 -t 28 -i "$V/slides/c2.png" \
  -loop 1 -t 35 -i "$V/slides/c3.png" -loop 1 -t 30 -i "$V/slides/c4.png" \
  -loop 1 -t 30 -i "$V/slides/c5.png" -loop 1 -t 18 -i "$V/slides/c6.png" \
  -loop 1 -t 12 -i "$V/slides/c7.png" \
  -filter_complex "[0:v][1:v][2:v][3:v][4:v][5:v][6:v]concat=n=7:v=1:a=0,fade=t=in:st=0:d=1,fps=30,format=yuv420p" \
  -an -movflags +faststart "$V/recalldesk-demo-245.mp4"

ffprobe -v error -show_entries format=duration,size -of default=nw=1 "$V/recalldesk-demo-245.mp4"
ls -la "$V/"
