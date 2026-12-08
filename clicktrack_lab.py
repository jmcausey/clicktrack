#!/usr/bin/env python3
"""A small, scriptable MIDI pattern laboratory for clicktrack.

Patterns are stored as readable JSON projects and can be rendered to MIDI/WAV,
transformed, played, or inspected as a piano roll.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import struct
import sys
import wave
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

PPQ = 480
NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


@dataclass
class Note:
    start: float  # quarter-note beats from the start
    duration: float
    pitch: int = 60
    velocity: int = 90
    channel: int = 9  # General MIDI percussion channel by default

    def validate(self) -> None:
        if self.start < 0 or self.duration <= 0:
            raise ValueError("Notes need a non-negative start and positive duration")
        if not 0 <= self.pitch <= 127 or not 1 <= self.velocity <= 127:
            raise ValueError("MIDI pitch and velocity must be in 0..127 and 1..127")
        if not 0 <= self.channel <= 15:
            raise ValueError("MIDI channel must be between 0 and 15")


@dataclass
class Pattern:
    name: str = "Untitled pattern"
    bpm: float = 100.0
    numerator: int = 4
    denominator: int = 4
    bars: int = 4
    notes: list[Note] | None = None
    ppq: int = PPQ

    def __post_init__(self):
        if self.notes is None:
            self.notes = []
        self.validate()

    @property
    def beats_per_bar(self) -> float:
        return self.numerator * 4.0 / self.denominator

    @property
    def length_beats(self) -> float:
        return self.bars * self.beats_per_bar

    def validate(self) -> None:
        if not 20 <= self.bpm <= 300:
            raise ValueError("BPM must be between 20 and 300")
        if not (1 <= self.numerator <= 32 and self.denominator in (1, 2, 4, 8, 16, 32)):
            raise ValueError("Unsupported time signature")
        if not 1 <= self.bars <= 256:
            raise ValueError("Bars must be between 1 and 256")
        for note in self.notes or []:
            note.validate()
            if note.start >= self.length_beats + 1e-9:
                raise ValueError("A note starts beyond the pattern length")

    def save(self, path: Path) -> None:
        self.validate()
        payload = {"format": "clicktrack-pattern", "version": 1,
                   "pattern": {**asdict(self), "notes": [asdict(n) for n in self.notes or []]}}
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "Pattern":
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("format") != "clicktrack-pattern" or data.get("version") != 1:
            raise ValueError("Not a supported clicktrack pattern project")
        p = dict(data["pattern"])
        p["notes"] = [Note(**n) for n in p.get("notes", [])]
        return cls(**p)


def generate_pattern(*, name="Generated groove", bpm=100.0, meter=(4, 4), bars=4,
                     density=0.55, subdivision=2, style="rock", seed=None,
                     root=36) -> Pattern:
    """Generate a drum pattern. GM drum pitches: kick 36, snare 38, closed hat 42."""
    if not 0 <= density <= 1:
        raise ValueError("Density must be between 0 and 1")
    if subdivision not in (1, 2, 4, 8):
        raise ValueError("Subdivision must be 1, 2, 4, or 8")
    if style not in ("rock", "four-on-floor", "breakbeat", "sparse", "random"):
        raise ValueError("Unknown style")
    rng = random.Random(seed)
    p = Pattern(name=name, bpm=bpm, numerator=meter[0], denominator=meter[1], bars=bars)
    step = 1.0 / subdivision
    steps_per_bar = round(p.beats_per_bar / step)
    for bar in range(bars):
        for i in range(steps_per_bar):
            beat = i * step
            absolute = bar * p.beats_per_bar + beat
            on_beat = abs(beat - round(beat)) < 1e-8
            beat_num = round(beat) % max(1, round(p.beats_per_bar))
            if subdivision >= 2 and i % subdivision == 0:
                if style == "four-on-floor":
                    kick = on_beat
                elif style == "rock":
                    kick = on_beat and beat_num in (0, 2)
                elif style == "breakbeat":
                    kick = on_beat and beat_num in (0, 2) or (not on_beat and rng.random() < 0.12)
                elif style == "sparse":
                    kick = on_beat and beat_num == 0
                else:
                    kick = rng.random() < 0.22
                if kick and (on_beat or rng.random() < density):
                    p.notes.append(Note(absolute, 0.18, root, rng.randint(88, 112)))
                if style == "rock":
                    snare = on_beat and beat_num in (1, 3)
                elif style == "breakbeat":
                    snare = on_beat and beat_num in (1, 3) or rng.random() < 0.08
                elif style == "four-on-floor":
                    snare = on_beat and beat_num in (1, 3)
                else:
                    snare = on_beat and beat_num == 2
                if snare and (rng.random() < max(density, 0.75)):
                    p.notes.append(Note(absolute, 0.16, root + 2, rng.randint(82, 108)))
            hat_probability = density if style != "sparse" else density * 0.35
            if rng.random() < hat_probability:
                accent = on_beat and beat_num == 0
                p.notes.append(Note(absolute, 0.08, root + 6, rng.randint(75, 105) if accent else rng.randint(42, 76)))
    p.notes.sort(key=lambda n: (n.start, n.pitch))
    return p


def transform(p: Pattern, operation: str, *, amount=0.0, seed=None, grid=0.25) -> Pattern:
    """Return a transformed copy; source project is never modified."""
    q = Pattern(p.name, p.bpm, p.numerator, p.denominator, p.bars,
                [Note(**asdict(n)) for n in p.notes or []], p.ppq)
    rng = random.Random(seed)
    if operation == "transpose":
        for n in q.notes:
            n.pitch = max(0, min(127, n.pitch + int(amount)))
    elif operation == "quantize":
        if grid <= 0: raise ValueError("Grid must be positive")
        for n in q.notes: n.start = max(0.0, round(n.start / grid) * grid)
    elif operation == "humanize":
        spread = abs(float(amount))
        for n in q.notes:
            n.start = max(0.0, n.start + rng.uniform(-spread, spread))
            n.velocity = max(1, min(127, n.velocity + rng.randint(-8, 8)))
    elif operation == "swing":
        swing = min(0.49, max(0.0, float(amount)))
        for n in q.notes:
            eighth_index = round(n.start * 2)
            if eighth_index % 2:
                n.start += swing * 0.5
    elif operation == "reverse":
        for n in q.notes:
            n.start = max(0.0, q.length_beats - n.start - n.duration)
        q.notes.sort(key=lambda n: (n.start, n.pitch))
    elif operation == "mutate":
        probability = min(1.0, max(0.0, float(amount)))
        existing = {(round(n.start, 4), n.pitch) for n in q.notes}
        for bar in range(q.bars):
            steps = int(round(q.beats_per_bar / grid))
            for i in range(steps):
                at = bar * q.beats_per_bar + i * grid
                if rng.random() < probability:
                    pitch = rng.choice([36, 38, 42, 46])
                    key = (round(at, 4), pitch)
                    if key in existing:
                        q.notes = [n for n in q.notes if (round(n.start, 4), n.pitch) != key]
                    else:
                        q.notes.append(Note(at, min(0.2, grid * 0.8), pitch, rng.randint(50, 110)))
        q.notes.sort(key=lambda n: (n.start, n.pitch))
    else:
        raise ValueError(f"Unknown transform: {operation}")
    q.validate()
    return q


def load_pattern(path: Path) -> Pattern:
    """Load a native .ctpattern project or import a Standard MIDI file."""
    if path.suffix.lower() not in (".mid", ".midi"):
        return Pattern.load(path)
    try:
        import mido
    except ImportError as exc:
        raise ValueError("Importing MIDI files requires mido; install it with: pip install mido") from exc
    midi = mido.MidiFile(path)
    ppq = midi.ticks_per_beat
    bpm = 120.0
    numerator, denominator = 4, 4
    notes: list[Note] = []
    max_tick = 0
    for track in midi.tracks:
        tick = 0
        active: dict[tuple[int, int], list[tuple[int, int]]] = {}
        for msg in track:
            tick += msg.time
            max_tick = max(max_tick, tick)
            if msg.type == "set_tempo" and tick == 0:
                bpm = 60_000_000.0 / msg.tempo
            elif msg.type == "time_signature" and tick == 0:
                numerator, denominator = msg.numerator, msg.denominator
            elif msg.type == "note_on" and msg.velocity > 0:
                active.setdefault((msg.channel, msg.note), []).append((tick, msg.velocity))
            elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
                key = (msg.channel, msg.note)
                if active.get(key):
                    start_tick, velocity = active[key].pop(0)
                    start = start_tick / ppq
                    duration = max(1 / PPQ, (tick - start_tick) / ppq)
                    notes.append(Note(start, duration, msg.note, velocity, msg.channel))
    max_beats = max([n.start + n.duration for n in notes] + [max_tick / ppq, 1.0])
    bar_beats = numerator * 4.0 / denominator
    bars = max(1, math.ceil(max_beats / bar_beats))
    # Keep imported notes and metadata in the common quarter-note beat coordinate system.
    return Pattern(path.stem, min(300.0, max(20.0, bpm)), numerator, denominator, bars, notes)


def _vlq(value: int) -> bytes:
    value = max(0, int(value)); out = [value & 0x7F]; value >>= 7
    while value:
        out.insert(0, (value & 0x7F) | 0x80); value >>= 7
    return bytes(out)


def _track(events: list[tuple[int, int, bytes]]) -> bytes:
    events.sort(key=lambda e: (e[0], e[1]))
    data = bytearray(); previous = 0
    for tick, _priority, payload in events:
        data.extend(_vlq(tick - previous)); data.extend(payload); previous = tick
    data.extend(b"\x00\xff\x2f\x00")
    return b"MTrk" + struct.pack(">I", len(data)) + data


def write_midi(p: Pattern, path: Path) -> Path:
    """Write a type-1 Standard MIDI file with a conductor track and one track per channel."""
    p.validate()
    tempo = round(60_000_000 / p.bpm)
    conductor = [(0, 0, b"\xff\x51\x03" + tempo.to_bytes(3, "big")),
                 (0, 1, bytes([0xFF, 0x58, 4, p.numerator, int(math.log2(p.denominator)), 24, 8]))]
    channels = sorted({n.channel for n in p.notes or []})
    tracks = [_track(conductor)]
    for channel in channels:
        name = ("Drums" if channel == 9 else f"Channel {channel + 1}").encode("ascii")
        events = [(0, 0, b"\xff\x03" + _vlq(len(name)) + name)]
        for n in p.notes or []:
            if n.channel != channel: continue
            start = round(n.start * PPQ); end = max(start + 1, round((n.start + n.duration) * PPQ))
            events.append((start, 2, bytes([0x90 | channel, n.pitch, n.velocity])))
            events.append((end, 1, bytes([0x80 | channel, n.pitch, 0])))
        tracks.append(_track(events))
    body = b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), PPQ) + b"".join(tracks)
    path.write_bytes(body)
    return path


def render_wav(p: Pattern, path: Path, *, sr=44100) -> Path:
    """Render a simple preview using sine tones; drum pitches are mapped to useful timbres."""
    import numpy as np
    duration = p.length_beats * 60.0 / p.bpm + 0.25
    audio = np.zeros(int(duration * sr), dtype=np.float64)
    for n in p.notes or []:
        start = int(n.start * 60.0 / p.bpm * sr)
        length = min(int(max(0.04, n.duration * 60.0 / p.bpm) * sr), len(audio) - start)
        if length <= 0: continue
        t = np.arange(length) / sr
        if n.pitch % 12 == 0: # kick-like low sweep
            freq = 100.0 * np.exp(-t * 18.0) + 38.0
            tone = np.sin(2 * np.pi * np.cumsum(freq) / sr)
        elif n.pitch % 12 == 2: # snare-like noise burst
            tone = np.random.default_rng(n.pitch + start).standard_normal(length) * np.exp(-t * 35)
        else:
            tone = np.sin(2 * np.pi * (500 + n.pitch * 9) * t) * np.exp(-t * 65)
        audio[start:start + length] += tone * (n.velocity / 127.0) * 0.32
    peak = np.max(np.abs(audio)) if len(audio) else 0
    if peak: audio *= 0.92 / peak
    pcm = (np.clip(audio, -1, 1) * 32767).astype("int16")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr); wf.writeframes(pcm.tobytes())
    return path


def plot_piano_roll(p: Pattern, path: Path | None = None, *, show=False, edit=False) -> None:
    """Draw a piano roll; in edit mode left-click adds notes and right-click deletes nearest."""
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(12, 4.8))

    def redraw():
        ax.clear()
        for n in p.notes or []:
            ax.barh(n.pitch, n.duration, left=n.start, height=0.72,
                    alpha=0.45 + 0.5*n.velocity/127)
        for bar in range(p.bars + 1):
            ax.axvline(bar * p.beats_per_bar, linewidth=1.0, alpha=0.45)
        ax.set_xlim(0, p.length_beats); ax.set_ylim(24, 84)
        ax.set_xlabel("Quarter-note beats"); ax.set_ylabel("MIDI pitch")
        suffix = " | left-click add, right-click delete, S save, Q close" if edit else ""
        ax.set_title(f"{p.name} — {p.bpm:g} BPM, {p.numerator}/{p.denominator}{suffix}")
        ax.set_yticks(range(24, 85, 6)); ax.grid(axis="y", alpha=0.2)
        fig.canvas.draw_idle()

    def on_click(event):
        if not edit or event.inaxes != ax or event.xdata is None or event.ydata is None:
            return
        at = max(0.0, round(event.xdata * 4) / 4)
        pitch = max(24, min(84, int(round(event.ydata))))
        if event.button == 1:
            if at < p.length_beats:
                p.notes.append(Note(at, 0.25, pitch, 90))
                p.notes.sort(key=lambda n: (n.start, n.pitch))
        elif event.button == 3 and p.notes:
            nearest = min(p.notes, key=lambda n: abs(n.start-at) * 2 + abs(n.pitch-pitch))
            if abs(nearest.start-at) <= 0.5 and abs(nearest.pitch-pitch) <= 2:
                p.notes.remove(nearest)
        redraw()

    def on_key(event):
        if edit and event.key == "s":
            print("Use the editor's output path option to save after closing.")
        elif edit and event.key == "q":
            plt.close(fig)

    redraw()
    if edit:
        fig.canvas.mpl_connect("button_press_event", on_click)
        fig.canvas.mpl_connect("key_press_event", on_key)
    if path:
        fig.savefig(path, dpi=160)
    if show or edit:
        plt.show()
    plt.close(fig)


def describe(p: Pattern) -> str:
    return (f"{p.name}\n{p.bpm:g} BPM | {p.numerator}/{p.denominator} | {p.bars} bars | "
            f"{len(p.notes or [])} notes | {p.length_beats:g} quarter-note beats")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Create, transform, inspect, and export MIDI patterns.")
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("create", help="Generate a drum groove project")
    c.add_argument("--out", type=Path, default=Path("groove.ctpattern")); c.add_argument("--midi", type=Path)
    c.add_argument("--wav", type=Path); c.add_argument("--plot", type=Path)
    c.add_argument("--name", default="Generated groove"); c.add_argument("--bpm", type=float, default=100)
    c.add_argument("--meter", default="4/4"); c.add_argument("--bars", type=int, default=4)
    c.add_argument("--density", type=float, default=0.55); c.add_argument("--subdivision", type=int, choices=(1,2,4,8), default=2)
    c.add_argument("--style", choices=("rock","four-on-floor","breakbeat","sparse","random"), default="rock")
    c.add_argument("--seed", type=int); c.add_argument("--show", action="store_true")
    t = sub.add_parser("transform", help="Transform an existing project")
    t.add_argument("project", type=Path); t.add_argument("--out", type=Path, required=True)
    t.add_argument("--operation", choices=("transpose","quantize","humanize","swing","reverse","mutate"), required=True)
    t.add_argument("--amount", type=float, default=0.25); t.add_argument("--grid", type=float, default=0.25)
    t.add_argument("--seed", type=int); t.add_argument("--midi", type=Path); t.add_argument("--plot", type=Path); t.add_argument("--show", action="store_true")
    s = sub.add_parser("show", help="Inspect a project")
    s.add_argument("project", type=Path); s.add_argument("--plot", type=Path); s.add_argument("--show", action="store_true")
    ed = sub.add_parser("edit", help="Open an interactive piano-roll editor")
    ed.add_argument("project", type=Path); ed.add_argument("--out", type=Path)
    ed.add_argument("--midi", type=Path)
    e = sub.add_parser("export", help="Export a project")
    e.add_argument("project", type=Path); e.add_argument("--midi", type=Path); e.add_argument("--wav", type=Path); e.add_argument("--plot", type=Path); e.add_argument("--show", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "create":
            try: meter = tuple(int(x) for x in args.meter.split("/"))
            except Exception as exc: raise ValueError("Meter must look like 4/4 or 7/8") from exc
            if len(meter) != 2: raise ValueError("Meter must look like 4/4 or 7/8")
            p = generate_pattern(name=args.name, bpm=args.bpm, meter=meter, bars=args.bars,
                                 density=args.density, subdivision=args.subdivision,
                                 style=args.style, seed=args.seed)
            p.save(args.out); print(f"Saved project: {args.out}")
            if args.midi: write_midi(p, args.midi); print(f"Wrote MIDI: {args.midi}")
            if args.wav: render_wav(p, args.wav); print(f"Wrote preview: {args.wav}")
        else:
            p = load_pattern(args.project)
            if args.command == "transform":
                p = transform(p, args.operation, amount=args.amount, grid=args.grid, seed=args.seed)
                p.save(args.out); print(f"Saved transformed project: {args.out}")
                if args.midi: write_midi(p, args.midi); print(f"Wrote MIDI: {args.midi}")
            elif args.command == "export":
                if args.midi: write_midi(p, args.midi); print(f"Wrote MIDI: {args.midi}")
                if args.wav: render_wav(p, args.wav); print(f"Wrote preview: {args.wav}")
            elif args.command == "edit":
                try:
                    from clicktrack_editor import launch_editor
                except ImportError as exc:
                    raise ValueError("The interactive MIDI editor requires PySide6. Install it with: pip install PySide6") from exc
                return launch_editor(args.project, args.out, args.midi)
            print(describe(p))
        if getattr(args, "plot", None): plot_piano_roll(p, args.plot, show=args.show); print(f"Wrote piano roll: {args.plot}")
        elif getattr(args, "show", False): plot_piano_roll(p, show=True)
        return 0
    except (ValueError, OSError, KeyError) as exc:
        print(f"Error: {exc}", file=sys.stderr); return 2


if __name__ == "__main__":
    raise SystemExit(main())
