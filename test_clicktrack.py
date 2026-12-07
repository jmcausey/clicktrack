"""Unit tests for click_track.py covering CLI flags, exports, and tempo smoothing."""

from __future__ import annotations

import csv
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
from scipy.io.wavfile import write
import pytest

import click_track as ct


@pytest.fixture()
def sample_melody_wav(tmp_path: Path) -> Path:
  """Generate a deterministic 4-second synthetic pulse/tone WAV for end-to-end tests."""
  sr = 22050
  duration = 4.0
  t = np.linspace(0.0, duration, int(sr * duration), endpoint=False)
  # 2 Hz pulse (120 BPM quarter-note feel) switching between A3 (220 Hz) and C#4 (277.18 Hz)
  pulse = 0.5 * (1.0 + np.sin(2.0 * np.pi * 2.0 * t - np.pi / 2.0))
  freq = np.where((t % 1.0) < 0.5, 220.0, 277.18)
  phase = 2.0 * np.pi * np.cumsum(freq) / sr
  signal = 0.6 * (0.3 + 0.7 * pulse) * np.sin(phase)
  wav_path = tmp_path / "test_melody.wav"
  write(str(wav_path), sr, ct.normalize_to_int16(signal))
  return wav_path


def test_fold_tempo_to_reference_half_and_double() -> None:
  """Half-time (0.5x) and double-time (2.0x) estimates fold toward the reference BPM."""
  assert ct._fold_tempo_to_reference(60.0, 120.0) == pytest.approx(120.0)
  assert ct._fold_tempo_to_reference(240.0, 120.0) == pytest.approx(120.0)
  assert ct._fold_tempo_to_reference(122.0, 120.0) == pytest.approx(122.0)


def test_track_windowed_tempo_smoothing_suppresses_octave_jumps() -> None:
  """Windowed tempo smoothing keeps half/double-time jumps aligned with anchor BPM."""
  sr = 22050
  hop = 512
  # 16 seconds of onset envelope (~690 frames)
  onset_env = np.ones(690, dtype=np.float64)
  raw_bpms = iter([120.0, 60.0, 240.0, 124.0])

  def fake_tempo(*_args, **_kwargs):
    return np.array([next(raw_bpms, 120.0)])

  orig_tempo = ct.librosa.feature.tempo
  ct.librosa.feature.tempo = fake_tempo
  try:
    smoothed = ct.track_windowed_tempo(
        onset_env=onset_env,
        sr=sr,
        hop_length=hop,
        window_sec=4.0,
        step_sec=4.0,
        reference_bpm=120.0,
        smooth_octaves=True,
    )
  finally:
    ct.librosa.feature.tempo = orig_tempo

  bpms = [b for _, _, b in smoothed]
  assert bpms == pytest.approx([120.0, 120.0, 120.0, 124.0])


def test_cli_help_and_missing_file_exit_codes(capsys: pytest.CaptureFixture[str]) -> None:
  """CLI returns non-zero cleanly when no input is given or file does not exist."""
  with pytest.raises(SystemExit) as help_exc:
    ct.main(["--help"])
  assert help_exc.value.code == 0
  stdout = capsys.readouterr().out
  assert "--transpose-semitones" in stdout
  assert "--tempo-csv" in stdout
  assert "--plot-tempo" in stdout

  rc_missing = ct.main(["/nonexistent/path/missing_audio.wav"])
  stderr = capsys.readouterr().err
  assert rc_missing == 2
  assert "not found" in stderr.lower()


def test_cli_noise_and_sine_generation(tmp_path: Path) -> None:
  """Noise synthesis modes and sine WAV export write valid non-empty WAV files."""
  for noise_mode in ("white", "pink", "brown", "blue", "violet"):
    out_noise = tmp_path / f"{noise_mode}.wav"
    rc = ct.main([
        "--write-noise",
        str(out_noise),
        "--noise-type",
        noise_mode,
        "--noise-duration",
        "0.25",
        "--sr",
        "16000",
        "--seed",
        "7",
    ])
    assert rc == 0
    assert out_noise.is_file() and out_noise.stat().st_size > 44

  out_sine = tmp_path / "tone.wav"
  rc_sine = ct.main(["--write-sine", str(out_sine), "--sr", "16000"])
  assert rc_sine == 0
  assert out_sine.is_file() and out_sine.stat().st_size > 44


def test_end_to_end_midi_musicxml_csv_and_plot(
    sample_melody_wav: Path,
    tmp_path: Path,
) -> None:
  """Full pipeline writes WAV, MIDI header/track, MusicXML with transposition, CSV, and PNG."""
  out_wav = tmp_path / "clicks.wav"
  out_mid = tmp_path / "melody_bb.mid"
  out_xml = tmp_path / "melody_bb.musicxml"
  out_csv = tmp_path / "tempo.csv"
  out_png = tmp_path / "tempo.png"

  rc = ct.main([
      str(sample_melody_wav),
      "-o",
      str(out_wav),
      "--mode",
      "both",
      "--beats-per-bar",
      "4",
      "--transpose-semitones",
      "2",
      "--midi",
      str(out_mid),
      "--musicxml",
      str(out_xml),
      "--tempo-csv",
      str(out_csv),
      "--plot-tempo",
      str(out_png),
  ])
  assert rc == 0

  # WAV
  assert out_wav.is_file() and out_wav.stat().st_size > 44

  # Standard MIDI binary structure (MThd + MTrk)
  midi_bytes = out_mid.read_bytes()
  assert midi_bytes.startswith(b"MThd")
  assert b"MTrk" in midi_bytes

  # MusicXML structure + B-flat clarinet transposition (-2 chromatic sounding offset)
  xml_root = ElementTree.fromstring(out_xml.read_bytes())
  assert xml_root.tag == "score-partwise"
  chromatic_els = xml_root.findall(".//attributes/transpose/chromatic")
  assert len(chromatic_els) == 1
  assert chromatic_els[0].text == "-2"
  notes = xml_root.findall(".//measure/note")
  assert len(notes) > 0

  # CSV rows
  with out_csv.open("r", encoding="utf-8") as fh:
    rows = list(csv.DictReader(fh))
  assert len(rows) > 0
  assert any(r["record_type"] == "tempo_window" for r in rows)

  # Plot PNG
  assert out_png.is_file() and out_png.stat().st_size > 100
