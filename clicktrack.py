#!/usr/bin/env python3
"""Generate bar-accented click tracks, tones, noise, and MIDI/MusicXML/CSV/plot exports."""

import argparse
import csv
from pathlib import Path
import sys
from xml.etree.ElementTree import Element, SubElement, tostring

import librosa
import matplotlib.pyplot as plt
import numpy as np
from scipy.io.wavfile import write
import sounddevice as sd

NOISE_TYPES = ("white", "pink", "brown", "blue", "violet")
CLICK_MODES = ("beats", "onsets", "both")
EXPORT_STYLES = ("melody", "clicks")

NOTE_NAMES_SHARP = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def normalize_to_int16(signal: np.ndarray, headroom: float = 0.9) -> np.ndarray:
  """Normalize a 1-D floating-point signal cleanly into 16-bit PCM range."""
  arr = np.asarray(signal, dtype=np.float64)
  if arr.size == 0:
    return np.zeros(0, dtype=np.int16)
  peak = np.max(np.abs(arr))
  if peak > 0:
    scaled = (arr / peak) * 32767.0 * headroom
  else:
    scaled = np.zeros_like(arr)
  return np.clip(scaled, -32768.0, 32767.0).astype(np.int16)


def synthesize_noise(
    noise_type: str = "white",
    duration: float = 2.0,
    samplerate: int = 44100,
    seed: int | None = None,
) -> np.ndarray:
  """Generate 1-D normalized float noise in [-1.0, 1.0] for white, pink, brown, blue, or violet."""
  if noise_type not in NOISE_TYPES:
    raise ValueError(f"Unsupported noise type '{noise_type}'. Choose from: {', '.join(NOISE_TYPES)}")

  count = max(1, int(round(samplerate * duration)))
  rng = np.random.default_rng(seed)
  white = rng.standard_normal(count)

  if noise_type == "white":
    signal = white
  elif noise_type == "pink":
    b0 = b1 = b2 = b3 = b4 = b5 = b6 = 0.0
    pink = np.empty(count, dtype=np.float64)
    for i, x in enumerate(white):
      b0 = 0.99886 * b0 + x * 0.0555179
      b1 = 0.99332 * b1 + x * 0.0750759
      b2 = 0.96900 * b2 + x * 0.1538520
      b3 = 0.86650 * b3 + x * 0.3104856
      b4 = 0.55000 * b4 + x * 0.5329522
      b5 = -0.7616 * b5 - x * 0.0168980
      pink[i] = b0 + b1 + b2 + b3 + b4 + b5 + b6 + x * 0.5362
      b6 = x * 0.115926
    signal = pink
  elif noise_type == "brown":
    brown = np.cumsum(white)
    brown -= np.mean(brown)
    signal = brown
  elif noise_type == "blue":
    blue = np.diff(white, prepend=white[0])
    signal = blue
  elif noise_type == "violet":
    violet = np.diff(white, n=2, prepend=[white[0], white[0]])
    signal = violet

  peak = np.max(np.abs(signal))
  return signal / peak if peak > 0 else signal


def play_tone(
    frequency: float = 440.0,
    duration: float = 2.0,
    samplerate: int = 44100,
    amplitude: float = 0.3,
) -> None:
  """Play a pure sine test tone at FREQUENCY (Hz) through sounddevice."""
  if frequency <= 0:
    raise ValueError("Tone frequency must be positive.")
  t = np.arange(int(round(samplerate * duration)), dtype=np.float64) / samplerate
  wave = amplitude * np.sin(2.0 * np.pi * frequency * t)
  sd.play(normalize_to_int16(wave, headroom=1.0), samplerate=samplerate, blocking=True)


def write_noise_wav(
    output_path: Path,
    noise_type: str = "white",
    duration: float = 2.0,
    samplerate: int = 44100,
    seed: int | None = None,
) -> Path:
  """Write a colored or white noise WAV file."""
  signal = synthesize_noise(
      noise_type=noise_type,
      duration=duration,
      samplerate=samplerate,
      seed=seed,
  )
  write(str(output_path), samplerate, normalize_to_int16(signal))
  return output_path


def write_sine_wav(
    output_path: Path,
    frequency: float = 440.0,
    duration: float = 5.0,
    samplerate: int = 44100,
) -> Path:
  """Write a 16-bit sine wave WAV file."""
  t = np.linspace(0.0, duration, int(round(samplerate * duration)), endpoint=False)
  signal = np.sin(2.0 * np.pi * frequency * t)
  write(str(output_path), samplerate, normalize_to_int16(signal))
  return output_path


def _fold_tempo_to_reference(bpm: float, reference_bpm: float, min_bpm: float = 20.0, max_bpm: float = 300.0) -> float:
  """Fold `bpm` by half/double (0.5x, 1.0x, 2.0x) to stay closest to `reference_bpm`."""
  if bpm <= 0 or reference_bpm <= 0:
    return max(min_bpm, bpm)
  candidates = [bpm * 0.5, bpm, bpm * 2.0]
  valid = [c for c in candidates if min_bpm <= c <= max_bpm]
  pool = valid if valid else candidates
  return min(pool, key=lambda c: abs(c - reference_bpm))


def track_windowed_tempo(
    onset_env: np.ndarray,
    sr: int,
    hop_length: int = 512,
    window_sec: float = 8.0,
    step_sec: float = 4.0,
    reference_bpm: float | None = None,
    smooth_octaves: bool = True,
) -> list[tuple[float, float, float]]:
  """Estimate BPM across sliding windows with optional half/double-tempo smoothing."""
  frame_rate = sr / hop_length
  total_frames = len(onset_env)
  total_duration = total_frames / frame_rate
  if total_duration <= 0 or total_frames == 0:
    return []

  win_frames = max(1, int(round(window_sec * frame_rate)))
  step_frames = max(1, int(round(step_sec * frame_rate)))
  raw_segments: list[tuple[float, float, float]] = []

  if total_frames <= win_frames:
    est = librosa.feature.tempo(onset_envelope=onset_env, sr=sr, hop_length=hop_length)
    bpm = float(np.asarray(est).reshape(-1)[0]) if np.size(est) > 0 else 120.0
    raw_segments = [(0.0, total_duration, max(20.0, bpm))]
  else:
    for start_f in range(0, total_frames, step_frames):
      end_f = min(total_frames, start_f + win_frames)
      if end_f - start_f < max(8, win_frames // 4):
        break
      slice_env = onset_env[start_f:end_f]
      est = librosa.feature.tempo(onset_envelope=slice_env, sr=sr, hop_length=hop_length)
      bpm = float(np.asarray(est).reshape(-1)[0]) if np.size(est) > 0 else 120.0
      raw_segments.append((start_f / frame_rate, end_f / frame_rate, max(20.0, bpm)))
      if end_f >= total_frames:
        break

  if not smooth_octaves or not raw_segments:
    return raw_segments

  smoothed: list[tuple[float, float, float]] = []
  anchor = reference_bpm if (reference_bpm is not None and reference_bpm > 0) else raw_segments[0][2]
  for start_s, end_s, raw_bpm in raw_segments:
    folded = _fold_tempo_to_reference(raw_bpm, anchor)
    # Blend anchor toward recent tempo with a 0.65/0.35 weight so real gradual drift still tracks
    anchor = 0.65 * anchor + 0.35 * folded
    smoothed.append((start_s, end_s, folded))

  return smoothed


def write_tempo_and_beats_csv(
    output_path: Path,
    tempo_history: list[tuple[float, float, float]],
    beat_times: np.ndarray,
    onset_times: np.ndarray,
    beats_per_bar: int = 4,
) -> Path:
  """Write windowed tempo segments and detected beat/downbeat/onset timestamps to CSV."""
  fieldnames = [
      "record_type",
      "start_sec",
      "end_sec",
      "bpm",
      "event_time_sec",
      "kind",
      "bar_index",
      "beat_in_bar",
  ]
  rows: list[dict[str, str]] = []

  for start_s, end_s, seg_bpm in tempo_history:
    rows.append({
        "record_type": "tempo_window",
        "start_sec": f"{start_s:.4f}",
        "end_sec": f"{end_s:.4f}",
        "bpm": f"{seg_bpm:.2f}",
        "event_time_sec": "",
        "kind": "",
        "bar_index": "",
        "beat_in_bar": "",
    })

  for idx, t_val in enumerate(np.asarray(beat_times, dtype=float)):
    bar_idx = (idx // beats_per_bar) + 1
    beat_in_bar = (idx % beats_per_bar) + 1
    kind = "downbeat" if idx % beats_per_bar == 0 else "beat"
    rows.append({
        "record_type": "beat",
        "start_sec": "",
        "end_sec": "",
        "bpm": "",
        "event_time_sec": f"{float(t_val):.4f}",
        "kind": kind,
        "bar_index": str(bar_idx),
        "beat_in_bar": str(beat_in_bar),
    })

  for t_val in np.asarray(onset_times, dtype=float):
    rows.append({
        "record_type": "onset",
        "start_sec": "",
        "end_sec": "",
        "bpm": "",
        "event_time_sec": f"{float(t_val):.4f}",
        "kind": "onset",
        "bar_index": "",
        "beat_in_bar": "",
    })

  with output_path.open("w", newline="", encoding="utf-8") as fh:
    writer = csv.DictWriter(fh, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)

  return output_path


def write_tempo_plot(
    output_path: Path,
    tempo_history: list[tuple[float, float, float]],
    global_tempo: float,
    beat_times: np.ndarray,
    onset_times: np.ndarray,
    beats_per_bar: int = 4,
    title: str = "Windowed Tempo & Beat Timeline",
) -> Path:
  """Render and save a matplotlib PNG visualizing windowed BPM and beat/onset markers."""
  fig, (ax_bpm, ax_events) = plt.subplots(
      2,
      1,
      figsize=(10, 5.5),
      sharex=True,
      gridspec_kw={"height_ratios": [3, 1]},
  )

  if tempo_history:
    mid_times = [(s + e) * 0.5 for s, e, _ in tempo_history]
    bpms = [b for _, _, b in tempo_history]
    ax_bpm.plot(mid_times, bpms, marker="o", linewidth=2, label="Windowed BPM")
    for s, e, b in tempo_history:
      ax_bpm.hlines(b, s, e, linestyles="dotted", alpha=0.6)

  if global_tempo > 0:
    ax_bpm.axhline(
        global_tempo,
        linestyle="--",
        linewidth=1.2,
        alpha=0.8,
        label=f"Global Tempo ({global_tempo:.1f} BPM)",
    )

  ax_bpm.set_ylabel("Tempo (BPM)")
  ax_bpm.set_title(title)
  ax_bpm.grid(True, linestyle=":", alpha=0.5)
  ax_bpm.legend(loc="best")

  beats_arr = np.asarray(beat_times, dtype=float)
  onsets_arr = np.asarray(onset_times, dtype=float)
  if len(beats_arr) > 0:
    downbeats = beats_arr[0::beats_per_bar]
    beat_mask = np.ones(len(beats_arr), dtype=bool)
    beat_mask[0::beats_per_bar] = False
    reg_beats = beats_arr[beat_mask]
    if len(reg_beats) > 0:
      ax_events.vlines(reg_beats, 0.0, 0.7, linewidth=1.0, alpha=0.75, label="Beat")
    if len(downbeats) > 0:
      ax_events.vlines(
          downbeats,
          0.0,
          1.0,
          linewidth=1.8,
          alpha=0.95,
          label=f"Downbeat (/{beats_per_bar})",
      )

  if len(onsets_arr) > 0:
    ax_events.scatter(
        onsets_arr,
        np.full_like(onsets_arr, 0.35),
        s=14,
        alpha=0.7,
        label="Onset",
    )

  ax_events.set_ylim(-0.1, 1.2)
  ax_events.set_yticks([])
  ax_events.set_xlabel("Time (seconds)")
  ax_events.grid(True, axis="x", linestyle=":", alpha=0.5)
  if len(beats_arr) > 0 or len(onsets_arr) > 0:
    ax_events.legend(loc="upper right", ncol=3, fontsize=8)

  fig.tight_layout()
  fig.savefig(str(output_path), dpi=150)
  plt.close(fig)
  return output_path


def extract_melodic_notes(
    y: np.ndarray,
    sr: int,
    boundary_times: np.ndarray,
    hop_length: int = 512,
    fmin: float = 65.41,
    fmax: float = 2093.0,
    min_note_sec: float = 0.08,
    transpose_semitones: int = 2,
) -> list[tuple[float, float, int, int]]:
  """Estimate pitch via librosa.yin, transpose by semitones, and quantize over boundaries."""
  if len(y) == 0:
    return []

  total_sec = len(y) / float(sr)
  f0 = librosa.yin(y=y, fmin=fmin, fmax=fmax, sr=sr, hop_length=hop_length)
  frame_times = librosa.frames_to_time(np.arange(len(f0)), sr=sr, hop_length=hop_length)
  rms = librosa.feature.rms(y=y, hop_length=hop_length)[0]
  rms_norm = rms / np.max(rms) if len(rms) > 0 and np.max(rms) > 0 else np.zeros_like(rms)

  valid_bounds = [0.0]
  for t_val in np.asarray(boundary_times, dtype=float):
    if 0.0 < t_val < total_sec and (t_val - valid_bounds[-1]) >= min_note_sec:
      valid_bounds.append(float(t_val))
  valid_bounds.append(total_sec)

  notes: list[tuple[float, float, int, int]] = []
  for idx in range(len(valid_bounds) - 1):
    t0 = valid_bounds[idx]
    t1 = valid_bounds[idx + 1]
    dur = t1 - t0
    if dur < min_note_sec:
      continue

    mask = (frame_times >= t0) & (frame_times < t1)
    if not np.any(mask):
      continue

    seg_f0 = f0[mask]
    voiced_f0 = seg_f0[(seg_f0 >= fmin) & (seg_f0 <= fmax)]
    if len(voiced_f0) == 0:
      continue

    med_hz = float(np.median(voiced_f0))
    midi_float = float(librosa.hz_to_midi(med_hz)) + float(transpose_semitones)
    midi_note = int(np.clip(np.round(midi_float), 0, 127))

    seg_rms = float(np.mean(rms_norm[mask])) if np.any(mask) else 0.5
    velocity = int(np.clip(round(45 + seg_rms * 80), 25, 127))
    notes.append((t0, t1, midi_note, velocity))

  return notes


def _encode_vlq(value: int) -> bytes:
  """Encode an integer as a MIDI variable-length quantity."""
  val = max(0, int(value))
  out = bytearray([val & 0x7F])
  val >>= 7
  while val > 0:
    out.append((val & 0x7F) | 0x80)
    val >>= 7
  out.reverse()
  return bytes(out)



def parse_time_signature(value: str) -> tuple[int, int]:
  """Parse a time signature such as '4/4' or '6/8'."""
  try:
    numerator_text, denominator_text = value.split("/", 1)
    numerator = int(numerator_text)
    denominator = int(denominator_text)
  except (AttributeError, ValueError):
    raise ValueError(f"Invalid time signature '{value}'. Use NUMERATOR/DENOMINATOR, e.g. 4/4.") from None

  if numerator < 1 or numerator > 255 or denominator < 1 or denominator > 128 or denominator & (denominator - 1):
    raise ValueError("Time signature numerator must be 1..255 and denominator must be a power of 2 (1..128).")
  return numerator, denominator


def parse_meter_changes(values: list[str] | None) -> list[tuple[int, int, int]]:
  """Parse repeated BAR=NUM/DEN changes, for example ['9=3/4', '17=7/8']."""
  changes: list[tuple[int, int, int]] = []
  seen_bars: set[int] = set()
  for value in values or []:
    try:
      bar_text, signature_text = value.split("=", 1)
      bar = int(bar_text)
    except (AttributeError, ValueError):
      raise ValueError(f"Invalid meter change '{value}'. Use BAR=NUMERATOR/DENOMINATOR, e.g. 9=3/4.") from None
    numerator, denominator = parse_time_signature(signature_text)
    if bar < 2:
      raise ValueError("Meter changes must start at bar 2 or later; use --time-signature for bar 1.")
    if bar in seen_bars:
      raise ValueError(f"More than one meter change was specified for bar {bar}.")
    seen_bars.add(bar)
    changes.append((bar, numerator, denominator))
  return sorted(changes)


def _meter_change_ticks(
    initial_signature: tuple[int, int],
    meter_changes: list[tuple[int, int, int]],
    ticks_per_beat: int,
) -> list[tuple[int, int, int]]:
  """Convert bar-numbered meter changes to MIDI ticks (quarter-note based)."""
  events: list[tuple[int, int, int]] = [(0, *initial_signature)]
  current_bar = 1
  current_tick = 0
  current_num, current_den = initial_signature

  for change_bar, new_num, new_den in sorted(meter_changes):
    bars_elapsed = change_bar - current_bar
    ticks_per_bar = current_num * ticks_per_beat * 4 // current_den
    current_tick += bars_elapsed * ticks_per_bar
    events.append((current_tick, new_num, new_den))
    current_bar = change_bar
    current_num, current_den = new_num, new_den

  return events


def write_midi_score(
    output_path: Path,
    click_events: list[tuple[float, str, int]],
    melodic_notes: list[tuple[float, float, int, int]],
    tempo_history: list[tuple[float, float, float]],
    export_style: str = "melody",
    fallback_bpm: float = 120.0,
    ticks_per_beat: int = 480,
    time_signature: tuple[int, int] = (4, 4),
    meter_changes: list[tuple[int, int, int]] | None = None,
) -> Path:
  """Write a Standard MIDI file (.mid) with tempo changes and melodic or click notes."""
  bpm = fallback_bpm if fallback_bpm > 0 else 120.0
  tempo_events: list[tuple[float, float]] = []
  if tempo_history:
    prev_bpm: float | None = None
    for start_s, _, seg_bpm in tempo_history:
      if prev_bpm is None or abs(seg_bpm - prev_bpm) >= 0.5:
        tempo_events.append((max(0.0, start_s), max(20.0, seg_bpm)))
        prev_bpm = seg_bpm
  if not tempo_events:
    tempo_events.append((0.0, bpm))

  def sec_to_tick(t_sec: float) -> int:
    t_clamped = max(0.0, t_sec)
    ticks = 0.0
    for idx, (seg_start, seg_bpm) in enumerate(tempo_events):
      if t_clamped <= seg_start:
        break
      next_start = tempo_events[idx + 1][0] if idx + 1 < len(tempo_events) else t_clamped
      active_sec = max(0.0, min(t_clamped, next_start) - seg_start)
      ticks += active_sec * (seg_bpm / 60.0) * ticks_per_beat
    return int(round(ticks))

  midi_msgs: list[tuple[int, int, bytes]] = []

  for t_sec, seg_bpm in tempo_events:
    mpqn = int(round(60_000_000.0 / max(20.0, seg_bpm)))
    tempo_bytes = bytes([
        0xFF,
        0x51,
        0x03,
        (mpqn >> 16) & 0xFF,
        (mpqn >> 8) & 0xFF,
        mpqn & 0xFF,
    ])
    midi_msgs.append((sec_to_tick(t_sec), 0, tempo_bytes))

  # MIDI time-signature meta event: numerator, log2(denominator), MIDI clocks,
  # and 32nd-notes-per-quarter. Ardour reads these when importing the tempo map.
  for tick, numerator, denominator in _meter_change_ticks(
      time_signature, meter_changes or [], ticks_per_beat
  ):
    denominator_power = int(np.log2(denominator))
    signature_bytes = bytes([0xFF, 0x58, 0x04, numerator, denominator_power, 24, 8])
    midi_msgs.append((tick, 0, signature_bytes))

  use_melody = export_style == "melody" and len(melodic_notes) > 0

  if use_melody:
    for t_start, t_end, midi_note, vel in melodic_notes:
      start_tick = sec_to_tick(t_start)
      end_tick = max(start_tick + max(30, ticks_per_beat // 8), sec_to_tick(t_end))
      vel_clamped = int(np.clip(vel, 1, 127))
      note_clamped = int(np.clip(midi_note, 0, 127))
      midi_msgs.append((start_tick, 1, bytes([0x90, note_clamped, vel_clamped])))
      midi_msgs.append((end_tick, 2, bytes([0x80, note_clamped, 0])))
  else:
    note_map = {"downbeat": 76, "beat": 77, "onset": 60}
    note_len_ticks = max(60, ticks_per_beat // 8)
    for t_sec, kind, vel in click_events:
      tick = sec_to_tick(t_sec)
      note = note_map.get(kind, 77)
      vel_clamped = int(np.clip(vel, 1, 127))
      midi_msgs.append((tick, 1, bytes([0x99, note, vel_clamped])))
      midi_msgs.append((tick + note_len_ticks, 2, bytes([0x89, note, 0])))

  midi_msgs.sort(key=lambda item: (item[0], item[1]))

  track_data = bytearray()
  last_tick = 0
  for tick, _, msg_bytes in midi_msgs:
    delta = max(0, tick - last_tick)
    track_data.extend(_encode_vlq(delta))
    track_data.extend(msg_bytes)
    last_tick = tick

  track_data.extend(b"\x00\xFF\x2F\x00")

  header_chunk = (
      b"MThd"
      + (6).to_bytes(4, "big")
      + (0).to_bytes(2, "big")
      + (1).to_bytes(2, "big")
      + ticks_per_beat.to_bytes(2, "big")
  )
  track_chunk = b"MTrk" + len(track_data).to_bytes(4, "big") + bytes(track_data)

  output_path.write_bytes(header_chunk + track_chunk)
  return output_path



def write_ardour_tempo_map(
    output_path: Path,
    tempo_history: list[tuple[float, float, float]],
    fallback_bpm: float = 120.0,
    time_signature: tuple[int, int] = (4, 4),
    meter_changes: list[tuple[int, int, int]] | None = None,
) -> Path:
  """Write a tempo-only MIDI file for importing tempo and meter into Ardour."""
  return write_midi_score(
      output_path=output_path,
      click_events=[],
      melodic_notes=[],
      tempo_history=tempo_history,
      export_style="clicks",
      fallback_bpm=fallback_bpm,
      time_signature=time_signature,
      meter_changes=meter_changes,
  )


def _bpm_at_time(t_sec: float, tempo_history: list[tuple[float, float, float]], fallback: float) -> float:
  """Return active BPM at `t_sec` from windowed tempo segments."""
  for start_s, end_s, seg_bpm in tempo_history:
    if start_s <= t_sec <= end_s:
      return seg_bpm
  if tempo_history:
    return tempo_history[-1][2]
  return fallback if fallback > 0 else 120.0


def _midi_to_musicxml_pitch(midi_note: int) -> tuple[str, int, int]:
  """Convert a MIDI note number (0..127) to (step, alter, octave)."""
  note_clamped = int(np.clip(midi_note, 0, 127))
  octave = (note_clamped // 12) - 1
  pc = note_clamped % 12
  name = NOTE_NAMES_SHARP[pc]
  if "#" in name:
    return name[0], 1, octave
  return name, 0, octave


def _duration_quarters_to_type(dur_q: float) -> str:
  """Map quarter-note duration to a standard MusicXML note type label."""
  if dur_q >= 3.5:
    return "whole"
  if dur_q >= 1.75:
    return "half"
  if dur_q >= 0.875:
    return "quarter"
  if dur_q >= 0.4375:
    return "eighth"
  if dur_q >= 0.21875:
    return "16th"
  return "32nd"


def write_musicxml_score(
    output_path: Path,
    click_events: list[tuple[float, str, int]],
    melodic_notes: list[tuple[float, float, int, int]],
    tempo_history: list[tuple[float, float, float]],
    beats_per_bar: int = 4,
    export_style: str = "melody",
    transpose_semitones: int = 2,
    fallback_bpm: float = 120.0,
) -> Path:
  """Write a MusicXML score-partwise file with estimated pitches or click markers."""
  use_melody = export_style == "melody" and len(melodic_notes) > 0

  score = Element("score-partwise", version="3.1")
  part_list = SubElement(score, "part-list")
  score_part = SubElement(part_list, "score-part", id="P1")
  part_name = SubElement(score_part, "part-name")
  if use_melody:
    part_name.text = (
        f"B-flat Clarinet (Written +{transpose_semitones} st)"
        if transpose_semitones == 2
        else f"Estimated Melody ({transpose_semitones:+d} st)"
    )
  else:
    part_name.text = "Click & Onset Grid"

  part = SubElement(score, "part", id="P1")
  divisions = 8
  beat_units = 4
  bar_duration_quarters = float(beats_per_bar)

  def time_to_quarters(t_sec: float) -> float:
    if t_sec <= 0.0:
      return 0.0
    if not tempo_history:
      return t_sec * ((fallback_bpm if fallback_bpm > 0 else 120.0) / 60.0)
    quarters = 0.0
    for start_s, end_s, seg_bpm in tempo_history:
      if t_sec <= start_s:
        break
      active_sec = max(0.0, min(t_sec, end_s) - start_s)
      quarters += active_sec * (max(20.0, seg_bpm) / 60.0)
    if t_sec > tempo_history[-1][1]:
      tail_sec = t_sec - tempo_history[-1][1]
      quarters += tail_sec * (max(20.0, tempo_history[-1][2]) / 60.0)
    return quarters

  items: list[tuple[float, float, int | None, str]] = []
  if use_melody:
    for t_start, t_end, midi_note, _ in melodic_notes:
      q0 = time_to_quarters(t_start)
      q1 = max(q0 + 0.125, time_to_quarters(t_end))
      items.append((q0, q1 - q0, midi_note, "melody"))
  else:
    for t_sec, kind, _ in click_events:
      q0 = time_to_quarters(t_sec)
      items.append((q0, 0.25, None, kind))

  items.sort(key=lambda x: x[0])

  max_q = max([q0 + dur_q for q0, dur_q, _, _ in items] + [bar_duration_quarters])
  num_measures = max(1, int(np.ceil(max_q / bar_duration_quarters)))

  last_bpm: float | None = None
  for m_idx in range(num_measures):
    measure = SubElement(part, "measure", number=str(m_idx + 1))
    m_start_q = m_idx * bar_duration_quarters
    m_end_q = m_start_q + bar_duration_quarters
    m_start_sec = m_idx * (60.0 / max(20.0, fallback_bpm))
    active_bpm = _bpm_at_time(m_start_sec, tempo_history, fallback_bpm)

    if m_idx == 0:
      attributes = SubElement(measure, "attributes")
      div_el = SubElement(attributes, "divisions")
      div_el.text = str(divisions)
      time_el = SubElement(attributes, "time")
      beats_el = SubElement(time_el, "beats")
      beats_el.text = str(beats_per_bar)
      beat_type_el = SubElement(time_el, "beat-type")
      beat_type_el.text = str(beat_units)
      if use_melody and transpose_semitones != 0:
        transpose_el = SubElement(attributes, "transpose")
        chromatic_el = SubElement(transpose_el, "chromatic")
        chromatic_el.text = str(-transpose_semitones)

    if last_bpm is None or abs(active_bpm - last_bpm) >= 0.5:
      direction = SubElement(measure, "direction", placement="above")
      direction_type = SubElement(direction, "direction-type")
      metronome = SubElement(direction_type, "metronome")
      beat_unit_el = SubElement(metronome, "beat-unit")
      beat_unit_el.text = "quarter"
      per_min_el = SubElement(metronome, "per-minute")
      per_min_el.text = f"{active_bpm:.1f}"
      SubElement(direction, "sound", tempo=f"{active_bpm:.2f}")
      last_bpm = active_bpm

    m_items = []
    for q0, dur_q, m_note, kind in items:
      q1 = q0 + dur_q
      if q1 <= m_start_q or q0 >= m_end_q:
        continue
      clipped_start = max(q0, m_start_q) - m_start_q
      clipped_end = min(q1, m_end_q) - m_start_q
      clipped_dur = max(0.125, clipped_end - clipped_start)
      m_items.append((clipped_start, clipped_dur, m_note, kind))

    m_items.sort(key=lambda x: x[0])

    cursor_q = 0.0
    step_q = 0.125

    for rel_q, dur_q, m_note, kind in m_items:
      snapped_q = round(rel_q / step_q) * step_q
      snapped_q = min(max(0.0, snapped_q), bar_duration_quarters - step_q)
      if snapped_q > cursor_q + 1e-6:
        rest_q = snapped_q - cursor_q
        rest_div = max(1, int(round(rest_q * divisions)))
        rest_note = SubElement(measure, "note")
        SubElement(rest_note, "rest")
        dur_el = SubElement(rest_note, "duration")
        dur_el.text = str(rest_div)
        cursor_q = snapped_q

      avail_q = max(step_q, bar_duration_quarters - cursor_q)
      snapped_dur_q = min(avail_q, max(step_q, round(dur_q / step_q) * step_q))
      dur_div = max(1, int(round(snapped_dur_q * divisions)))

      note_el = SubElement(measure, "note")
      pitch = SubElement(note_el, "pitch")
      step_el = SubElement(pitch, "step")
      oct_el = SubElement(pitch, "octave")

      if m_note is not None:
        step_str, alter_val, oct_val = _midi_to_musicxml_pitch(m_note)
        step_el.text = step_str
        if alter_val != 0:
          alter_el = SubElement(pitch, "alter")
          alter_el.text = str(alter_val)
        oct_el.text = str(oct_val)
      else:
        if kind == "downbeat":
          step_el.text, oct_el.text = "G", "5"
        elif kind == "beat":
          step_el.text, oct_el.text = "C", "5"
        else:
          step_el.text, oct_el.text = "E", "4"

      dur_el = SubElement(note_el, "duration")
      dur_el.text = str(dur_div)
      type_el = SubElement(note_el, "type")
      type_el.text = _duration_quarters_to_type(snapped_dur_q)
      cursor_q = min(bar_duration_quarters, cursor_q + snapped_dur_q)

    if cursor_q < bar_duration_quarters - 1e-6:
      rem_div = max(1, int(round((bar_duration_quarters - cursor_q) * divisions)))
      rest_note = SubElement(measure, "note")
      SubElement(rest_note, "rest")
      dur_el = SubElement(rest_note, "duration")
      dur_el.text = str(rem_div)

  xml_bytes = tostring(score, encoding="utf-8", xml_declaration=True)
  output_path.write_bytes(xml_bytes)
  return output_path


def build_click_track(
    input_path: Path,
    output_path: Path | None = None,
    sr: int | None = None,
    mode: str = "beats",
    beats_per_bar: int = 4,
    downbeat_freq: float = 1600.0,
    beat_freq: float = 1000.0,
    onset_freq: float = 750.0,
    max_size: int = 10,
    tempo_window: float = 8.0,
    tempo_hop: float = 4.0,
    smooth_octaves: bool = True,
    fmin: float = 65.41,
    fmax: float = 2093.0,
    transpose_semitones: int = 2,
    export_style: str = "melody",
    midi_path: Path | None = None,
    musicxml_path: Path | None = None,
    tempo_csv_path: Path | None = None,
    plot_tempo_path: Path | None = None,
    ardour_tempo_map_path: Path | None = None,
    time_signature: tuple[int, int] = (4, 4),
    meter_changes: list[tuple[int, int, int]] | None = None,
    play: bool = False,
) -> tuple[Path, float, list[tuple[float, float, float]], list[tuple[float, float, int, int]]]:
  """Detect beats/onsets, estimate pitch via librosa.yin, track tempo, and export files."""
  if not input_path.is_file():
    raise FileNotFoundError(f"Input audio file not found: {input_path}")
  if mode not in CLICK_MODES:
    raise ValueError(f"Unsupported click mode '{mode}'. Choose from: {', '.join(CLICK_MODES)}")
  if export_style not in EXPORT_STYLES:
    raise ValueError(
        f"Unsupported export style '{export_style}'. Choose from: {', '.join(EXPORT_STYLES)}"
    )
  if beats_per_bar < 1:
    raise ValueError("--beats-per-bar must be at least 1.")
  if tempo_window <= 0 or tempo_hop <= 0:
    raise ValueError("--tempo-window and --tempo-hop must be positive.")
  if fmin <= 0 or fmax <= fmin:
    raise ValueError("--fmin must be positive and less than --fmax.")

  if output_path is None:
    output_path = input_path.with_name(f"{input_path.stem}_{mode}_clicks.wav")

  hop_length = 512
  y, loaded_sr = librosa.load(str(input_path), sr=sr)
  onset_env = librosa.onset.onset_strength(
      y=y,
      sr=loaded_sr,
      hop_length=hop_length,
      max_size=max_size,
  )

  tempo_arr, beat_frames = librosa.beat.beat_track(
      y=y,
      sr=loaded_sr,
      onset_envelope=onset_env,
      hop_length=hop_length,
      units="frames",
  )
  tempo = float(np.asarray(tempo_arr).reshape(-1)[0]) if np.size(tempo_arr) > 0 else 120.0
  beat_times = librosa.frames_to_time(beat_frames, sr=loaded_sr, hop_length=hop_length)
  onset_times = librosa.onset.onset_detect(
      onset_envelope=onset_env,
      sr=loaded_sr,
      hop_length=hop_length,
      units="time",
  )
  tempo_history = track_windowed_tempo(
      onset_env=onset_env,
      sr=loaded_sr,
      hop_length=hop_length,
      window_sec=tempo_window,
      step_sec=tempo_hop,
      reference_bpm=tempo,
      smooth_octaves=smooth_octaves,
  )

  if tempo_csv_path is not None:
    write_tempo_and_beats_csv(
        output_path=tempo_csv_path,
        tempo_history=tempo_history,
        beat_times=beat_times,
        onset_times=onset_times,
        beats_per_bar=beats_per_bar,
    )

  if plot_tempo_path is not None:
    write_tempo_plot(
        output_path=plot_tempo_path,
        tempo_history=tempo_history,
        global_tempo=tempo,
        beat_times=beat_times,
        onset_times=onset_times,
        beats_per_bar=beats_per_bar,
        title=f"Tempo & Beat Timeline: {input_path.name}",
    )

  boundaries = onset_times if mode == "onsets" else beat_times
  melodic_notes = extract_melodic_notes(
      y=y,
      sr=loaded_sr,
      boundary_times=boundaries,
      hop_length=hop_length,
      fmin=fmin,
      fmax=fmax,
      transpose_semitones=transpose_semitones,
  )

  combined = np.zeros(len(y), dtype=np.float64)
  click_events: list[tuple[float, str, int]] = []

  if mode in ("beats", "both") and len(beat_times) > 0:
    downbeat_times = beat_times[0::beats_per_bar]
    beat_mask = np.ones(len(beat_times), dtype=bool)
    beat_mask[0::beats_per_bar] = False
    regular_beat_times = beat_times[beat_mask]

    for idx, t_val in enumerate(beat_times):
      if idx % beats_per_bar == 0:
        click_events.append((float(t_val), "downbeat", 115))
      else:
        click_events.append((float(t_val), "beat", 85))

    if len(downbeat_times) > 0:
      downbeat_clicks = librosa.clicks(
          times=downbeat_times,
          length=len(y),
          sr=loaded_sr,
          click_freq=downbeat_freq,
      )
      combined += downbeat_clicks * 1.15

    if len(regular_beat_times) > 0:
      regular_clicks = librosa.clicks(
          times=regular_beat_times,
          length=len(y),
          sr=loaded_sr,
          click_freq=beat_freq,
      )
      combined += regular_clicks

  if mode in ("onsets", "both") and len(onset_times) > 0:
    for t_val in onset_times:
      click_events.append((float(t_val), "onset", 70))

    onset_clicks = librosa.clicks(
        times=onset_times,
        length=len(y),
        sr=loaded_sr,
        click_freq=onset_freq,
    )
    combined += onset_clicks * (0.65 if mode == "both" else 1.0)

  click_events.sort(key=lambda item: item[0])

  if midi_path is not None:
    write_midi_score(
        output_path=midi_path,
        click_events=click_events,
        melodic_notes=melodic_notes,
        tempo_history=tempo_history,
        export_style=export_style,
        fallback_bpm=tempo,
        time_signature=time_signature,
        meter_changes=meter_changes,
    )

  if ardour_tempo_map_path is not None:
    write_ardour_tempo_map(
        output_path=ardour_tempo_map_path,
        tempo_history=tempo_history,
        fallback_bpm=tempo,
        time_signature=time_signature,
        meter_changes=meter_changes,
    )

  if musicxml_path is not None:
    write_musicxml_score(
        output_path=musicxml_path,
        click_events=click_events,
        melodic_notes=melodic_notes,
        tempo_history=tempo_history,
        beats_per_bar=beats_per_bar,
        export_style=export_style,
        transpose_semitones=transpose_semitones,
        fallback_bpm=tempo,
    )

  write(str(output_path), loaded_sr, normalize_to_int16(combined))

  if play:
    sd.play(normalize_to_int16(combined), samplerate=loaded_sr, blocking=True)

  return output_path, tempo, tempo_history, melodic_notes


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
  """Parse command-line options."""
  parser = argparse.ArgumentParser(
      prog="click-track",
      description="Generate click tracks, tones, noise, and MIDI/MusicXML/CSV/plot exports.",
  )
  parser.add_argument(
      "filename",
      nargs="?",
      type=Path,
      help="Path to input audio file (required unless using a tone or noise command).",
  )
  parser.add_argument(
      "-o",
      "--output",
      type=Path,
      default=None,
      help="Output WAV path (default: <input_stem>_<mode>_clicks.wav).",
  )
  parser.add_argument(
      "--midi",
      type=Path,
      default=None,
      help="Optional output path to export a Standard MIDI file (.mid).",
  )
  parser.add_argument(
      "--musicxml",
      type=Path,
      default=None,
      help="Optional output path to export a MusicXML score (.musicxml / .xml).",
  )
  parser.add_argument(
      "--tempo-csv",
      type=Path,
      default=None,
      help="Optional output CSV path for windowed BPM and beat/downbeat/onset timestamps.",
  )
  parser.add_argument(
      "--plot-tempo",
      type=Path,
      default=None,
      help="Optional output PNG path to plot windowed BPM and beat/onset events over time.",
  )
  parser.add_argument(
      "--ardour-tempo-map",
      type=Path,
      default=None,
      metavar="OUT.mid",
      help="Write a tempo-only MIDI map for Ardour (tempo and time-signature changes; no notes).",
  )
  parser.add_argument(
      "--time-signature",
      type=str,
      default="4/4",
      metavar="NUM/DEN",
      help="Initial meter at bar 1 for MIDI/Ardour exports (default: 4/4).",
  )
  parser.add_argument(
      "--meter-change",
      action="append",
      default=[],
      metavar="BAR=NUM/DEN",
      help="Add a time-signature change at a bar (repeatable), e.g. --meter-change 9=3/4 --meter-change 17=7/8.",
  )
  parser.add_argument(
      "--no-tempo-smooth",
      action="store_true",
      help="Disable half/double (0.5x/2x) tempo folding across windowed BPM estimates.",
  )
  parser.add_argument(
      "--transpose-semitones",
      type=int,
      default=2,
      help="Semitone shift applied to estimated melody notes (default: +2 for B-flat clarinet).",
  )
  parser.add_argument(
      "--export-style",
      choices=EXPORT_STYLES,
      default="melody",
      help="MIDI/MusicXML note content: melody (yin pitch-quantized) or clicks (default: melody).",
  )
  parser.add_argument(
      "--fmin",
      type=float,
      default=65.41,
      help="Minimum fundamental frequency in Hz for librosa.yin (default: 65.41 / C2).",
  )
  parser.add_argument(
      "--fmax",
      type=float,
      default=2093.0,
      help="Maximum fundamental frequency in Hz for librosa.yin (default: 2093.0 / C7).",
  )
  parser.add_argument(
      "--mode",
      choices=CLICK_MODES,
      default="beats",
      help="Click/segmentation mode: beats, onsets, or both (default: beats).",
  )
  parser.add_argument(
      "--beats-per-bar",
      type=int,
      default=4,
      help="Number of beats per bar for downbeat accenting (default: 4).",
  )
  parser.add_argument(
      "--downbeat-freq",
      type=float,
      default=1600.0,
      help="Downbeat (bar 1) click frequency in Hz (default: 1600.0).",
  )
  parser.add_argument(
      "--beat-freq",
      type=float,
      default=1000.0,
      help="Non-downbeat click frequency in Hz (default: 1000.0).",
  )
  parser.add_argument(
      "--onset-freq",
      type=float,
      default=750.0,
      help="Onset click frequency in Hz (default: 750.0).",
  )
  parser.add_argument(
      "--tempo-window",
      type=float,
      default=8.0,
      help="Window duration in seconds for tempo-change tracking (default: 8.0).",
  )
  parser.add_argument(
      "--tempo-hop",
      type=float,
      default=4.0,
      help="Step size in seconds between tempo-tracking windows (default: 4.0).",
  )
  parser.add_argument(
      "--sr",
      type=int,
      default=None,
      help="Target sample rate in Hz (default: librosa native/22050 Hz, or 44100 Hz for synthesis).",
  )
  parser.add_argument(
      "--max-size",
      type=int,
      default=10,
      help="Filter bank max_size passed to librosa.onset.onset_strength (default: 10).",
  )
  parser.add_argument(
      "--play",
      action="store_true",
      help="Play the generated click track after writing.",
  )
  parser.add_argument(
      "--play-tone",
      type=float,
      metavar="FREQ",
      default=None,
      help="Play a sine test tone at FREQ in Hz (e.g., 440, 261.63) and exit.",
  )
  parser.add_argument(
      "--tone-duration",
      type=float,
      default=2.0,
      help="Duration in seconds for --play-tone (default: 2.0).",
  )
  parser.add_argument(
      "--noise-type",
      choices=NOISE_TYPES,
      default="white",
      help="Noise color for --write-noise: white, pink, brown, blue, violet (default: white).",
  )
  parser.add_argument(
      "--noise-duration",
      type=float,
      default=2.0,
      help="Duration in seconds for --write-noise (default: 2.0).",
  )
  parser.add_argument(
      "--seed",
      type=int,
      default=None,
      help="Optional RNG seed for reproducible noise generation.",
  )
  parser.add_argument(
      "--write-noise",
      type=Path,
      metavar="OUT_WAV",
      help="Write a synthesized noise WAV file to OUT_WAV and exit.",
  )
  parser.add_argument(
      "--write-sine",
      type=Path,
      metavar="OUT_WAV",
      help="Write a 5-second 440 Hz sine WAV file to OUT_WAV and exit.",
  )
  return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
  """CLI entry point."""
  args = parse_args(argv)
  synth_sr = args.sr if args.sr is not None else 44100

  try:
    initial_time_signature = parse_time_signature(args.time_signature)
    meter_changes = parse_meter_changes(args.meter_change)
    if args.play_tone is not None:
      play_tone(
          frequency=args.play_tone,
          duration=args.tone_duration,
          samplerate=synth_sr,
      )
      return 0

    if args.write_noise is not None:
      out = write_noise_wav(
          output_path=args.write_noise,
          noise_type=args.noise_type,
          duration=args.noise_duration,
          samplerate=synth_sr,
          seed=args.seed,
      )
      print(f"Wrote {args.noise_type} noise WAV: {out}")
      return 0

    if args.write_sine is not None:
      out = write_sine_wav(output_path=args.write_sine, samplerate=synth_sr)
      print(f"Wrote sine WAV: {out}")
      return 0

    if args.filename is None:
      parse_args(["--help"])
      return 1

    out_path, tempo, tempo_history, melodic_notes = build_click_track(
        input_path=args.filename,
        output_path=args.output,
        sr=args.sr,
        mode=args.mode,
        beats_per_bar=args.beats_per_bar,
        downbeat_freq=args.downbeat_freq,
        beat_freq=args.beat_freq,
        onset_freq=args.onset_freq,
        max_size=args.max_size,
        tempo_window=args.tempo_window,
        tempo_hop=args.tempo_hop,
        smooth_octaves=not args.no_tempo_smooth,
        fmin=args.fmin,
        fmax=args.fmax,
        transpose_semitones=args.transpose_semitones,
        export_style=args.export_style,
        midi_path=args.midi,
        musicxml_path=args.musicxml,
        tempo_csv_path=args.tempo_csv,
        plot_tempo_path=args.plot_tempo,
        ardour_tempo_map_path=args.ardour_tempo_map,
        time_signature=initial_time_signature,
        meter_changes=meter_changes,
        play=args.play,
    )
    print(
        f"Global tempo: {tempo:.1f} BPM | Click accent: {args.beats_per_bar}/4 | "
        f"Export meter: {initial_time_signature[0]}/{initial_time_signature[1]} | "
        f"Transpose: {args.transpose_semitones:+d} st | "
        f"Estimated notes: {len(melodic_notes)} | Wrote: {out_path}"
    )
    if args.tempo_csv is not None:
      print(f"Wrote tempo & beat CSV: {args.tempo_csv}")
    if args.plot_tempo is not None:
      print(f"Wrote tempo plot PNG: {args.plot_tempo}")
    if args.midi is not None:
      print(f"Wrote MIDI ({args.export_style}): {args.midi}")
    if args.ardour_tempo_map is not None:
      print(f"Wrote Ardour tempo map (tempo + meter only): {args.ardour_tempo_map}")
    if args.musicxml is not None:
      print(f"Wrote MusicXML ({args.export_style}): {args.musicxml}")
    for start_s, end_s, seg_bpm in tempo_history:
      print(f"  [{start_s:6.2f}s - {end_s:6.2f}s] {seg_bpm:5.1f} BPM")
    return 0

  except (FileNotFoundError, ValueError) as exc:
    print(f"Error: {exc}", file=sys.stderr)
    return 2


if __name__ == "__main__":
  sys.exit(main())
