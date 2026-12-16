## Clicktrack

<img width="1024" height="1024" alt="Gemini_Generated_Image_7aa9c2c586d858c5" src="https://github.com/user-attachments/assets/5d164f30-e464-4438-9d0a-f3286f3a47ac" />

ClickTrack is a Python toolkit for audio analysis, rhythm training, and MIDI experimentation. It combines an audio-analysis CLI, an interactive rhythm trainer, and a MIDI pattern laboratory with a piano-roll editor.

## Features

### Audio analysis and click tracks
- Detect beats and note onsets; generate click tracks in beats, onsets, or both modes.
- Accent bar downbeats and configure beats per bar.
- Estimate tempo across overlapping windows, with optional half-/double-time correction.
- Export tempo windows and beat/onset events to CSV, plus a tempo/event timeline PNG.
- Estimate melody pitches with librosa.yin, quantize notes to detected boundaries, and transpose them (default: +2 semitones for written B-flat clarinet).
- Export MIDI and MusicXML for melody or click events.
- Export a tempo-and-meter-only MIDI map for Ardour, including explicitly supplied meter changes.
- Synthesize sine tones and white, pink, brown, blue, or violet noise.

### Rhythm trainer
Lessons cover meter recognition, half-/double-time tempo, tap timing, B-flat clarinet transposition, and beat-versus-onset clicks.

### MIDI pattern lab
Create and transform readable .ctpattern projects, render WAV previews, export multitrack MIDI, inspect piano rolls, and open the optional PySide6 piano-roll editor.

## Requirements

- Python 3.10 or newer.
- FFmpeg is optional and useful for converting downloaded audio to WAV.
- A working audio output device is needed for playback and interactive audio lessons.
- On Debian/Ubuntu, install the system audio library:

    sudo apt-get update
    sudo apt-get install -y libsndfile1 ffmpeg

The PySide6 editor and yt-dlp downloader are optional extras.

## Install

Clone the repository and install it into a virtual environment:

    git clone https://github.com/jmcausey/clicktrack.git
    cd clicktrack
    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install --upgrade pip
    python -m pip install -e ".[dev]"

Install the optional piano-roll GUI when needed:

    python -m pip install -e ".[gui]"

Install yt-dlp support separately if you want to download audio:

    python -m pip install -e ".[download]"

The editable install provides these commands:

| Command | Purpose |
| --- | --- |
| clicktrack | Parent command with audio, game, and lab subcommands |
| clicktrack-audio | Run the audio-analysis CLI directly |
| clicktrack-game | Run the rhythm trainer directly |
| clicktrack-lab | Run the MIDI pattern lab directly |

You can also use python -m clicktrack instead of the installed clicktrack command. From a source checkout, python main.py is a convenience launcher.

## Quick start

Analyze an audio file and create the default beat click track:

    clicktrack audio song.wav

Choose the click mode and output path:

    clicktrack audio song.wav \
      --mode both \
      --beats-per-bar 4 \
      --output song-clicks.wav

The supported modes are beats, onsets, and both. The default output is named <input_stem>_<mode>_clicks.wav.

## Tempo reports

Tempo is estimated over overlapping windows. The defaults are an 8-second window and a 4-second hop:

    clicktrack audio song.wav \
      --tempo-window 8 \
      --tempo-hop 4 \
      --tempo-csv song-tempo.csv \
      --plot-tempo song-tempo.png

Use --no-tempo-smooth to disable half-/double-time folding. The CSV contains tempo-window records and timestamped beat, downbeat, and onset records.

## Ardour tempo map

Create a tempo-only MIDI file for import into Ardour:

    clicktrack audio song.wav \
      --ardour-tempo-map song-tempo.mid \
      --time-signature 4/4

Meter changes are specified by bar number. This example starts in 4/4, changes to 3/4 at bar 9, then to 7/8 at bar 17:

    clicktrack audio song.wav \
      --ardour-tempo-map song-tempo.mid \
      --time-signature 4/4 \
      --meter-change 9=3/4 \
      --meter-change 17=7/8

Meter changes must start at bar 2 or later. To import the map, open the Ardour session, choose Session → Import, select the generated MIDI file, and enable Use MIDI Tempo Map in the import options.

The map contains tempo and time-signature events only; it does not contain melody or click notes. Tempo changes are based on windowed analysis and may not capture every instantaneous tempo fluctuation. Meter changes are supplied explicitly and are not inferred automatically. --beats-per-bar controls audio click accents independently of MIDI meter metadata.

## MIDI and MusicXML

Export estimated melody notes:

    clicktrack audio solo.wav --mode onsets --midi solo.mid --musicxml solo.musicxml

For click-event exports, use --export-style clicks. The default melody transposition is +2 semitones for written B-flat clarinet; use --transpose-semitones 0 for concert pitch. Adjust pitch-estimation bounds with --fmin and --fmax.

## MIDI pattern lab

Create a seeded breakbeat project and export MIDI and WAV:

    clicktrack lab create \
      --name "Breakbeat study" \
      --style breakbeat \
      --meter 4/4 \
      --bars 4 \
      --bpm 110 \
      --seed 42 \
      --out examples/breakbeat.ctpattern \
      --midi examples/breakbeat.mid \
      --wav examples/breakbeat.wav

Inspect, transform, and export a project:

    clicktrack lab show examples/breakbeat.ctpattern --plot breakbeat.png
    clicktrack lab transform examples/breakbeat.ctpattern \
      --operation swing --amount 0.12 --out examples/breakbeat-swing.ctpattern
    clicktrack lab export examples/breakbeat-swing.ctpattern --midi breakbeat-swing.mid

Open the interactive piano-roll editor (requires the gui extra):

    clicktrack lab edit examples/breakbeat.ctpattern

The lab supports create, show, transform, export, and edit subcommands. Run clicktrack lab --help for options.

## Rhythm trainer

Run the five lessons:

    clicktrack game --bpm 96 --rounds 5

Run a non-interactive dry run (also suitable for CI):

    clicktrack game --bpm 110 --rounds 5 --dry-run

## Tone and noise utilities

Play a 440 Hz tuning tone for three seconds:

    clicktrack audio --play-tone 440 --tone-duration 3

Write five seconds of reproducible pink noise:

    clicktrack audio --write-noise pink.wav --noise-type pink --noise-duration 5 --seed 42

Write a five-second 440 Hz sine-wave WAV:

    clicktrack audio --write-sine tuning.wav

## Help

Each command provides its own help:

    clicktrack --help
    clicktrack audio --help
    clicktrack game --help
    clicktrack lab --help

## Tests and development

Install the development extra and run:

    python -m pip install -e ".[dev]"
    python -m pytest -v

The Makefile provides make install, make install-gui, make install-zsh-completions, make test, make samples, and make game.

### Zsh completions

The repository includes completions for `clicktrack` and its standalone `clicktrack-audio`, `clicktrack-game`, and `clicktrack-lab` commands. Install them with:

    make install-zsh-completions

The default install location is `~/.zsh/completions/_clicktrack`. Ensure this directory is on `fpath` before `compinit` in `~/.zshrc`:

    fpath=(~/.zsh/completions $fpath)
    autoload -Uz compinit
    compinit

Restart the shell or run `source ~/.zshrc`. To install somewhere else, set `ZSH_COMPLETION_DIR`, for example `make install-zsh-completions ZSH_COMPLETION_DIR=~/.local/share/zsh/site-functions`.

## Project structure

    .
    ├── clicktrack/              # Installable Python package
    │   ├── __init__.py
    │   ├── __main__.py          # python -m clicktrack
    │   ├── cli.py               # Parent command dispatcher
    │   ├── audio.py             # Audio analysis and exports
    │   ├── game.py              # Interactive rhythm trainer
    │   ├── lab.py               # MIDI pattern model, transforms, and CLI
    │   └── editor.py            # Optional PySide6 piano-roll GUI
    ├── tests/                   # Automated tests
    ├── examples/                # Example patterns and assets
    ├── main.py                  # Source-checkout convenience launcher
    ├── pyproject.toml           # Build metadata and console entry points
    ├── requirements.txt         # Compatibility development install
    ├── Makefile
    └── .github/workflows/       # CI

## License

No license file is currently included in this repository. Add a license before distributing ClickTrack under an open-source license.
