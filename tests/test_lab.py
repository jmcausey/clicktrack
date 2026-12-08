from pathlib import Path

import pytest

from clicktrack_lab import Note, Pattern, generate_pattern, load_pattern, transform, write_midi


def test_pattern_round_trip(tmp_path):
    p = generate_pattern(seed=123, bars=3, meter=(7, 8))
    target = tmp_path / "test.ctpattern"
    p.save(target)
    loaded = Pattern.load(target)
    assert loaded.bpm == p.bpm
    assert loaded.numerator == 7 and loaded.denominator == 8
    assert [n.__dict__ for n in loaded.notes] == [n.__dict__ for n in p.notes]


def test_seed_is_reproducible():
    a = generate_pattern(seed=42)
    b = generate_pattern(seed=42)
    assert [n.__dict__ for n in a.notes] == [n.__dict__ for n in b.notes]


def test_transforms_do_not_mutate_source():
    p = Pattern(notes=[Note(0.51, 0.25, 60, 90)])
    q = transform(p, "quantize", grid=0.5)
    assert p.notes[0].start == 0.51
    assert q.notes[0].start == 0.5


def test_transpose_and_reverse():
    p = Pattern(bars=1, notes=[Note(0, 0.5, 60, 90), Note(1, 0.25, 64, 80)])
    t = transform(p, "transpose", amount=12)
    assert [n.pitch for n in t.notes] == [72, 76]
    r = transform(p, "reverse")
    assert sorted(n.start for n in r.notes) == [2.75, 3.5]


def test_midi_is_valid_smf_header(tmp_path):
    p = generate_pattern(seed=3)
    out = tmp_path / "pattern.mid"
    write_midi(p, out)
    data = out.read_bytes()
    assert data[:4] == b"MThd"
    assert int.from_bytes(data[4:8], "big") == 6
    assert int.from_bytes(data[8:10], "big") == 1
    assert data.count(b"MTrk") == 2


def test_invalid_grid_rejected():
    with pytest.raises(ValueError):
        transform(Pattern(), "quantize", grid=0)


def test_midi_import_round_trip(tmp_path):
    p = Pattern(bpm=123, numerator=3, denominator=4, bars=2,
                notes=[Note(0.0, 0.5, 60, 100, 0), Note(2.0, 0.25, 64, 80, 0)])
    midi = tmp_path / "roundtrip.mid"
    write_midi(p, midi)
    loaded = load_pattern(midi)
    assert loaded.bpm == pytest.approx(123, abs=0.01)
    assert (loaded.numerator, loaded.denominator) == (3, 4)
    assert len(loaded.notes) == 2
    assert loaded.notes[1].pitch == 64
    assert loaded.notes[0].channel == 0


def test_multitrack_midi_export(tmp_path):
    import struct
    from clicktrack_lab import Note, Pattern, write_midi
    p = Pattern(name="Tracks", bpm=120, numerator=4, denominator=4, bars=1,
                notes=[Note(0, .5, 36, 100, 9), Note(1, .5, 60, 90, 0), Note(2, .5, 48, 85, 1)])
    out = tmp_path / "tracks.mid"
    write_midi(p, out)
    data = out.read_bytes()
    assert data[:4] == b"MThd"
    fmt, track_count, ppq = struct.unpack(">HHH", data[8:14])
    assert fmt == 1
    assert track_count == 4  # conductor + channels 0, 1, and 9
    assert ppq == 480
    assert data.count(b"MTrk") == 4
