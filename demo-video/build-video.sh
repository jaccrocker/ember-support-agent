#!/usr/bin/env bash
# Renders the 3:00 demo. Run capture first: node capture.mjs (needs the local server on 8791).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
B="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
./node_modules/.bin/tsc --project tsconfig.json
./node_modules/.bin/remotion render src/index.tsx EmberDemo reports/remotion-render.mp4 --public-dir public --browser-executable "$B" --codec h264 --crf 18 --pixel-format yuv420p --concurrency 8 --log error
OUT="reports/ember-demo-final.mp4"
ffmpeg -y -v error -i reports/remotion-render.mp4 -vf 'scale=in_range=auto:out_range=tv' -color_range tv -pix_fmt yuv420p -r 30 -frames:v 5400 -c:v libx264 -preset fast -crf 18 -af 'atrim=duration=180' -c:a aac -b:a 192k -t 180 -movflags +faststart "$OUT"
ffprobe -v error -show_entries stream=codec_name,width,height,r_frame_rate,nb_frames,duration -of csv=p=0 "$OUT"
