#!/usr/bin/env python3
"""Interactive CLI rhythm & tempo game teaching click-track concepts with audio samples."""

from __future__ import annotations

import argparse
import sys
import time

import numpy as np
import sounddevice as sd

try:
  import librosa
except ImportError:
  librosa = None

try:
  import click_track as ct
except ImportError:
  ct = None


def _render_click_buffer(
    times_sec: list[float] | np.ndarray,
    duration_sec: float,
    sr: int = 44100,
    freq: float = 1000.0,
    click_ms: float = 25.0,
    amp: float = 0.45,
) -> np.ndarray:
  """Synthesize crisp short click impulses at `times_sec` without external dependencies."""
  n_samples = max(1, int(round(duration_sec * sr)))
  buf = np.zeros(n_samples, dtype=np.float64)
  click_len = max(1, int(round((click_ms / 1000.0) * sr)))
  env = np.hanning(click_len * 2)[:click_len] if click_len > 1 else np.ones(1)

  for t_val in times_sec:
    if t_val < 0 or t_val >= duration_sec:
      continue
    idx = int(round(t_val * sr))
    end = min(n_samples, idx + click_len)
    seg_len = end - idx
    if seg_len > 0:
      tone = np.sin(2.0 * np.pi * freq * np.arange(seg_len, dtype=np.float64) / sr)
      buf[idx:end] += amp * tone * env[:seg_len]

  return buf


def _tone_buffer(
    freq: float,
    duration_sec: float = 0.6,
    sr: int = 44100,
    amp: float = 0.35,
) -> np.ndarray:
  """Generate a short smooth sine tone for pitch/transposition rounds."""
  n_samples = max(1, int(round(duration_sec * sr)))
  t = np.arange(n_samples, dtype=np.float64) / sr
  fade = min(n_samples // 8, int(0.015 * sr))
  env = np.ones(n_samples, dtype=np.float64)
  if fade > 0:
    ramp = np.linspace(0.0, 1.0, fade)
    env[:fade] = ramp
    env[-fade:] = ramp[::-1]
  return amp * env * np.sin(2.0 * np.pi * freq * t)


def play_samples(samples: np.ndarray, sr: int = 44100, dry_run: bool = False) -> None:
  """Play a 1-D float audio buffer through sounddevice (or skip in dry-run mode)."""
  if dry_run:
    return
  peak = float(np.max(np.abs(samples))) if samples.size > 0 else 0.0
  scaled = (samples / peak) * 0.8 if peak > 1.0 else samples
  sd.play(np.clip(scaled, -1.0, 1.0).astype(np.float32), samplerate=sr, blocking=True)


def build_meter_sample(
    bpm: float = 100.0,
    beats_per_bar: int = 4,
    bars: int = 2,
    downbeat_freq: float = 1600.0,
    beat_freq: float = 1000.0,
    sr: int = 44100,
) -> tuple[np.ndarray, list[float]]:
  """Create a bar-accented click sample and return `(audio, beat_times_sec)`."""
  beat_sec = 60.0 / max(20.0, bpm)
  total_beats = beats_per_bar * bars
  beat_times = [i * beat_sec for i in range(total_beats)]
  duration = total_beats * beat_sec + 0.15

  downbeats = [beat_times[i] for i in range(0, total_beats, beats_per_bar)]
  reg_beats = [beat_times[i] for i in range(total_beats) if i % beats_per_bar != 0]

  buf = np.zeros(max(1, int(round(duration * sr))), dtype=np.float64)
  buf += _render_click_buffer(downbeats, duration, sr=sr, freq=downbeat_freq, amp=0.55)
  buf += _render_click_buffer(reg_beats, duration, sr=sr, freq=beat_freq, amp=0.38)
  return buf, beat_times


def build_sample_audio_and_grids(
    bpm: float = 100.0,
    bars: int = 2,
    sr: int = 44100,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
  """Build a sample rhythmic clip plus beat-click and onset-click buffers.

  Includes steady quarter-note beats plus extra eighth-note attacks so onset clicks
  occur more frequently than beat clicks.
  """
  beat_sec = 60.0 / max(20.0, bpm)
  eighth_sec = beat_sec * 0.5
  total_beats = bars * 4
  duration = total_beats * beat_sec + 0.2

  beat_times = np.array([i * beat_sec for i in range(total_beats)], dtype=np.float64)
  # Add eighth-note subdivisions on beats 1 and 3 of each bar for distinct note onsets
  extra_onsets = []
  for bar_idx in range(bars):
    bar_start = bar_idx * 4 * beat_sec
    extra_onsets.append(bar_start + eighth_sec)
    extra_onsets.append(bar_start + 2.0 * beat_sec + eighth_sec)
  onset_times = np.sort(np.concatenate([beat_times, np.array(extra_onsets, dtype=np.float64)]))

  # Synthesize a sample audio clip with sharp note attacks at `onset_times`
  n_samples = max(1, int(round(duration * sr)))
  sample_audio = np.zeros(n_samples, dtype=np.float64)
  pitches = [293.66, 329.63, 369.99, 440.0, 392.0, 329.63]
  attack_len = max(1, int(0.012 * sr))
  note_len = max(1, int(0.18 * sr))
  for idx, t_on in enumerate(onset_times):
    start_i = int(round(t_on * sr))
    if start_i >= n_samples:
      continue
    end_i = min(n_samples, start_i + note_len)
    seg_n = end_i - start_i
    freq = pitches[idx % len(pitches)]
    t_seg = np.arange(seg_n, dtype=np.float64) / sr
    env = np.exp(-8.0 * t_seg)
    fast_att = min(seg_n, attack_len)
    env[:fast_att] *= np.linspace(0.0, 1.0, fast_att)
    sample_audio[start_i:end_i] += 0.4 * env * np.sin(2.0 * np.pi * freq * t_seg)

  if librosa is not None:
    beat_clicks = librosa.clicks(times=beat_times, length=n_samples, sr=sr, click_freq=1100.0)
    onset_clicks = librosa.clicks(times=onset_times, length=n_samples, sr=sr, click_freq=750.0)
  else:
    beat_clicks = _render_click_buffer(beat_times, duration, sr=sr, freq=1100.0, amp=0.5)
    onset_clicks = _render_click_buffer(onset_times, duration, sr=sr, freq=750.0, amp=0.5)

  return sample_audio, beat_clicks, onset_clicks, duration


def run_meter_lesson(bpm: float, sr: int, dry_run: bool = False) -> int:
  """Lesson 1: Identify 4/4 vs. 3/4 downbeat accenting from a played sample."""
  target_meter = int(np.random.default_rng().choice([3, 4]))
  print(f"\n--- Lesson 1: Downbeat & Meter ({bpm:.0f} BPM) ---")
  print("Listen for the higher-pitched downbeat on beat 1 of each bar.")
  sample, _ = build_meter_sample(bpm=bpm, beats_per_bar=target_meter, bars=2, sr=sr)
  play_samples(sample, sr=sr, dry_run=dry_run)

  if dry_run:
    print(f"[dry-run] Target meter was {target_meter}/4.")
    return 1

  while True:
    guess = input("How many beats per bar did you hear? (3 or 4, or 'r' to replay): ").strip().lower()
    if guess == "r":
      play_samples(sample, sr=sr, dry_run=dry_run)
      continue
    if guess in ("3", "4"):
      if int(guess) == target_meter:
        print(f"Correct! That was {target_meter}/4 (downbeat every {target_meter} beats).")
        return 1
      print(f"Not quite—that sample had {target_meter} beats per bar.")
      return 0
    print("Please enter 3, 4, or 'r'.")


def run_tempo_folding_lesson(bpm: float, sr: int, dry_run: bool = False) -> int:
  """Lesson 2: Spot half-time (0.5x) or double-time (2.0x) BPM estimates."""
  rng = np.random.default_rng()
  factor = float(rng.choice([0.5, 2.0]))
  reported_bpm = bpm * factor
  print(f"\n--- Lesson 2: Half/Double Tempo Folding ---")
  print("A tempo tracker can misread pulse divisions by 0.5x (half-time) or 2.0x (double-time).")
  print(f"True pulse: {bpm:.0f} BPM | Tracker reported: {reported_bpm:.0f} BPM")
  sample, _ = build_meter_sample(bpm=bpm, beats_per_bar=4, bars=2, sr=sr)
  play_samples(sample, sr=sr, dry_run=dry_run)

  if dry_run:
    print(f"[dry-run] Reported {reported_bpm:.0f} BPM vs true {bpm:.0f} BPM.")
    return 1

  expected = "half" if factor == 0.5 else "double"
  while True:
    ans = input(
        "Is the reported BPM 'half' (0.5x), 'double' (2.0x), or 'r' to replay? "
    ).strip().lower()
    if ans == "r":
      play_samples(sample, sr=sr, dry_run=dry_run)
      continue
    if ans in ("half", "double"):
      if ans == expected:
        print(
            f"Spot on! Folding {reported_bpm:.0f} BPM back toward {bpm:.0f} BPM "
            f"prevents {ans}-time click jumps."
        )
        return 1
      print(f"That tracker reading was {expected}-time ({reported_bpm:.0f} vs {bpm:.0f} BPM).")
      return 0
    print("Type 'half', 'double', or 'r'.")


def run_tap_along_lesson(bpm: float, sr: int, dry_run: bool = False) -> int:
  """Lesson 3: Tap Enter along with a 4-beat click track and measure timing error."""
  print(f"\n--- Lesson 3: Live Click-Track Timing Check ({bpm:.0f} BPM) ---")
  print("Listen to 4 quarter-note clicks, then press Enter on each beat 1..4.")
  sample, _ = build_meter_sample(bpm=bpm, beats_per_bar=4, bars=1, sr=sr)
  play_samples(sample, sr=sr, dry_run=dry_run)

  if dry_run:
    print("[dry-run] Skipped interactive keypress timing.")
    return 1

  input("Press Enter when ready to start the 4-beat count-in...")
  beat_sec = 60.0 / bpm
  guide, _ = build_meter_sample(bpm=bpm, beats_per_bar=4, bars=1, sr=sr)
  t0 = time.monotonic()
  play_samples(guide, sr=sr, dry_run=dry_run)
  taps: list[float] = []
  print("Tap Enter 4 times (one per beat):")
  for beat_num in range(1, 5):
    input(f"  Beat {beat_num}...")
    taps.append(time.monotonic() - t0)

  expected_times = [i * beat_sec for i in range(4)]
  errors_ms = [abs(taps[i] - expected_times[i]) * 1000.0 for i in range(4)]
  avg_err = float(np.mean(errors_ms))
  print(f"Average timing offset: {avg_err:.1f} ms")
  if avg_err <= 160.0:
    print("Great lock with the click grid!")
    return 1
  print("Tip: listen for the higher downbeat and align your attack right on the click transient.")
  return 0


def run_clarinet_transposition_lesson(sr: int, dry_run: bool = False) -> int:
  """Lesson 4: Hear concert pitch vs. written B-flat clarinet (+2 semitones)."""
  concert_hz = 261.63
  written_hz = concert_hz * (2.0 ** (2.0 / 12.0))
  print("\n--- Lesson 4: B-flat Clarinet Transposition (+2 Semitones) ---")
  print("Concert pitch is a major second (2 semitones) lower than written B-flat clarinet pitch.")
  print("Playing SOUNDING (concert) pitch first, then WRITTEN (+2 semitones) pitch...")

  pair = np.concatenate([
      _tone_buffer(concert_hz, duration_sec=0.55, sr=sr),
      np.zeros(int(0.15 * sr), dtype=np.float64),
      _tone_buffer(written_hz, duration_sec=0.55, sr=sr),
  ])
  play_samples(pair, sr=sr, dry_run=dry_run)

  if dry_run:
    print("[dry-run] Concert -> Written B-flat is +2 semitones.")
    return 1

  while True:
    ans = input(
        "How many semitones higher was the second tone? (2, 0, or 'r' to replay): "
    ).strip().lower()
    if ans == "r":
      play_samples(pair, sr=sr, dry_run=dry_run)
      continue
    if ans in ("2", "0"):
      if ans == "2":
        print("Correct! Written B-flat clarinet is +2 semitones above concert pitch.")
        return 1
      print("The second tone was +2 semitones higher (written B-flat pitch).")
      return 0
    print("Enter '2', '0', or 'r'.")


def run_onset_vs_beat_lesson(bpm: float, sr: int, dry_run: bool = False) -> int:
  """Lesson 5: Compare beat clicks vs. onset clicks on a sample rhythmic audio clip."""
  sample_audio, beat_clicks, onset_clicks, _ = build_sample_audio_and_grids(
      bpm=bpm, bars=2, sr=sr
  )
  gap = np.zeros(int(0.25 * sr), dtype=np.float64)

  print(f"\n--- Lesson 5: Onset Clicks vs. Beat Clicks ({bpm:.0f} BPM) ---")
  print("1) Sample melody + BEAT clicks (steady quarter-note grid)")
  print("2) Sample melody + ONSET clicks (fires on extra note attacks too)")
  play_samples(np.concatenate([sample_audio + beat_clicks, gap, sample_audio + onset_clicks]), sr=sr, dry_run=dry_run)

  if dry_run:
    print("[dry-run] Played beat clicks then onset clicks over sample audio.")
    return 1

  while True:
    choice = input(
        "Which click track hit extra eighth-note attacks? ('onsets', 'beats', or 'r' to replay): "
    ).strip().lower()
    if choice == "r":
      play_samples(
          np.concatenate([sample_audio + beat_clicks, gap, sample_audio + onset_clicks]),
          sr=sr,
          dry_run=dry_run,
      )
      continue
    if choice in ("onsets", "beats"):
      if choice == "onsets":
        print("Correct! Onset clicks follow note attacks (`--mode onsets`), while beat clicks mark the meter grid (`--mode beats`).")
        return 1
      print("Beat clicks stay on the steady beat grid; onset clicks trigger on every detected note attack.")
      return 0
    print("Type 'onsets', 'beats', or 'r'.")


def run_game(
    bpm: float = 100.0,
    sr: int = 44100,
    rounds: int = 5,
    dry_run: bool = False,
) -> int:
  """Run an interactive multi-round click-track learning session."""
  score = 0
  lessons = [
      lambda: run_meter_lesson(bpm=bpm, sr=sr, dry_run=dry_run),
      lambda: run_tempo_folding_lesson(bpm=bpm, sr=sr, dry_run=dry_run),
      lambda: run_tap_along_lesson(bpm=bpm, sr=sr, dry_run=dry_run),
      lambda: run_clarinet_transposition_lesson(sr=sr, dry_run=dry_run),
      lambda: run_onset_vs_beat_lesson(bpm=bpm, sr=sr, dry_run=dry_run),
  ]

  total = min(max(1, rounds), len(lessons))
  print(f"=== ClickTrack Trainer ({total} rounds @ {bpm:.0f} BPM) ===")
  if ct is not None:
    print("Connected to click_track module utilities.")

  for idx in range(total):
    print(f"\n[Round {idx + 1}/{total}]")
    score += lessons[idx]()

  print(f"\nSession complete! Score: {score}/{total}")
  return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
  """Parse command-line options for the click-track game."""
  parser = argparse.ArgumentParser(
      prog="clicktrack-game",
      description="Interactive rhythm, tempo-folding, onset/beat, and transposition trainer.",
  )
  parser.add_argument(
      "--bpm",
      type=float,
      default=100.0,
      help="Base tempo in BPM for click samples (default: 100.0).",
  )
  parser.add_argument(
      "--sr",
      type=int,
      default=44100,
      help="Audio sample rate in Hz (default: 44100).",
  )
  parser.add_argument(
      "--rounds",
      type=int,
      default=5,
      help="Number of training rounds to play, 1..5 (default: 5).",
  )
  parser.add_argument(
      "--dry-run",
      action="store_true",
      help="Run without audio playback or interactive prompts (useful for CI/testing).",
  )
  return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
  """CLI entry point."""
  args = parse_args(argv)
  try:
    if args.bpm <= 0:
      raise ValueError("--bpm must be positive.")
    return run_game(bpm=args.bpm, sr=args.sr, rounds=args.rounds, dry_run=args.dry_run)
  except ValueError as exc:
    print(f"Error: {exc}", file=sys.stderr)
    return 2


if __name__ == "__main__":
  sys.exit(main())
