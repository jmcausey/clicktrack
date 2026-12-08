# clicktrack

**clicktrack** is a command-line audio analysis and music utility written in Python. It analyzes audio for beats, onsets, and changing tempo; generates click tracks; estimates melodic pitches; exports MIDI and MusicXML; and can create a tempo-and-meter MIDI map for import into Ardour.

The repository also includes an interactive rhythm trainer.

## Features

- **Beat and onset analysis** — detect beat positions and note onsets, then generate click tracks in `beats`, `onsets`, or `both` mode.
- **Bar accents** — use a distinct click for the first beat of each bar and configure the number of beats per bar.
- **Tempo tracking** — estimate BPM in overlapping time windows and optionally smooth half-time/double-time (0.5x/2x) octave errors.
- **Tempo and event reports** — export tempo windows, beat/downbeat positions, and onset timestamps to CSV; create a tempo/event timeline PNG.
- **MIDI export** — export estimated melody notes or click events, including tempo and time-signature metadata.
- **Ardour tempo-map export** — create a separate tempo-only MIDI file containing tempo and time-signature events, without melody or click notes.
- **Meter changes** — specify an initial time signature and bar-numbered changes such as 4/4 → 3/4 → 7/8.
- **Pitch estimation and transposition** — estimate pitches with `librosa.yin`, quantize them to detected beat/onset boundaries, and apply a semitone transposition. The default is +2 semitones for written B♭ clarinet.
- **MusicXML export** — create a score from estimated melody notes or click events.
- **Signal utilities** — play a sine test tone, write a sine-wave WAV, or synthesize white, pink, brown, blue, and violet noise.
- **Interactive trainer** — `clicktrack_game.py` provides lessons on meter, tempo folding, tap timing, B♭ clarinet transposition, and beat-versus-onset clicks.

## Code layout

The top-level `clicktrack*.py` files are intentionally small compatibility launchers. The implementation lives in `clicktrack_app/`:

- `audio.py` — audio analysis, tempo tracking, click generation, and audio/MIDI/MusicXML/Ardour exports.
- `game.py` — interactive rhythm-training lessons.
- `lab.py` — MIDI pattern model, transforms, rendering, and lab CLI.
- `editor.py` — optional PySide6 piano-roll GUI.

Tests live in `tests/` and are run with `pytest` or `make test`. Existing commands such as `python clicktrack.py`, `python clicktrack_game.py`, and `python clicktrack_lab.py` remain supported.

## Requirements

- Python 3.10 or newer
- FFmpeg is optional for normal audio analysis, but useful for converting downloaded audio to WAV.
- A working audio output device is needed for playback options and the interactive trainer.

Install system audio libraries on Debian/Ubuntu:

```bash
sudo apt-get update
sudo apt-get install -y libsndfile1 ffmpeg
```

Create a virtual environment and install the Python dependencies:

```bash
git clone https://github.com/jmcausey/clicktrack.git
cd clicktrack

python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

The requirements file includes `librosa`, `matplotlib`, `numpy`, `scipy`, `sounddevice`, and `pytest`.

## Quick start

Analyze an audio file and write the default beat click track:

```bash
python clicktrack.py song.wav
```

Choose the click mode and output path:

```bash
python clicktrack.py song.wav \
  --mode both \
  --beats-per-bar 4 \
  --output song-clicks.wav
```

The supported modes are:

| Mode | Result |
| --- | --- |
| `beats` | Clicks on the estimated beat grid |
| `onsets` | Clicks on detected note onsets |
| `both` | Combines beat and onset clicks |

The default output filename is `<input_stem>_<mode>_clicks.wav`.

## Tempo analysis and reports

Tempo is estimated over overlapping windows. The defaults are an 8-second analysis window and a 4-second hop:

```bash
python clicktrack.py song.wav \
  --tempo-window 8 \
  --tempo-hop 4 \
  --tempo-csv song-tempo.csv \
  --plot-tempo song-tempo.png
```

Use `--no-tempo-smooth` to disable half/double-tempo folding. The CSV includes tempo-window records and timestamped beat, downbeat, and onset records. The PNG plots the windowed BPM estimates and event timeline.

## Ardour tempo map

Create a tempo-only MIDI file for Ardour:

```bash
python clicktrack.py song.wav \
  --ardour-tempo-map song-tempo.mid \
  --time-signature 4/4
```

Add meter changes by bar number. The following example starts in 4/4, changes to 3/4 at bar 9, then to 7/8 at bar 17:

```bash
python clicktrack.py song.wav \
  --ardour-tempo-map song-tempo.mid \
  --time-signature 4/4 \
  --meter-change 9=3/4 \
  --meter-change 17=7/8
```

Meter changes are repeatable and must begin at bar 2 or later. Use `--time-signature` to set the meter at bar 1.

### Import into Ardour

1. Open the Ardour session.
2. Choose **Session → Import**.
3. Select the generated `song-tempo.mid` file.
4. Enable **Use MIDI Tempo Map** in the import options.

The Ardour export contains tempo and time-signature events only; it does not contain melody or click notes. The ordinary `--midi` export can include notes as well as tempo and meter metadata.

### Tempo-map behavior and limitations

- Tempo changes are derived from the existing windowed BPM analysis. They are not guaranteed to identify every instantaneous tempo change or beat-level tempo fluctuation.
- The analysis window and hop determine the temporal granularity. Smaller hops create more frequent estimates but may also produce noisier results.
- Meter changes are supplied explicitly by bar number; the program does not automatically infer changing time signatures.
- `--beats-per-bar` controls audio click-track downbeat accents. It is separate from `--time-signature` and `--meter-change`, which describe MIDI/Ardour export meter metadata. If the audio click track itself crosses a meter change, its accent pattern will not automatically follow the exported meter map.

## MIDI and MusicXML

Export estimated melody notes to MIDI and MusicXML:

```bash
python clicktrack.py solo.wav \
  --mode onsets \
  --midi solo.mid \
  --musicxml solo.musicxml
```

The default export style is `melody`. It estimates pitch with `librosa.yin` and quantizes notes across detected boundaries.

For click-event MIDI/MusicXML instead:

```bash
python clicktrack.py song.wav \
  --mode both \
  --export-style clicks \
  --midi song-clicks.mid \
  --musicxml song-clicks.musicxml
```

Transpose estimated melody notes by semitones with `--transpose-semitones`. The default is `2` (written B♭ clarinet); use `0` for concert pitch:

```bash
python clicktrack.py clarinet.wav \
  --transpose-semitones 0 \
  --midi clarinet-concert.mid
```

Pitch estimation bounds can be adjusted with `--fmin` and `--fmax` (Hz).

## Download audio with yt-dlp

Audio downloading is an optional, separate step; **yt-dlp is not required by clicktrack itself**. Install it and make sure FFmpeg is available:

```bash
pip install yt-dlp
```

For example, download and convert the linked Queen recording to WAV:

```bash
yt-dlp \
  --extract-audio \
  --audio-format wav \
  --audio-quality 0 \
  --output "queen.%(ext)s" \
  "https://www.youtube.com/watch?v=fJ9rUzIMcZQ"
```

Then analyze the downloaded file and create an Ardour tempo map:

```bash
python clicktrack.py queen.wav \
  --mode beats \
  --tempo-window 8 \
  --tempo-hop 2 \
  --tempo-csv queen-tempo.csv \
  --plot-tempo queen-tempo.png \
  --ardour-tempo-map queen-ardour-tempo.mid \
  --time-signature 4/4
```

Use downloaded audio only when you have the rights or permission to do so, and follow the applicable platform terms.

## Tone and noise utilities

Play a 440 Hz tuning tone for three seconds:

```bash
python clicktrack.py --play-tone 440 --tone-duration 3
```

Write five seconds of reproducible pink noise:

```bash
python clicktrack.py --write-noise pink.wav \
  --noise-type pink \
  --noise-duration 5 \
  --seed 42
```

Supported noise colors are `white`, `pink`, `brown`, `blue`, and `violet`.

Write a five-second 440 Hz sine-wave WAV:

```bash
python clicktrack.py --write-sine tuning.wav
```

Use `--play` with an audio-analysis command to play the generated click track after writing it.

## Interactive rhythm trainer

Run all five trainer lessons:

```bash
python clicktrack_game.py --bpm 96 --rounds 5
```

Run the trainer in non-interactive dry-run mode (useful for basic CI checks):

```bash
python clicktrack_game.py --bpm 110 --rounds 5 --dry-run
```

The lessons cover:

1. Recognizing 3/4 versus 4/4 downbeat patterns.
2. Identifying half-time and double-time BPM readings.
3. Tapping along to a four-beat click.
4. Hearing concert pitch versus written B♭ clarinet pitch.
5. Comparing steady beat clicks with note-onset clicks.

## Command-line options

Run the built-in help for the full option list:

```bash
python clicktrack.py --help
python clicktrack_game.py --help
```

| Option | Description |
| --- | --- |
| `input file` | Optional input audio path; required for audio analysis. |
| `-o, --output` | Output click-track WAV path. |
| `--mode` | `beats`, `onsets`, or `both`. |
| `--beats-per-bar` | Number of beats per bar for audio click accents (default: 4). |
| `--tempo-window` | Tempo-analysis window in seconds (default: 8). |
| `--tempo-hop` | Step between tempo windows in seconds (default: 4). |
| `--no-tempo-smooth` | Disable half/double-tempo smoothing. |
| `--tempo-csv` | Write tempo and beat/onset data to CSV. |
| `--plot-tempo` | Write the tempo/event timeline PNG. |
| `--ardour-tempo-map` | Write a tempo-only MIDI map for Ardour. |
| `--time-signature` | Initial MIDI/Ardour meter at bar 1 (default: 4/4). |
| `--meter-change` | Repeatable `BAR=NUM/DEN` meter change. |
| `--midi` | Write a Standard MIDI file. |
| `--musicxml` | Write a MusicXML score. |
| `--export-style` | MIDI/MusicXML content: `melody` or `clicks`. |
| `--transpose-semitones` | Semitone transposition for estimated melody notes (default: +2). |
| `--fmin`, `--fmax` | Pitch-estimation frequency bounds in Hz. |
| `--play` | Play the generated click track after writing. |
| `--play-tone` | Play a sine test tone and exit. |
| `--write-noise` | Write a synthesized noise WAV and exit. |
| `--write-sine` | Write a five-second 440 Hz sine WAV and exit. |
| `--sr` | Target sample rate. |
| `--max-size` | Filter-bank max size for onset-strength calculation. |

## Tests

Run the test suite with:

```bash
pytest -v
```

Or use the Makefile test target:

```bash
make test
```

## Repository layout

```text
.
├── clicktrack.py          # Audio analysis, click generation, MIDI/MusicXML and Ardour exports
├── clicktrack_game.py     # Interactive rhythm trainer
├── test_clicktrack.py     # Unit tests
├── requirements.txt       # Python dependencies
├── Makefile               # Test and project utility targets
├── examples/              # Example assets and workflows
└── .github/               # GitHub configuration and workflows
```

