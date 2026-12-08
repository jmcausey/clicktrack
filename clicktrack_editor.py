#!/usr/bin/env python3
"""Qt piano-roll editor for clicktrack .ctpattern projects.

Optional dependency: PySide6.  Editing is deliberately kept separate from the
pattern/MIDI model in clicktrack_lab.py.
"""
from __future__ import annotations

import copy
import sys
import time
from pathlib import Path

from PySide6.QtCore import Qt, QRectF, Signal
from PySide6.QtGui import QAction, QColor, QFont, QPainter, QPen, QKeySequence
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog,
    QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPushButton, QSlider,
    QVBoxLayout, QWidget)

from clicktrack_lab import Note, Pattern, load_pattern, render_wav, write_midi

DRUM_NAMES = {35:"Acoustic Bass Drum",36:"Kick",37:"Side Stick",38:"Snare",39:"Clap",40:"Electric Snare",
              41:"Low Floor Tom",42:"Closed Hat",43:"High Floor Tom",44:"Pedal Hat",45:"Low Tom",
              46:"Open Hat",47:"Mid Tom",48:"High Tom",49:"Crash",50:"High Tom",51:"Ride"}

class PianoRoll(QWidget):
    changed = Signal()
    LEFT, TOP, BOTTOM, RIGHT = 76, 34, 42, 20

    def __init__(self, pattern: Pattern, parent=None):
        super().__init__(parent)
        self.pattern = pattern
        self.active_channel = 9
        self.playhead = None
        self.setMinimumSize(850, 500)
        self.snap = 0.25
        self.zoom = 1.0
        self.drum_map = True
        self.show_velocity = True
        self.selected: Note | None = None
        self.drag_mode = None
        self.drag_origin = None
        self.before_drag = None
        self.undo_stack: list[list[Note]] = []
        self.redo_stack: list[list[Note]] = []
        self.history_limit = 100
        self.clipboard: list[Note] = []
        self.low_pitch, self.high_pitch = self._pitch_range()
        self.setFocusPolicy(Qt.StrongFocus)

    def _commit_edit(self, before):
        """Record the pre-edit note state as one undoable operation."""
        if before is None or before == self.pattern.notes:
            return
        self.undo_stack.append(copy.deepcopy(before))
        if len(self.undo_stack) > self.history_limit:
            del self.undo_stack[0]
        self.redo_stack.clear()
        self.before_drag = None

    def undo(self):
        if not self.undo_stack:
            return False
        self.redo_stack.append(copy.deepcopy(self.pattern.notes))
        self.pattern.notes = copy.deepcopy(self.undo_stack.pop())
        self.selected = None
        self.before_drag = None
        self.drag_origin = None
        self.drag_mode = None
        self.update()
        self.changed.emit()
        return True

    def redo(self):
        if not self.redo_stack:
            return False
        self.undo_stack.append(copy.deepcopy(self.pattern.notes))
        self.pattern.notes = copy.deepcopy(self.redo_stack.pop())
        if len(self.undo_stack) > self.history_limit:
            del self.undo_stack[0]
        self.selected = None
        self.before_drag = None
        self.drag_origin = None
        self.drag_mode = None
        self.update()
        self.changed.emit()
        return True

    def _pitch_range(self):
        pitches = [n.pitch for n in self.pattern.notes if n.channel == self.active_channel]
        if not pitches: return 36, 84
        lo, hi = min(pitches), max(pitches)
        if self.drum_map and all(35 <= p <= 81 for p in pitches):
            return max(35, lo-2), min(81, hi+2)
        return max(0, lo-6), min(127, hi+6)

    def set_snap(self, value):
        self.snap = value
        self.update()

    def _geometry(self):
        w, h = self.width(), self.height()
        vel_h = 105 if self.show_velocity else 0
        x0, y0 = self.LEFT, self.TOP
        plot_w = max(1, w-self.LEFT-self.RIGHT)
        plot_h = max(1, h-self.TOP-self.BOTTOM-vel_h)
        return x0, y0, plot_w, plot_h, vel_h

    def _beat_width(self):
        return 64 * self.zoom

    def _xy(self, beat, pitch):
        x0,y0,pw,ph,_ = self._geometry()
        return x0 + beat*self._beat_width(), y0 + (self.high_pitch-pitch)*ph/(self.high_pitch-self.low_pitch+1)

    def _note_rect(self, n):
        x,y = self._xy(n.start,n.pitch)
        _,_,_,ph,_ = self._geometry()
        rh=ph/(self.high_pitch-self.low_pitch+1)
        return QRectF(x+1,y+1,max(5,n.duration*self._beat_width()-2),max(4,rh-2))

    def _visible_notes(self):
        """Return notes belonging to the currently selected MIDI channel.

        Keep this as the single filter used by painting and velocity editing so
        notes on other tracks are never accidentally edited in this view.
        """
        return [n for n in self.pattern.notes if n.channel == self.active_channel
                and self.low_pitch <= n.pitch <= self.high_pitch]

    def _hit_note(self, pos):
        for n in sorted(self._visible_notes(), key=lambda x:x.start, reverse=True):
            r=self._note_rect(n)
            if r.adjusted(-2,-2,3,2).contains(pos): return n, ("resize" if pos.x() > r.right()-7 else "move")
        return None,None

    def paintEvent(self, event):
        p=QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#171a20"))
        x0,y0,pw,ph,vel_h=self._geometry(); bw=self._beat_width()
        # Grid and pitch labels
        row=ph/(self.high_pitch-self.low_pitch+1)
        for pitch in range(self.low_pitch,self.high_pitch+1):
            y=y0+(self.high_pitch-pitch)*row
            is_c=pitch%12==0
            p.fillRect(QRectF(x0,y,pw,row), QColor("#242a33" if is_c else ("#1d222a" if pitch%2 else "#202630")))
            p.setPen(QPen(QColor("#59616e" if is_c else "#343b46"),1)); p.drawLine(int(x0),int(y),int(x0+pw),int(y))
            label=DRUM_NAMES.get(pitch, f"{('C','C#','D','D#','E','F','F#','G','G#','A','A#','B')[pitch%12]}{pitch//12-1}") if self.drum_map else f"{('C','C#','D','D#','E','F','F#','G','G#','A','A#','B')[pitch%12]}{pitch//12-1}"
            p.setPen(QColor("#c5ccd6")); p.setFont(QFont("Sans",8)); p.drawText(QRectF(2,y,pw*0+70,row),Qt.AlignVCenter|Qt.AlignRight,label)
        # beat/subdivision grid, bar lines stronger
        total=self.pattern.length_beats
        beat=0
        while beat <= total+1e-6:
            x=x0+beat*bw
            barpos=beat/self.pattern.beats_per_bar
            isbar=abs(barpos-round(barpos))<1e-6
            isbeat=abs(beat-round(beat))<1e-6
            p.setPen(QPen(QColor("#8793a4" if isbar else "#4d5663" if isbeat else "#303741"),2 if isbar else 1))
            p.drawLine(int(x),int(y0),int(x),int(y0+ph))
            if isbeat:
                bar=int(beat//self.pattern.beats_per_bar)+1
                beatno=int(beat%self.pattern.beats_per_bar)+1
                p.setPen(QColor("#d4dbe5")); p.drawText(int(x+3),22,f"{bar}.{beatno}")
            beat += self.snap
        # Notes
        for n in self._visible_notes():
            r=self._note_rect(n)
            color=QColor("#f0a34a" if n.channel==9 else "#48b7d0")
            p.setPen(QPen(QColor("#fff0d4") if n is self.selected else color.lighter(135),2 if n is self.selected else 1))
            p.setBrush(color); p.drawRoundedRect(r,3,3)
        if self.playhead is not None:
            px=x0+self.playhead*bw
            p.setPen(QPen(QColor("#ffe082"),2))
            p.drawLine(int(px),int(y0),int(px),int(y0+ph))
        # Velocity lane
        if self.show_velocity:
            vy=y0+ph+18; vh=vel_h-25
            p.setPen(QPen(QColor("#59616e"),1)); p.drawLine(int(x0),int(vy),int(x0+pw),int(vy))
            for n in self._visible_notes():
                x=x0+(n.start+n.duration/2)*bw
                barh=vh*n.velocity/127
                p.setPen(QPen(QColor("#65b7a0" if n is not self.selected else "#ffd166"),5))
                p.drawLine(int(x),int(vy+vh),int(x),int(vy+vh-barh))
            p.setPen(QColor("#c5ccd6")); p.drawText(4,int(vy+15),"VELOCITY")
        p.end()

    def mousePressEvent(self,e):
        self.setFocus(); x0,y0,pw,ph,vel_h=self._geometry()
        if e.button()==Qt.RightButton:
            n,_=self._hit_note(e.position())
            if n:
                before=copy.deepcopy(self.pattern.notes)
                self.pattern.notes.remove(n); self.selected=None
                self._commit_edit(before); self.changed.emit(); self.update()
            return
        if e.button()!=Qt.LeftButton: return
        # Velocity lane click adjusts nearest note's velocity
        if self.show_velocity and e.position().y()>y0+ph:
            candidates=self._visible_notes()
            if candidates:
                beat=max(0,(e.position().x()-x0)/self._beat_width())
                n=min(candidates,key=lambda z:abs(z.start+z.duration/2-beat))
                before=copy.deepcopy(self.pattern.notes)
                vh=vel_h-25; top=y0+ph+18
                n.velocity=max(1,min(127,round(127*(top+vh-e.position().y())/vh)))
                self.selected=n
                self._commit_edit(before); self.changed.emit(); self.update()
            return
        n,mode=self._hit_note(e.position())
        if n:
            self.selected=n; self.drag_mode=mode; self.drag_origin=(e.position().x(),e.position().y(),n.start,n.duration,n.pitch)
            self.before_drag=copy.deepcopy(self.pattern.notes)
        else:
            x=e.position().x(); y=e.position().y()
            if x>=x0 and y>=y0 and y<=y0+ph:
                beat=max(0,min(self.pattern.length_beats-self.snap,(x-x0)/self._beat_width()))
                beat=round(beat/self.snap)*self.snap
                pitch=max(self.low_pitch,min(self.high_pitch,self.high_pitch-int((y-y0)/(ph/(self.high_pitch-self.low_pitch+1)))))
                self.before_drag=copy.deepcopy(self.pattern.notes)
                n=Note(beat,self.snap,pitch,90,self.active_channel)
                self.pattern.notes.append(n); self.selected=n; self.drag_mode="new"
                self.drag_origin=(x,y,n.start,n.duration,n.pitch)
                self.pattern.notes.sort(key=lambda z:(z.start,z.pitch))
                self.changed.emit()
        self.update()

    def mouseMoveEvent(self,e):
        if not self.drag_origin or not self.selected: return
        ox,oy,st,dur,pitch=self.drag_origin
        dx=(e.position().x()-ox)/self._beat_width()
        dy=round((e.position().y()-oy)/(self._geometry()[3]/(self.high_pitch-self.low_pitch+1)))
        if self.drag_mode=="move":
            self.selected.start=max(0,min(self.pattern.length_beats-self.snap,round((st+dx)/self.snap)*self.snap))
            self.selected.pitch=max(0,min(127,pitch-dy))
        elif self.drag_mode=="resize": self.selected.duration=max(self.snap,round((dur+dx)/self.snap)*self.snap)
        elif self.drag_mode=="new": self.selected.duration=max(self.snap,round(max(self.snap,dx)/self.snap)*self.snap)
        self.update()

    def mouseReleaseEvent(self,e):
        if self.drag_origin:
            self.drag_origin=None
            self.drag_mode=None
            self.pattern.notes.sort(key=lambda n:(n.start,n.pitch))
            self._commit_edit(self.before_drag)
            self.changed.emit()
            self.update()

    def keyPressEvent(self,e):
        if e.key()==Qt.Key_Delete and self.selected:
            before=copy.deepcopy(self.pattern.notes)
            self.pattern.notes.remove(self.selected); self.selected=None
            self._commit_edit(before); self.changed.emit(); self.update()
        elif e.matches(QKeySequence.Copy) and self.selected:
            self.clipboard=[copy.deepcopy(self.selected)]
        elif e.matches(QKeySequence.Paste) and self.clipboard:
            before=copy.deepcopy(self.pattern.notes)
            for n in self.clipboard:
                q=copy.deepcopy(n); q.start=min(self.pattern.length_beats-self.snap,q.start+self.snap); self.pattern.notes.append(q); self.selected=q
            self.pattern.notes.sort(key=lambda n:(n.start,n.pitch))
            self._commit_edit(before); self.changed.emit(); self.update()
        elif e.matches(QKeySequence.Undo):
            self.undo()
        elif e.matches(QKeySequence.Redo):
            self.redo()
        elif e.key()==Qt.Key_Escape: self.selected=None; self.update()

class Editor(QMainWindow):
    TRACK_NAMES = {0: "Piano / Melody", 1: "Bass", 2: "Guitar", 3: "Keys",
                   4: "Strings", 5: "Brass", 6: "Lead", 7: "Pad",
                   8: "Auxiliary", 9: "Drums", 10: "Percussion",
                   11: "Aux 2", 12: "Aux 3", 13: "Aux 4", 14: "Aux 5", 15: "Aux 6"}

    def __init__(self, project: Path, output: Path|None=None, midi: Path|None=None):
        super().__init__(); self.project=project; self.output=output or project; self.midi=midi
        self.pattern=load_pattern(project); self.undo_stack=[]; self.dirty=False
        self.playing=False; self.play_started=0.0; self.play_timer=None; self.audio=None; self.audio_sr=44100
        self.setWindowTitle(f"ClickTrack MIDI Lab — {self.pattern.name}"); self.resize(1320,800)
        root=QWidget(); layout=QVBoxLayout(root); tools=QHBoxLayout()
        self.status=QLabel("Ready")
        for label,fn in [("Save",self.save), ("Undo",self.undo), ("Redo",self.redo), ("Export MIDI",self.export_midi)]:
            b=QPushButton(label); b.clicked.connect(fn); tools.addWidget(b)
        self.play_button=QPushButton("▶ Play"); self.play_button.clicked.connect(self.play); tools.addWidget(self.play_button)
        self.stop_button=QPushButton("■ Stop"); self.stop_button.clicked.connect(self.stop); tools.addWidget(self.stop_button)
        self.loop=QCheckBox("Loop"); tools.addWidget(self.loop)
        tools.addWidget(QLabel("Track")); self.track=QComboBox(); self.track.currentIndexChanged.connect(self.change_track); tools.addWidget(self.track)
        add=QPushButton("+ Track"); add.clicked.connect(self.add_track); tools.addWidget(add)
        tools.addWidget(QLabel("Snap")); self.snap=QComboBox(); self.snap.addItems(["1/4","1/8","1/16","1/32","1/3"]); self.snap.setCurrentText("1/16"); self.snap.currentTextChanged.connect(self.set_snap); tools.addWidget(self.snap)
        self.drum=QCheckBox("Drum map"); self.drum.setChecked(True); self.drum.toggled.connect(self.set_drum); tools.addWidget(self.drum)
        self.velocity=QCheckBox("Velocity lane"); self.velocity.setChecked(True); self.velocity.toggled.connect(self.set_velocity); tools.addWidget(self.velocity)
        tools.addWidget(QLabel("Zoom")); self.zoom=QSlider(Qt.Horizontal); self.zoom.setRange(40,240); self.zoom.setValue(100); self.zoom.valueChanged.connect(self.set_zoom); tools.addWidget(self.zoom)
        layout.addLayout(tools); self.roll=PianoRoll(self.pattern); self.roll.changed.connect(self.mark_dirty); layout.addWidget(self.roll,1)
        helptext=QLabel("Click empty grid: add note  •  Drag: move  •  Drag right edge: resize  •  Right-click/Delete: remove  •  Velocity lane: edit velocity  •  Ctrl+C/Ctrl+V: copy/paste  •  Space: play/stop")
        helptext.setWordWrap(True); layout.addWidget(helptext); layout.addWidget(self.status); self.setCentralWidget(root)
        save_action=QAction("Save",self); save_action.setShortcut("Ctrl+S"); save_action.triggered.connect(self.save); self.addAction(save_action)
        undo_action=QAction("Undo",self); undo_action.setShortcut("Ctrl+Z"); undo_action.triggered.connect(self.undo); self.addAction(undo_action)
        redo_action=QAction("Redo",self); redo_action.setShortcuts([QKeySequence("Ctrl+Y"), QKeySequence("Ctrl+Shift+Z")]); redo_action.triggered.connect(self.redo); self.addAction(redo_action)
        play_action=QAction("Play/Stop",self); play_action.setShortcut(Qt.Key_Space); play_action.triggered.connect(self.toggle_play); self.addAction(play_action)
        self.roll.set_snap(0.25)
        self.refresh_tracks()
        from PySide6.QtCore import QTimer
        self.play_timer=QTimer(self); self.play_timer.setInterval(30); self.play_timer.timeout.connect(self.update_playhead)

    def refresh_tracks(self, select=None):
        channels=sorted({n.channel for n in self.pattern.notes})
        if not channels: channels=[9]
        if select is not None and select not in channels: channels.append(select)
        current=self.roll.active_channel if select is None else select
        self.track.blockSignals(True); self.track.clear()
        for ch in channels:
            label=f"{self.TRACK_NAMES.get(ch, f'Channel {ch+1}')}  (Ch {ch+1})"
            self.track.addItem(label,ch)
        idx=self.track.findData(current)
        if idx<0: idx=0
        self.track.setCurrentIndex(idx); self.track.blockSignals(False)
        self.roll.active_channel=int(self.track.currentData()); self.roll.update()

    def change_track(self,index):
        if index>=0:
            self.roll.active_channel=int(self.track.itemData(index))
            self.roll.low_pitch,self.roll.high_pitch=self.roll._pitch_range(); self.roll.selected=None; self.roll.update()
            self.status.setText(f"Editing {self.track.currentText()}")

    def add_track(self):
        used={n.channel for n in self.pattern.notes}
        channel=next((c for c in range(16) if c not in used and c!=9),None)
        if channel is None:
            QMessageBox.information(self,"Tracks","All 16 MIDI channels are in use."); return
        self.refresh_tracks(channel); self.mark_dirty()

    def mark_dirty(self): self.dirty=True; self.status.setText("Modified — save to keep changes")
    def set_snap(self,s): self.roll.snap={"1/4":1,"1/8":.5,"1/16":.25,"1/32":.125,"1/3":1/3}[s]; self.roll.update()
    def set_drum(self,v): self.roll.drum_map=v; self.roll.low_pitch,self.roll.high_pitch=self.roll._pitch_range(); self.roll.update()
    def set_velocity(self,v): self.roll.show_velocity=v; self.roll.update()
    def set_zoom(self,v): self.roll.zoom=v/100; self.roll.update()
    def save(self):
        try: self.pattern.validate(); self.pattern.save(self.output); self.dirty=False; self.status.setText(f"Saved {self.output}")
        except Exception as exc: QMessageBox.critical(self,"Save failed",str(exc))
    def undo(self):
        if self.roll.undo():
            self.mark_dirty()
            self.refresh_tracks()
        else:
            self.status.setText("Nothing to undo")

    def redo(self):
        if self.roll.redo():
            self.mark_dirty()
            self.refresh_tracks()
        else:
            self.status.setText("Nothing to redo")
    def export_midi(self):
        path,_=QFileDialog.getSaveFileName(self,"Export multitrack MIDI",str(self.project.with_suffix('.mid')),"MIDI files (*.mid)")
        if path:
            try: write_midi(self.pattern,Path(path)); self.status.setText(f"Exported multitrack MIDI: {path}")
            except Exception as exc: QMessageBox.critical(self,"MIDI export failed",str(exc))
    def play(self):
        if self.playing: return
        try:
            import numpy as np
            from scipy.io import wavfile
            import sounddevice as sd
            from clicktrack_lab import render_wav
            preview=Path("/tmp/clicktrack-transport.wav"); render_wav(self.pattern,preview)
            self.audio_sr,self.audio=wavfile.read(preview)
            self.audio=self.audio.astype(np.float32)/32768.0
            sd.play(self.audio,self.audio_sr,loop=self.loop.isChecked(),blocking=False)
            self.play_started=time.monotonic(); self.playing=True; self.play_button.setText("▶ Playing")
            self.play_timer.start(); self.status.setText("Playing full arrangement" + (" — loop enabled" if self.loop.isChecked() else ""))
        except ImportError:
            QMessageBox.warning(self,"Playback unavailable","Playback requires sounddevice, scipy, and numpy. Install them with: pip install sounddevice scipy numpy")
        except Exception as exc: QMessageBox.critical(self,"Playback failed",str(exc))
    def stop(self):
        if self.playing:
            try:
                import sounddevice as sd; sd.stop()
            except Exception: pass
        self.playing=False; self.play_timer.stop(); self.roll.playhead=None; self.roll.update(); self.play_button.setText("▶ Play"); self.status.setText("Stopped")
    def toggle_play(self): self.stop() if self.playing else self.play()
    def update_playhead(self):
        if not self.playing or self.audio is None: return
        elapsed=time.monotonic()-self.play_started
        duration=self.pattern.length_beats*60.0/self.pattern.bpm
        if elapsed>=duration:
            if self.loop.isChecked(): self.play_started=time.monotonic(); elapsed=0
            else: self.stop(); return
        self.roll.playhead=(elapsed*self.pattern.bpm/60.0)%self.pattern.length_beats; self.roll.update()
    def closeEvent(self,event):
        self.stop()
        if self.dirty:
            ans=QMessageBox.question(self,"Unsaved changes","Save changes before closing?",QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel)
            if ans==QMessageBox.Cancel: event.ignore(); return
            if ans==QMessageBox.Save: self.save()
        event.accept()

def launch_editor(project: Path, output: Path|None=None, midi: Path|None=None) -> int:
    app=QApplication.instance() or QApplication(sys.argv)
    window=Editor(project,output,midi); window.show()
    return app.exec()
