# ClickTrack Music Lab

A shared MIDI-pattern workflow for ClickTrack: generate and transform patterns, edit them in a Qt piano roll, preview them, and export Standard MIDI files.

## Install

From the ClickTrack repository root, copy `clicktrack_lab.py`, `clicktrack_editor.py`, and `test_clicktrack_lab.py` into the repository. Install the Music Lab dependencies:

```bash
python -m pip install -r requirements-music-lab.txt
```

The editor requires PySide6. Playback requires NumPy, SciPy, and sounddevice. Existing audio-analysis dependencies remain in the repository's normal requirements file.

## Create a pattern

```bash
python clicktrack_lab.py create \
  --name "Breakbeat experiment" --style breakbeat --meter 7/8 \
  --bars 4 --bpm 112 --subdivision 4 --seed 42 \
  --out breakbeat.ctpattern --midi breakbeat.mid --wav breakbeat.wav
```

Styles: `rock`, `four-on-floor`, `breakbeat`, `sparse`, and `random`. Native `.ctpattern` files are readable JSON.

## Open the editor

```bash
python clicktrack_lab.py edit breakbeat.ctpattern
```

The Qt editor provides:

- Piano-roll note placement, selection, movement, resizing, and deletion.
- Configurable snap grid, zoom, drum-map names, and a velocity lane.
- Track selection by MIDI channel, plus creation of additional tracks.
- Play, stop, loop, and a moving playhead. Preview playback uses the built-in synthesized preview renderer and the system audio device.
- Native project save and multitrack Standard MIDI export.

### Editing controls

- Click an empty grid cell to add a note to the selected track.
- Drag a note to move it in time or pitch; drag its right edge to resize it.
- Right-click a note or select it and press Delete to remove it.
- Click in the velocity lane to change the nearest note's velocity.
- Ctrl+C / Ctrl+V copies and pastes the selected note.
- Ctrl+S saves; Ctrl+Z restores the most recent edit snapshot; Space toggles playback.
- Use the Track selector to switch MIDI channels; `+ Track` selects an unused channel.

Track assignments are stored in the note's MIDI channel, so the existing `.ctpattern` version 1 format remains compatible. MIDI channel 10 (channel index 9) is conventionally used for drums.

## Multitrack MIDI

Exports are Standard MIDI Type 1 files: a conductor track contains tempo and time signature, followed by one MIDI track for each channel in use. This keeps parts separated in DAWs such as Ardour.

## Transform patterns

```bash
python clicktrack_lab.py transform breakbeat.ctpattern \
  --operation swing --amount 0.25 --out breakbeat-swung.ctpattern \
  --midi breakbeat-swung.mid
```

Operations: `transpose`, `quantize`, `humanize`, `swing`, `reverse`, and `mutate`.

## Tests

```bash
pytest -q test_clicktrack_lab.py
python -m py_compile clicktrack_lab.py clicktrack_editor.py
```

The pattern model, transformations, and MIDI writer are headless. The graphical editor requires PySide6; audio playback additionally requires sounddevice, SciPy, and NumPy.

## Current scope and next steps

This release adds channel-based multitrack editing and a basic loopable preview transport. The audio preview is a simple synthesized guide sound, not a General MIDI soundfont synthesizer. Next milestones: proper track names/program changes, per-track mute/solo/volume, a stronger undo/redo history, count-in/metronome, soundfont playback, and the Rhythm Arcade with live tap timing and scoring.
