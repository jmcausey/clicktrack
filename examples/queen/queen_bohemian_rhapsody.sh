#!/bin/sh

yt-dlp -x --audio-format wav \
  -o "queen.%(ext)s" \
  "https://www.youtube.com/watch?v=fJ9rUzIMcZQ" \
&& python ../../clicktrack.py queen.wav \
  --output queen-click.wav \
  --ardour-tempo-map queen-ardour-tempo.mid \
  --tempo-csv queen-tempo.csv \
  --plot-tempo queen-tempo.png

rm queen.wav
