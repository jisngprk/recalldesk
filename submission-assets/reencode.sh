#!/bin/bash
# Re-encode the RecallDesk demo slideshow (1 fps loop inputs = 165 frames total).
cd ~/workspace/hackathons/contextcon/submission-assets/video
rm -f recalldesk-demo-245.mp4
ffmpeg -y -v error \
  -framerate 1 -loop 1 -t 12 -i slides/c1.png \
  -framerate 1 -loop 1 -t 28 -i slides/c2.png \
  -framerate 1 -loop 1 -t 35 -i slides/c3.png \
  -framerate 1 -loop 1 -t 30 -i slides/c4.png \
  -framerate 1 -loop 1 -t 30 -i slides/c5.png \
  -framerate 1 -loop 1 -t 18 -i slides/c6.png \
  -framerate 1 -loop 1 -t 12 -i slides/c7.png \
  -filter_complex "[0:v][1:v][2:v][3:v][4:v][5:v][6:v]concat=n=7:v=1:a=0,fps=30,format=yuv420p" \
  -an -c:v libx264 -preset ultrafast -crf 20 -movflags +faststart recalldesk-demo-245.mp4
ffprobe -v error -show_entries format=duration,size -show_entries stream=width,height,codec_name -of default=nw=1 recalldesk-demo-245.mp4
