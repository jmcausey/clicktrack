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
