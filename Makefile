PYTHON ?= python3
PIP ?= $(PYTHON) -m pip
BUILD_DIR ?= build/samples
ZSH_COMPLETION_DIR ?= $(HOME)/.zsh/completions

.PHONY: help install install-gui install-zsh-completions test samples game clean

help:
	@echo "make install      Install ClickTrack and test dependencies"
	@echo "make install-gui  Install the optional PySide6 piano-roll editor"
	@echo "make install-zsh-completions  Install Zsh command completions"
	@echo "make test         Run the test suite"
	@echo "make samples      Generate example audio and MIDI outputs"
	@echo "make game         Run the rhythm trainer in dry-run mode"
	@echo "make clean        Remove generated build and test artifacts"

install:
	$(PIP) install -e ".[dev]"

install-gui:
	$(PIP) install -e ".[gui]"

install-zsh-completions:
	@command -v zsh >/dev/null || { echo "zsh is required to install completions" >&2; exit 1; }
	@mkdir -p "$(ZSH_COMPLETION_DIR)"
	@install -m 0644 completions/_clicktrack "$(ZSH_COMPLETION_DIR)/_clicktrack"
	@echo "Installed _clicktrack to $(ZSH_COMPLETION_DIR)"
	@echo "Ensure this directory is in your zsh fpath before compinit."

test:
	$(PYTHON) -m pytest -v

samples:
	mkdir -p $(BUILD_DIR)
	clicktrack audio --write-sine $(BUILD_DIR)/sample_440hz.wav --sr 22050
	clicktrack audio --write-noise $(BUILD_DIR)/sample_pink.wav --noise-type pink --noise-duration 2 --sr 22050 --seed 42
	clicktrack audio $(BUILD_DIR)/sample_440hz.wav --mode both --midi $(BUILD_DIR)/sample.mid --musicxml $(BUILD_DIR)/sample.musicxml

game:
	clicktrack game --bpm 100 --sr 22050 --rounds 5 --dry-run

clean:
	rm -rf $(BUILD_DIR) build .pytest_cache __pycache__ clicktrack.egg-info
