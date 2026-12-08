PYTHON ?= python3
PYTEST ?= pytest
BUILD_DIR ?= build/samples
DIST_DIR ?= dist
TIMESTAMP ?= $(shell date +%Y%m%d_%H%M%S)
DIST_ARCHIVE ?= $(DIST_DIR)/clicktrack_$(TIMESTAMP).tar.gz
DIST_FILES := clicktrack.py clicktrack_game.py clicktrack_lab.py clicktrack_editor.py clicktrack_app tests README.md requirements.txt Makefile

SAMPLE_TONE ?= $(BUILD_DIR)/sample_440hz.wav
SAMPLE_NOISE ?= $(BUILD_DIR)/sample_pink.wav
SAMPLE_CLICKS ?= $(BUILD_DIR)/sample_clicks.wav
SAMPLE_MIDI ?= $(BUILD_DIR)/sample_bb_clarinet.mid
SAMPLE_MUSICXML ?= $(BUILD_DIR)/sample_bb_clarinet.musicxml
SAMPLE_CSV ?= $(BUILD_DIR)/sample_tempo.csv
SAMPLE_PLOT ?= $(BUILD_DIR)/sample_tempo.png

.PHONY: help test samples game dist clean

help:
	@echo "Available targets:"
	@echo "  make test     - Run pytest unit test suite"
	@echo "  make samples  - Generate sample WAV, MIDI, MusicXML, CSV, and plot files in $(BUILD_DIR)"
	@echo "  make game     - Run clicktrack_game.py in --dry-run mode"
	@echo "  make dist     - Package core scripts, tests, README, and requirements into a timestamped .tar.gz"
	@echo "  make clean    - Remove generated sample, build, and archive directories"

test:
	$(PYTEST) -v

samples:
	mkdir -p $(BUILD_DIR)
	$(PYTHON) clicktrack.py --write-sine $(SAMPLE_TONE) --sr 22050
	$(PYTHON) clicktrack.py --write-noise $(SAMPLE_NOISE) --noise-type pink --noise-duration 2.0 --sr 22050 --seed 42
	$(PYTHON) clicktrack.py $(SAMPLE_TONE) \
		-o $(SAMPLE_CLICKS) \
		--mode both \
		--beats-per-bar 4 \
		--transpose-semitones 2 \
		--midi $(SAMPLE_MIDI) \
		--musicxml $(SAMPLE_MUSICXML) \
		--tempo-csv $(SAMPLE_CSV) \
		--plot-tempo $(SAMPLE_PLOT)

game:
	$(PYTHON) clicktrack_game.py --bpm 100 --sr 22050 --rounds 5 --dry-run

dist:
	mkdir -p $(DIST_DIR)
	tar -czf $(DIST_ARCHIVE) $(DIST_FILES)
	@echo "Created archive: $(DIST_ARCHIVE)"

clean:
	rm -rf $(BUILD_DIR) $(DIST_DIR) build .pytest_cache __pycache__
