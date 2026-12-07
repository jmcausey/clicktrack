# clicktrack

CLI audio analysis, click-track generation, signal synthesis, and interactive rhythm training built on `librosa`, `numpy`, `scipy`, `matplotlib`, and `sounddevice`.

## Features

* **Beat, Downbeat & Onset Click Tracks:** Generate WAV click tracks in `beats`, `onsets`, or `both` modes with configurable meter (`--beats-per-bar`) and separate downbeat, beat, and onset frequencies.
* **Windowed Tempo Tracking & Half/Double Smoothing:** Track BPM across sliding time windows (`--tempo-window`, `--tempo-hop`) with automatic `0.5x` / `2.0x` octave-fold smoothing (`--no-tempo-smooth` to disable).
* **Pitch Estimation & Transposition Exports:** Estimate fundamental frequencies with `librosa.yin`, quantize notes across beat/onset segments, apply transposition (`--transpose-semitones`, defaulting to `+2` for written B♭ clarinet pitch), and export Standard MIDI (`.mid`) and MusicXML (`.musicxml` / `.xml`) or click markers (`--export-style clicks`).
* **CSV & Tempo Timeline Plots:** Export windowed BPM and beat/downbeat/onset timestamps to CSV (`--tempo-csv`) and render a timeline plot PNG (`--plot-tempo`).
* **Tone & Colored Noise Synthesis:** Play sine tones (`--play-tone FREQ`) or write `white`, `pink`, `brown`, `blue`, and `violet` noise WAV files (`--write-noise`).
* **Interactive Rhythm Trainer (`clicktrack_game.py`):** Practice meter identification, half/double tempo folding, tap-along timing, B♭ clarinet transposition, and beat-vs.-onset click recognition.

## Installation

```bash
# Optional system libraries for audio decoding/encoding
sudo apt-get update && sudo apt-get install -y libsndfile1 ffmpeg

pip install librosa matplotlib numpy scipy sounddevice pytest

# CLI Usage Examples (click_track.py)
# Click Tracks, Tempo Tracking & Plots

# 4/4 beat-accented click track with windowed tempo log
./click_track.py song.mp3 --mode beats --beats-per-bar 4 --tempo-window 6 --tempo-hop 3

# Combined beat + onset clicks, tempo CSV, and BPM-over-time PNG plot
./click_track.py recording.wav \
  --mode both \
  --beats-per-bar 4 \
  --tempo-csv tempo_beats.csv \
  --plot-tempo tempo_plot.png \
  -o recording_guide.wav

# Pitch Estimation, MIDI & MusicXML (B♭ Clarinet Default +2 Semitones)
# Export transposed melody (+2 semitones written B-flat clarinet) to MIDI and MusicXML
./click_track.py solo.wav \
  --mode onsets \
  --fmin 146.83 \
  --fmax 1046.50 \
  --transpose-semitones 2 \
  --midi solo_bb_clarinet.mid \
  --musicxml solo_bb_clarinet.musicxml

# Export at concert pitch (0 semitones)
./click_track.py solo.wav --mode onsets --transpose-semitones 0 --midi solo_concert.mid

# Test Tones & Colored Noise
# Play a 440 Hz tuning tone for 3 seconds
./click_track.py --play-tone 440 --tone-duration 3

# Generate 5 seconds of reproducible pink noise
./click_track.py --write-noise pink.wav --noise-type pink --noise-duration 5 --seed 42

# Generate brown noise
./click_track.py --write-noise brown.wav --noise-type brown --noise-duration 10

# Interactive Trainer (clicktrack_game.py)
# Run all 5 interactive rounds at 96 BPM
./clicktrack_game.py --bpm 96 --rounds 5

# Run non-interactively without audio playback (dry-run)
./clicktrack_game.py --bpm 110 --rounds 5 --dry-run

# Testing & CI
# Run the unit test suite locally with pytest:
pytest -v

# GitHub Actions (.github/workflows/pytest.yml) runs 
# pytest -v on pushes and pull requests in a headless environment 
# (SDL_AUDIODRIVER=dummy, MPLBACKEND=Agg).


# Flag / Argument,Script,Default,Description
# filename,click_track.py,None,Input audio file path (required unless using a tone or noise option).
"-o, --output",click_track.py,<stem>_<mode>_clicks.wav,Output click-track WAV file path.
--mode,click_track.py,beats,"Click/segmentation mode: beats, onsets, or both."
--beats-per-bar,click_track.py,4,Beats per measure for downbeat accenting and MusicXML meter.
--downbeat-freq,click_track.py,1600.0,Downbeat click synthesis frequency in Hz.
--beat-freq,click_track.py,1000.0,Regular beat click synthesis frequency in Hz.
--onset-freq,click_track.py,750.0,Onset click synthesis frequency in Hz.
--tempo-window,click_track.py,8.0,Sliding window duration in seconds for tempo tracking.
--tempo-hop,click_track.py,4.0,Hop interval in seconds between tempo windows.
--no-tempo-smooth,click_track.py,False,Disable 0.5x / 2.0x half/double-tempo smoothing across windows.
--fmin / --fmax,click_track.py,65.41 / 2093.0,Minimum and maximum fundamental frequency bounds in Hz for librosa.yin.
--transpose-semitones,click_track.py,2,Semitone shift for estimated melody notes (+2 for written B♭ clarinet; 0 for concert).
--export-style,click_track.py,melody,MIDI/MusicXML content mode: melody (pitch-quantized) or clicks.
--midi,click_track.py,None,Output path for Standard MIDI export (.mid).
--musicxml,click_track.py,None,Output path for MusicXML score export (.musicxml / .xml).
--tempo-csv,click_track.py,None,Output CSV path for windowed BPM and beat/downbeat/onset timestamps.
--plot-tempo,click_track.py,None,Output PNG path for the matplotlib BPM and event timeline chart.
--sr,click_track.py,None (44100 synth),Target sample rate in Hz.
--max-size,click_track.py,10,Filter-bank max_size passed to librosa.onset.onset_strength.
--play,click_track.py,False,Play the generated click track through sounddevice after writing.
--play-tone FREQ,click_track.py,None,"Play a sine tone at FREQ Hz and exit (--tone-duration sets length in seconds, default 2.0)."
--write-noise OUT,click_track.py,None,"Write synthesized noise WAV (--noise-type: white, pink, brown, blue, violet; --noise-duration, default 2.0; --seed)."
--write-sine OUT,click_track.py,None,Write a 5-second 440 Hz sine WAV file and exit.
--bpm,clicktrack_game.py,100.0,Base tempo in BPM for interactive rhythm and tempo rounds.
--rounds,clicktrack_game.py,5,Number of interactive rounds to run (1 to 5).
--dry-run,clicktrack_game.py,False,Run rounds without audio output or interactive prompts.

# Usage Examples
# Run tests: 
make test
# Generate sample WAV, MIDI, MusicXML, CSV, and plot artifacts: 
make samples
# Run trainer dry-run: 
make game
# Clean generated artifacts: 
make clean
# Create timestamped archive: 
make dist
# Inspect archive contents: 
tar -tzf dist/clicktrack_*.tar.gz

# python clicktrack.py song.wav \
  --ardour-tempo-map song-tempo.mid \
  --time-signature 4/4 \
  --meter-change 9=3/4 \
  --meter-change 17=7/8

I've updated your uploaded `clicktrack.py` with an Ardour tempo-map export feature.

**Download updated clicktrack.py⁠**

Complete revised script · 41.6 KB

### **What's added**

- **Ardour tempo-map export:** Creates a tempo-only Standard MIDI file, without melody or click notes.
- **Tempo changes:** Uses the existing windowed BPM analysis to generate MIDI tempo events.
- **Time signatures:** Supports 4/4, 3/4, 6/8, 7/8, and other valid meters.
- **Meter changes:** Specify changes at individual bar numbers.
- **Existing MIDI export:** Now includes time-signature metadata as well.

### **Example**

```
python clicktrack.py song.wav \
  --ardour-tempo-map song-tempo.mid \
  --time-signature 4/4 \
  --meter-change 9=3/4 \
  --meter-change 17=7/8
```

This creates a tempo map with:

| Bar       | Time signature |
| --------- | -------------- |
| 1–8       | 4/4            |
| 9–16      | 3/4            |
| 17 onward | 7/8            |

### **Import into Ardour**

1. Open your Ardour session.
2. Choose **Session → Import**.
3. Select the generated `song-tempo.mid`.
4. Enable **Use MIDI Tempo Map** during import.

Ardour should import the tempo and meter events into its session tempo map.

### **Testing and limitations**

- Python syntax check: passed.
- MIDI tempo-event encoding: passed.
- MIDI time-signature encoding: passed.
- Full audio-processing run: not tested here because this environment lacks the `sounddevice` dependency.

One important distinction: tempo changes are estimated from overlapping analysis windows (4-second steps by default), while meter changes are explicitly specified by bar number. The existing audio click accents still use the fixed `--beats-per-bar` setting.

**The updated file is available above, but I haven't committed it to GitHub.**
