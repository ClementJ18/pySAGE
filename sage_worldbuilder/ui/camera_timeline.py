"""The camera animation timeline: WorldBuilder's timeline strip (dialog 287), with what it lacked.

A row per track ("Look at", "Camera") holds the chosen animation's keys at their frames, a diamond
for a smooth key and a square for a linear one, over a frame ruler; the playhead marks the frame
the camera preview shows. The view being worked in never moves: scrubbing changes only the
preview.

- Click or drag on the ruler, or drag over empty track, to scrub: the camera moves along its
  path. Double-click a key to put the playhead on it.
- Click a key to select it (its frame shows beside the transport); Ctrl+click toggles one more,
  Shift+click adds one, and a Shift- or Ctrl-drag over empty track selects every key it spans.
- Drag selected keys sideways to move them in time. With two keys or more selected, a bar spans
  them: drag either end to scale them in time about the other. Scale Time... scales the selection
  or the whole animation by a percentage. Moves that would leave frame 0's key, land two keys on
  one frame or run past the last frame are refused.
- Camera and Look at take typed coordinates for the selected key's frame (or the playhead's when
  not one key is selected), moving the key there or setting one. A free animation has no look-at
  point: its Look at is where the camera points, and typing one turns the camera to face it.
- Ctrl+C copies the selected keys and Ctrl+V pastes them with the first at the playhead,
  replacing keys there and lengthening the animation when they run past its end; they paste into
  another animation too, of either kind (`transfer.paste_keys`). Ctrl+X cuts.
- The right-click menu also makes a named camera of what the camera sees on a frame, and keys a
  frame from a named camera.
- Ctrl+wheel zooms about the cursor, the wheel scrolls; `,` and `.` step a frame, Home and End
  jump to the ends, Delete removes the selected keys and Ctrl+A selects every key.

The panel that owns the animation (`CameraPanel`) tells the timeline what to show (`set_animation`,
`set_frame`, `set_primary`, and the named cameras through `named_cameras`) and acts on what it
asks: `frame_requested`, `key_chosen`, `key_requested`, `named_camera_requested`,
`named_key_requested`. Edits are pushed through the `execute` it is given.
"""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QContextMenuEvent,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPolygonF,
    QResizeEvent,
    QWheelEvent,
)
from PyQt6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QRadioButton,
    QScrollBar,
    QSizePolicy,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from sage_map.assets.camera_animation_list import CameraAnimation
from sage_worldbuilder.camera.keys import CAMERA_KEY, LOOK_KEY, SetCameraValue
from sage_worldbuilder.camera.named import FREE, LINEAR, LOOK, SPLINE, Vec3, evaluate
from sage_worldbuilder.camera.timeline import (
    Hit,
    KeyRef,
    RetimeKeys,
    TimelineKey,
    TimelineScale,
    camera_position_command,
    delete_keys_command,
    interpolation_command,
    key_index,
    look_at_command,
    look_point,
    neighbour_key,
    retime_command,
    retime_error,
    scale_animation,
    scaled_frames,
    selection_text,
    timeline_keys,
)
from sage_worldbuilder.camera.transfer import KeyClip, copy_keys, paste_keys
from sage_worldbuilder.commands import Command, CompositeCommand

__all__ = ["CameraTimeline", "ScaleTimeDialog", "TimelineStrip"]

# Layout, in pixels: the label column's least width (it widens to fit its text), the span bar over
# the tracks, a track row, the ruler, the
# padding either side of the frames, and how close a press must land on a key or a span handle.
LABEL_WIDTH = 64
SPAN_HEIGHT = 12
ROW_HEIGHT = 20
RULER_HEIGHT = 24
PAD = 8
KEY_RADIUS = 5
GRAB_PIXELS = 6

_BACKGROUND = QColor(46, 46, 50)
_ROW = (QColor(58, 58, 63), QColor(53, 53, 58))
_ROW_DISABLED = QColor(40, 40, 43)
_PAST_END = QColor(32, 32, 35)
_TEXT = QColor(220, 220, 225)
_TEXT_DIM = QColor(130, 130, 135)
_TICK = QColor(150, 150, 155)
_PLAYHEAD = QColor(255, 150, 40)
_KEY_COLORS = {CAMERA_KEY: QColor(230, 70, 60), LOOK_KEY: QColor(170, 80, 220)}
_SELECTED = QColor(255, 225, 90)
_SPAN = QColor(255, 225, 90, 110)
_BAND = QColor(120, 170, 255, 60)
_BAND_EDGE = QColor(120, 170, 255, 200)

_ROW_LABELS = {LOOK_KEY: "Look at", CAMERA_KEY: "Camera"}
# The rows top to bottom; a free animation's look-at row is drawn greyed and empty.
_ROWS = (LOOK_KEY, CAMERA_KEY)

# What a press started.
_SCRUB, _MOVE, _SCALE, _BAND_SELECT = "scrub", "move", "scale", "band"
# A press on empty track: a click clears the selection, a drag past this many pixels scrubs.
_TRACK = "track"
DRAG_PIXELS = 3


class TimelineStrip(QWidget):
    """The drawn part of the timeline: label column, track rows, ruler and playhead."""

    # Keys copied, kept across animations and maps.
    shared_clip: KeyClip | None = None

    # The frame the playhead should go to.
    frame_requested = pyqtSignal(int)
    # The key chosen by a click (a `KeyRef`), or None when the selection was cleared.
    key_chosen = pyqtSignal(object)
    # The selection or the view changed; the owner updates its labels and scroll bar.
    changed = pyqtSignal()
    # A key to set: (kind, frame), from the context menu.
    key_requested = pyqtSignal(str, int)
    # The context menu's Scale Time...
    scale_requested = pyqtSignal()
    # Make a named camera of the frame given.
    named_camera_requested = pyqtSignal(int)
    # Key a frame from a named camera: (camera's index, frame).
    named_key_requested = pyqtSignal(int, int)

    def __init__(
        self,
        execute: Callable[[Command], None],
        status: Callable[[str], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.execute = execute
        self.status = status
        self.animation: CameraAnimation | None = None
        self.frame = 0
        self.scale = TimelineScale()
        self.selection: set[KeyRef] = set()
        self.primary: KeyRef | None = None
        # The press under way: what it does, where it began, and what a move or scale works from.
        self._mode: str | None = None
        self._press = QPointF()
        self._press_frame = 0
        # Keys as they stood at the press, and where each is now (move and scale).
        self._origin: list[KeyRef] = []
        self._current: dict[KeyRef, KeyRef] = {}
        self._anchor = 0.0
        self._reach = 1.0
        self._command: RetimeKeys | None = None
        self._band: QRectF | None = None
        self._band_base: set[KeyRef] = set()
        self._hint = ""
        # Finds where a free camera points on the terrain; set by the owner.
        self.hit: Hit | None = None
        # The map's named cameras' names, for the context menu; set by the owner.
        self.named_cameras: Callable[[], list[str]] = list
        self.setMinimumHeight(SPAN_HEIGHT + ROW_HEIGHT * len(_ROWS) + RULER_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)

    # Geometry.

    @property
    def label_width(self) -> int:
        """The label column: wide enough for its longest label, never clipping it."""
        metrics = self.fontMetrics()
        widest = max(metrics.horizontalAdvance(text + ":") for text in _ROW_LABELS.values())
        return max(LABEL_WIDTH, widest + 12)

    @property
    def frames(self) -> int:
        return self.animation.num_frames if self.animation is not None else 1

    @property
    def last_frame(self) -> int:
        return max(self.frames - 1, 0)

    def strip_width(self) -> float:
        """The width the frames are laid out over."""
        return max(self.width() - self.label_width - 2 * PAD, 1)

    def frame_x(self, frame: float) -> float:
        return self.label_width + PAD + self.scale.x(frame)

    def x_frame(self, x: float) -> int:
        """The frame nearest a pixel column, within the animation."""
        return min(max(self.scale.nearest(x - self.label_width - PAD), 0), self.last_frame)

    def row_top(self, kind: str) -> float:
        return SPAN_HEIGHT + ROW_HEIGHT * _ROWS.index(kind)

    def ruler_top(self) -> float:
        return SPAN_HEIGHT + ROW_HEIGHT * len(_ROWS)

    def row_at(self, y: float) -> str | None:
        for kind in _ROWS:
            top = self.row_top(kind)
            if top <= y < top + ROW_HEIGHT:
                return kind
        return None

    def key_center(self, key: TimelineKey) -> QPointF:
        return QPointF(self.frame_x(key.frame), self.row_top(key.kind) + ROW_HEIGHT / 2)

    def keys(self) -> list[TimelineKey]:
        return timeline_keys(self.animation)

    def key_at(self, point: QPointF) -> TimelineKey | None:
        """The key a pixel is on, the nearest when several are."""
        kind = self.row_at(point.y())
        if kind is None or point.x() < self.label_width:
            return None
        found = [
            (abs(self.key_center(key).x() - point.x()), key)
            for key in self.keys()
            if key.kind == kind
        ]
        found = [item for item in found if item[0] <= GRAB_PIXELS]
        return min(found, key=lambda item: item[0])[1] if found else None

    def selection_span(self) -> tuple[int, int] | None:
        """The first and last selected frames when two keys or more at different frames are."""
        frames = [frame for _kind, frame in self.selection]
        if len(frames) < 2 or min(frames) == max(frames):
            return None
        return min(frames), max(frames)

    def span_handle_at(self, point: QPointF) -> int | None:
        """Which end of the span bar a pixel is on: the frame of that end, or None."""
        span = self.selection_span()
        if span is None or not 0 <= point.y() < SPAN_HEIGHT:
            return None
        for end in (span[1], span[0]):
            if abs(self.frame_x(end) - point.x()) <= GRAB_PIXELS:
                return end
        return None

    # What the owner sets.

    def set_animation(self, animation: CameraAnimation | None) -> None:
        if animation is not self.animation:
            self.animation = animation
            self.selection.clear()
            self.primary = None
            self.fit()
        else:
            # Keys may have gone (undo, delete): keep only what is still there.
            present = {key.ref for key in self.keys()}
            self.selection &= present
            if self.primary not in present:
                self.primary = None
        self.changed.emit()
        self.update()

    def set_frame(self, frame: int) -> None:
        if frame != self.frame:
            self.frame = frame
            self.update()

    def set_primary(self, ref: KeyRef | None) -> None:
        """The key the panel has chosen: kept within a selection that holds it, else selected
        alone. Ignored mid-drag, where the drag decides."""
        if self._mode in (_MOVE, _SCALE):
            return
        if ref is None:
            self.selection.clear()
        elif ref not in self.selection:
            self.selection = {ref}
        self.primary = ref
        self.changed.emit()
        self.update()

    def fit(self) -> None:
        self.scale.fit(self.frames, self.strip_width())
        self.changed.emit()
        self.update()

    def zoom(self, factor: float, anchor_x: float | None = None) -> None:
        x = (
            (anchor_x if anchor_x is not None else self.frame_x(self.frame))
            - self.label_width
            - PAD
        )
        self.scale.zoom(factor, x)
        self.clamp_offset()
        self.changed.emit()
        self.update()

    def content_width(self) -> float:
        """The frames' full width in pixels at the current zoom."""
        return self.last_frame * self.scale.pixels_per_frame

    def clamp_offset(self) -> None:
        most = max(self.content_width() - self.strip_width(), 0.0) / self.scale.pixels_per_frame
        self.scale.offset = min(max(self.scale.offset, 0.0), most)

    def scroll_to(self, pixels: int) -> None:
        self.scale.offset = pixels / self.scale.pixels_per_frame
        self.clamp_offset()
        self.update()

    def resizeEvent(self, event: QResizeEvent | None) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.clamp_offset()
        self.changed.emit()

    # Edits.

    def _choose(self, ref: KeyRef | None) -> None:
        self.primary = ref
        self.key_chosen.emit(ref)
        self.changed.emit()

    def toggle(self, ref: KeyRef) -> None:
        """Add a key to the selection, choosing it, or take it out (Shift+click on the map)."""
        if ref in self.selection:
            self.selection.discard(ref)
            if self.primary == ref:
                rest = min(self.selection, key=lambda r: (r[1], r[0])) if self.selection else None
                self._choose(rest)
        else:
            self.selection.add(ref)
            self._choose(ref)
        self.changed.emit()
        self.update()

    def select_all(self) -> None:
        self.selection = {key.ref for key in self.keys()}
        if self.primary not in self.selection:
            self._choose(min(self.selection, key=lambda r: r[1]) if self.selection else None)
        self.changed.emit()
        self.update()

    def delete_selected(self) -> None:
        if self.animation is None:
            return
        command, problem = delete_keys_command(self.animation, self.selection)
        if problem is not None:
            self.status(problem)
            return
        assert command is not None
        self.selection.clear()
        self._choose(None)
        self.execute(command)

    def copy_selected(self) -> bool:
        """Copy the selected keys; False when none is selected."""
        if self.animation is None:
            return False
        clip = copy_keys(self.animation, self.selection, self.hit)
        if clip is None:
            self.status("No key is selected.")
            return False
        TimelineStrip.shared_clip = clip
        self.status(f"Copied {clip.describe()}.")
        return True

    def cut_selected(self) -> None:
        """Copy the selected keys and remove them (the key at frame 0 stays, so it is refused)."""
        if self.animation is None:
            return
        command, problem = delete_keys_command(self.animation, self.selection)
        if problem is not None:
            self.status(problem)
            return
        if self.copy_selected() and command is not None:
            self.selection.clear()
            self._choose(None)
            self.execute(CompositeCommand("Cut Keys", [command]))

    def paste(self, frame: int | None = None) -> None:
        """Paste the copied keys with the first at `frame` (the playhead's by default), selecting
        what landed."""
        clip = TimelineStrip.shared_clip
        if self.animation is None:
            return
        if clip is None:
            self.status("No keys have been copied.")
            return
        at = self.frame if frame is None else frame
        result = paste_keys(self.animation, clip, at)
        if result.command is None:
            self.status(result.problem or "Nothing to paste.")
            return
        self.execute(result.command)
        landed = {(key.kind, at + key.offset) for key in clip.keys}
        if self.animation.animation_type == LOOK and clip.source != LOOK:
            # Camera keys from a free animation key what they looked at too.
            landed |= {(LOOK_KEY, at + key.offset) for key in clip.keys}
        self.selection = {ref for ref in landed if key_index(self.animation, ref) is not None}
        self._choose(min(self.selection, key=lambda r: (r[1], r[0])) if self.selection else None)
        note = f"Pasted {clip.describe()} at frame {at}."
        if result.dropped:
            note += f" {result.dropped} look-at key(s) left out: a free animation has none."
        self.status(note)
        self.update()

    def set_selected_interpolation(self, method: str) -> None:
        if self.animation is None:
            return
        command = interpolation_command(self.animation, self.selection, method)
        if command is not None:
            self.execute(command)

    def scale_selection(self, factor: float) -> str | None:
        """Scale the selected keys in time about the first of them; why not, or None when done."""
        span = self.selection_span()
        if self.animation is None or span is None:
            return "Select two keys or more to scale them."
        targets = scaled_frames(self.selection, span[0], factor)
        return self._retime(targets, "Scale Keys")

    def scale_all(self, factor: float) -> str | None:
        """Scale the whole animation in time, its length too; why not, or None when done."""
        if self.animation is None:
            return "No animation is chosen."
        command, problem = scale_animation(self.animation, factor)
        if problem is not None:
            return problem
        assert command is not None
        self._follow(scaled_frames(self.selection, 0.0, factor))
        self.execute(command)
        self._chosen_after_edit()
        return None

    def _retime(self, targets: dict[KeyRef, int], label: str) -> str | None:
        """Retime keys as one edit, the selection following them."""
        assert self.animation is not None
        problem = retime_error(self.animation, targets)
        if problem is not None:
            return problem
        command = retime_command(self.animation, targets, label)
        if command is None:
            return "A key being moved is no longer there."
        self._follow(targets)
        command.closed = True
        self.execute(command)
        self._chosen_after_edit()
        return None

    def _follow(self, targets: dict[KeyRef, int]) -> None:
        """Move the selection and the chosen key with keys going to new frames (before the edit
        that moves them, so the refresh it causes finds them where they land)."""
        moved = {ref: (ref[0], frame) for ref, frame in targets.items()}
        self.selection = {moved.get(ref, ref) for ref in self.selection}
        if self.primary is not None:
            self.primary = moved.get(self.primary, self.primary)

    def _chosen_after_edit(self) -> None:
        """Tell the owner the chosen key again once an edit has moved it."""
        if self.primary is not None:
            self.key_chosen.emit(self.primary)

    def _drag_to(self, wanted: dict[KeyRef, int], label: str) -> bool:
        """One step of a move or scale drag: the keys taken at the press go to `wanted` (keyed by
        where they stood at the press) if they may, else stay where the last step left them."""
        assert self.animation is not None
        targets = {self._current[ref]: frame for ref, frame in wanted.items()}
        if all(ref[1] == frame for ref, frame in targets.items()):
            return False
        if retime_error(self.animation, targets) is not None:
            return False
        command = retime_command(self.animation, targets, label)
        if command is None:
            return False
        for ref, frame in wanted.items():
            self._current[ref] = (ref[0], frame)
        self._follow(targets)
        self.execute(command)
        if self._command is None:
            self._command = command
        return True

    # Mouse.

    def mousePressEvent(self, event: QMouseEvent | None) -> None:  # noqa: N802
        if event is None or self.animation is None:
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        point = event.position()
        mods = event.modifiers()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        self._press = point
        self._press_frame = self.x_frame(point.x())
        self._command = None
        if point.y() >= self.ruler_top():
            self._mode = _SCRUB
            self.frame_requested.emit(self._press_frame)
            return
        end = self.span_handle_at(point)
        span = self.selection_span()
        if end is not None and span is not None:
            self._mode = _SCALE
            self._anchor = float(span[0] if end == span[1] else span[1])
            self._reach = end - self._anchor
            self._start_drag()
            return
        key = self.key_at(point)
        if key is None:
            if ctrl or shift:
                self._mode = _BAND_SELECT
                self._band = QRectF(point, point)
                self._band_base = set(self.selection)
            else:
                self._mode = _TRACK
                self.selection.clear()
                self._choose(None)
            self.update()
            return
        if ctrl:
            self.selection ^= {key.ref}
            self._choose(key.ref if key.ref in self.selection else None)
            self._mode = None
            self.update()
            return
        if shift:
            self.selection.add(key.ref)
        elif key.ref not in self.selection:
            self.selection = {key.ref}
        self._choose(key.ref)
        self._mode = _MOVE
        self._start_drag()
        self.update()

    def _start_drag(self) -> None:
        self._origin = sorted(self.selection)
        self._current = {ref: ref for ref in self._origin}

    def mouseMoveEvent(self, event: QMouseEvent | None) -> None:  # noqa: N802
        if event is None:
            return
        point = event.position()
        if self._mode is None:
            over_end = self.span_handle_at(point) is not None
            self.setCursor(Qt.CursorShape.SizeHorCursor if over_end else Qt.CursorShape.ArrowCursor)
            return
        frame = self.x_frame(point.x())
        if self._mode == _TRACK and abs(point.x() - self._press.x()) >= DRAG_PIXELS:
            self._mode = _SCRUB
        if self._mode == _SCRUB:
            self.frame_requested.emit(frame)
        elif self._mode == _MOVE:
            delta = frame - self._press_frame
            self._drag_to({ref: ref[1] + delta for ref in self._origin}, "Move Keys")
            self._hint = self._move_hint()
        elif self._mode == _SCALE:
            if self._reach and (frame - self._anchor) / self._reach > 0:
                factor = (frame - self._anchor) / self._reach
                self._drag_to(scaled_frames(self._origin, self._anchor, factor), "Scale Keys")
                self._hint = f"{factor * 100:.0f}%"
        elif self._mode == _BAND_SELECT and self._band is not None:
            self._band = QRectF(self._press, point).normalized()
            inside = {key.ref for key in self.keys() if self._band.contains(self.key_center(key))}
            self.selection = self._band_base | inside
            self.changed.emit()
        self.update()

    def _move_hint(self) -> str:
        if not self._origin:
            return ""
        first = self._origin[0]
        now = self._current[first][1]
        delta = now - first[1]
        return f"frame {now} ({delta:+d})" if len(self._origin) == 1 else f"{delta:+d} frames"

    def mouseReleaseEvent(self, event: QMouseEvent | None) -> None:  # noqa: N802
        if self._command is not None:
            self._command.closed = True
            self._mode = None
            self._chosen_after_edit()
        if self._mode == _BAND_SELECT and self.selection:
            if self.primary not in self.selection:
                self._choose(min(self.selection, key=lambda r: (r[1], r[0])))
        self._mode = None
        self._command = None
        self._band = None
        self._hint = ""
        self.changed.emit()
        self.update()

    def mouseDoubleClickEvent(self, event: QMouseEvent | None) -> None:  # noqa: N802
        if event is None:
            return
        key = self.key_at(event.position())
        if key is not None:
            self.frame_requested.emit(key.frame)

    def wheelEvent(self, event: QWheelEvent | None) -> None:  # noqa: N802
        if event is None:
            return
        steps = event.angleDelta().y() / 120
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom(1.25**steps, event.position().x())
        else:
            self.scale.offset -= steps * 40 / self.scale.pixels_per_frame
            self.clamp_offset()
            self.changed.emit()
            self.update()
        event.accept()

    def keyPressEvent(self, event: QKeyEvent | None) -> None:  # noqa: N802
        if event is None:
            return
        key = event.key()
        if key == Qt.Key.Key_Delete:
            self.delete_selected()
        elif key == Qt.Key.Key_A and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.select_all()
        elif event.matches(QKeySequence.StandardKey.Copy):
            self.copy_selected()
        elif event.matches(QKeySequence.StandardKey.Cut):
            self.cut_selected()
        elif event.matches(QKeySequence.StandardKey.Paste):
            self.paste()
        elif key == Qt.Key.Key_Comma:
            self.frame_requested.emit(max(self.frame - 1, 0))
        elif key == Qt.Key.Key_Period:
            self.frame_requested.emit(min(self.frame + 1, self.last_frame))
        elif key == Qt.Key.Key_Home:
            self.frame_requested.emit(0)
        elif key == Qt.Key.Key_End:
            self.frame_requested.emit(self.last_frame)
        else:
            super().keyPressEvent(event)

    def contextMenuEvent(self, event: QContextMenuEvent | None) -> None:  # noqa: N802
        if event is None or self.animation is None:
            return
        point = QPointF(event.pos())
        key = self.key_at(point)
        if key is not None and key.ref not in self.selection:
            self.selection = {key.ref}
            self._choose(key.ref)
            self.update()
        frame = self.x_frame(point.x())
        menu = QMenu(self)
        menu.addAction(
            f"Set Camera Key at Frame {frame}",
            lambda: self.key_requested.emit(CAMERA_KEY, frame),
        )
        if self.animation.animation_type == LOOK:
            menu.addAction(
                f"Set Look-at Key at Frame {frame}",
                lambda: self.key_requested.emit(LOOK_KEY, frame),
            )
        menu.addSeparator()
        for text, method in (("Smooth", SPLINE), ("Linear", LINEAR)):
            action = menu.addAction(
                text, lambda method=method: self.set_selected_interpolation(method)
            )
            if action is not None:
                action.setEnabled(bool(self.selection))
        delete = menu.addAction("Delete Keys", self.delete_selected)
        if delete is not None:
            delete.setEnabled(bool(self.selection))
        menu.addSeparator()
        copy = menu.addAction("Copy Keys", self.copy_selected)
        if copy is not None:
            copy.setEnabled(bool(self.selection))
        clip = TimelineStrip.shared_clip
        paste = menu.addAction(
            f"Paste {clip.describe() if clip else 'Keys'} at Frame {frame}",
            lambda: self.paste(frame),
        )
        if paste is not None:
            paste.setEnabled(clip is not None)
        menu.addSeparator()
        menu.addAction(
            f"Named Camera from Frame {frame}",
            lambda: self.named_camera_requested.emit(frame),
        )
        names = self.named_cameras()
        cameras = menu.addMenu(f"Key Frame {frame} from Named Camera")
        if cameras is not None:
            for index, name in enumerate(names):
                cameras.addAction(
                    name, lambda index=index: self.named_key_requested.emit(index, frame)
                )
            cameras.setEnabled(bool(names))
        menu.addSeparator()
        menu.addAction("Scale Time…", self.scale_requested.emit)
        menu.addAction(f"Go to Frame {frame}", lambda: self.frame_requested.emit(frame))
        menu.exec(event.globalPos())

    # Drawing.

    def paintEvent(self, event: QPaintEvent | None) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), _BACKGROUND)
        free = self.animation is None or self.animation.animation_type != LOOK
        right = self.width()
        end_x = self.frame_x(self.last_frame)
        for index, kind in enumerate(_ROWS):
            top = self.row_top(kind)
            disabled = self.animation is None or (kind == LOOK_KEY and free)
            row = QRectF(self.label_width, top, right - self.label_width, ROW_HEIGHT)
            painter.fillRect(row, _ROW_DISABLED if disabled else _ROW[index % 2])
            painter.setPen(_TEXT_DIM if disabled else _TEXT)
            painter.drawText(
                QRectF(4, top, self.label_width - 8, ROW_HEIGHT),
                int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight),
                _ROW_LABELS[kind] + ":",
            )
        if self.animation is not None and end_x < right:
            past = QRectF(end_x, SPAN_HEIGHT, right - end_x, ROW_HEIGHT * len(_ROWS))
            painter.fillRect(past, _PAST_END)
        self._draw_ruler(painter)
        self._draw_span(painter)
        for key in self.keys():
            self._draw_key(painter, key)
        self._draw_playhead(painter)
        if self._band is not None:
            painter.setPen(QPen(_BAND_EDGE, 1))
            painter.setBrush(QBrush(_BAND))
            painter.drawRect(self._band)
        if self._hint:
            painter.setPen(_SELECTED)
            painter.drawText(QPointF(self.label_width + 4, SPAN_HEIGHT - 2), self._hint)
        painter.end()

    def _draw_ruler(self, painter: QPainter) -> None:
        top = self.ruler_top()
        painter.setPen(QPen(_TICK, 1))
        painter.drawLine(QPointF(self.label_width, top), QPointF(self.width(), top))
        if self.animation is None:
            return
        minor, major = self.scale.ticks()
        first = max(int(self.scale.frame(0) // minor) * minor, 0)
        last = min(int(self.scale.frame(self.strip_width() + PAD)) + 1, self.last_frame)
        for frame in range(first, last + 1, minor):
            x = self.frame_x(frame)
            if x < self.label_width:
                continue
            labelled = frame % major == 0
            painter.drawLine(QPointF(x, top), QPointF(x, top + (8 if labelled else 4)))
            if labelled:
                painter.drawText(QPointF(x - 8, top + 20), str(frame))

    def _draw_span(self, painter: QPainter) -> None:
        span = self.selection_span()
        if span is None:
            return
        x0, x1 = self.frame_x(span[0]), self.frame_x(span[1])
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(_SPAN))
        painter.drawRect(QRectF(x0, 3, x1 - x0, SPAN_HEIGHT - 6))
        painter.setBrush(QBrush(_SELECTED))
        for x in (x0, x1):
            painter.drawRect(QRectF(x - 3, 1, 6, SPAN_HEIGHT - 2))

    def _draw_key(self, painter: QPainter, key: TimelineKey) -> None:
        center = self.key_center(key)
        if center.x() < self.label_width - KEY_RADIUS:
            return
        selected = key.ref in self.selection
        painter.setBrush(QBrush(_SELECTED if selected else _KEY_COLORS[key.kind]))
        width = 2.0 if key.ref == self.primary else 1.0
        painter.setPen(QPen(QColor(255, 255, 255) if selected else QColor(20, 20, 20), width))
        r = KEY_RADIUS
        if key.interpolation == LINEAR:
            painter.drawRect(QRectF(center.x() - r + 1, center.y() - r + 1, 2 * r - 2, 2 * r - 2))
        else:
            painter.drawPolygon(
                QPolygonF(
                    [
                        QPointF(center.x(), center.y() - r),
                        QPointF(center.x() + r, center.y()),
                        QPointF(center.x(), center.y() + r),
                        QPointF(center.x() - r, center.y()),
                    ]
                )
            )

    def _draw_playhead(self, painter: QPainter) -> None:
        if self.animation is None:
            return
        x = self.frame_x(self.frame)
        if x < self.label_width:
            return
        painter.setPen(QPen(_PLAYHEAD, 1.5))
        painter.drawLine(QPointF(x, SPAN_HEIGHT), QPointF(x, self.ruler_top() + RULER_HEIGHT))
        painter.setBrush(QBrush(_PLAYHEAD))
        top = self.ruler_top()
        painter.drawPolygon(
            QPolygonF([QPointF(x - 5, top), QPointF(x + 5, top), QPointF(x, top + 6)])
        )


class ScaleTimeDialog(QDialog):
    """Scale Time...: the selected keys about the first of them, or the whole animation (its
    length too), by a percentage or to a new span."""

    def __init__(
        self, frames: int, span: tuple[int, int] | None, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Scale Time")
        self.frames = frames
        self.span = span
        form = QFormLayout(self)
        self.selection_button = QRadioButton("Selected keys")
        self.whole_button = QRadioButton("Whole animation")
        group = QButtonGroup(self)
        for button in (self.selection_button, self.whole_button):
            group.addButton(button)
        self.selection_button.setEnabled(span is not None)
        (self.selection_button if span is not None else self.whole_button).setChecked(True)
        which = QHBoxLayout()
        which.addWidget(self.selection_button)
        which.addWidget(self.whole_button)
        form.addRow("Scale", which)
        self.percent = QDoubleSpinBox()
        self.percent.setRange(1.0, 10000.0)
        self.percent.setDecimals(1)
        self.percent.setSuffix(" %")
        self.percent.setValue(100.0)
        form.addRow("By", self.percent)
        self.length = QSpinBox()
        self.length.setRange(1, 1000000)
        self.length.setSuffix(" frames")
        form.addRow("To", self.length)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self._updating = False
        self.percent.valueChanged.connect(self._percent_changed)
        self.length.valueChanged.connect(self._length_changed)
        group.buttonToggled.connect(lambda _button, on: self._percent_changed() if on else None)
        self._percent_changed()

    @property
    def whole(self) -> bool:
        return self.whole_button.isChecked()

    def _base(self) -> int:
        """What the percentage scales: the selection's span, or the animation's length."""
        if self.whole or self.span is None:
            return self.frames
        return max(self.span[1] - self.span[0], 1)

    def _percent_changed(self) -> None:
        if self._updating:
            return
        self._updating = True
        self.length.setValue(round(self._base() * self.percent.value() / 100))
        self._updating = False

    def _length_changed(self) -> None:
        if self._updating:
            return
        self._updating = True
        self.percent.setValue(self.length.value() / self._base() * 100)
        self._updating = False

    @property
    def factor(self) -> float:
        return self.length.value() / self._base()


def _tool_button(text: str, tip: str, slot: Callable[[], None]) -> QToolButton:
    """A small button sized by its text: a tool button, which unlike a push button has no wide
    minimum, and never a fixed width, which would clip the text."""
    button = QToolButton()
    button.setText(text)
    button.setToolTip(tip)
    button.clicked.connect(slot)
    return button


class CameraTimeline(QWidget):
    """The timeline dock's contents: one row of controls (key navigation, the transport, the frame
    box, what is selected, Scale Time and zoom), the strip and its scroll bar, and the typed
    coordinates. Kept to one row of controls so the dock stays as short as the strip."""

    frame_requested = pyqtSignal(int)
    key_chosen = pyqtSignal(object)
    key_requested = pyqtSignal(str, int)
    # The set of selected keys changed: the map shows them selected and drags them together.
    selection_changed = pyqtSignal()
    named_camera_requested = pyqtSignal(int)
    named_key_requested = pyqtSignal(int, int)

    def __init__(
        self,
        execute: Callable[[Command], None],
        status: Callable[[str], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._shown_selection: frozenset[KeyRef] = frozenset()
        self.status = status
        self.strip = TimelineStrip(execute, status)
        self.strip.frame_requested.connect(self.frame_requested)
        self.strip.key_chosen.connect(self.key_chosen)
        self.strip.key_requested.connect(self.key_requested)
        self.strip.scale_requested.connect(self.ask_scale)
        self.strip.named_camera_requested.connect(self.named_camera_requested)
        self.strip.named_key_requested.connect(self.named_key_requested)
        self.strip.changed.connect(self._strip_changed)
        self.scrollbar = QScrollBar(Qt.Orientation.Horizontal)
        self.scrollbar.valueChanged.connect(self.strip.scroll_to)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(2)
        controls = QHBoxLayout()
        for text, tip, direction in (
            ("|<", "First frame (Home)", -2),
            ("<", "Previous key", -1),
            (">", "Next key", 1),
            (">|", "Last frame (End)", 2),
        ):
            controls.addWidget(_tool_button(text, tip, lambda d=direction: self.step_key(d)))
        controls.addSpacing(8)
        self.play_button = QPushButton("Play")
        self.play_button.setCheckable(True)
        controls.addWidget(self.play_button)
        self.loop_box = QCheckBox("Loop")
        controls.addWidget(self.loop_box)
        self.real_time_box = QCheckBox("Real time")
        self.real_time_box.setChecked(True)
        controls.addWidget(self.real_time_box)
        controls.addSpacing(8)
        controls.addWidget(QLabel("Frame:"))
        self.frame_box = QSpinBox()
        self.frame_box.valueChanged.connect(self._frame_box_changed)
        controls.addWidget(self.frame_box)
        controls.addSpacing(12)
        self.selection_label = QLabel()
        controls.addWidget(self.selection_label)
        controls.addStretch(1)
        self.scale_button = QPushButton("Scale Time…")
        self.scale_button.setToolTip(
            "Stretch or squeeze the selected keys, or the whole animation, in time."
        )
        self.scale_button.clicked.connect(self.ask_scale)
        controls.addWidget(self.scale_button)
        controls.addSpacing(8)
        controls.addWidget(
            _tool_button("−", "Zoom out (Ctrl+wheel)", lambda: self.strip.zoom(1 / 1.5))
        )
        controls.addWidget(_tool_button("+", "Zoom in (Ctrl+wheel)", lambda: self.strip.zoom(1.5)))
        controls.addWidget(_tool_button("Fit", "Show the whole animation", self.strip.fit))
        layout.addLayout(controls)
        layout.addWidget(self.strip)
        layout.addWidget(self.scrollbar)
        layout.addLayout(self._coordinate_row())
        # As tall as the rows and no taller: there is nothing to give more height to.
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self._strip_changed()

    # Typed coordinates.

    def _coordinate_row(self) -> QHBoxLayout:
        """Camera X, Y, Z and Look at X, Y, Z for the frame being edited."""
        row = QHBoxLayout()
        self.coordinate_label = QLabel()
        row.addWidget(self.coordinate_label)
        self.camera_boxes: list[QDoubleSpinBox] = []
        self.look_boxes: list[QDoubleSpinBox] = []
        self.look_title = QLabel("Look at")
        for title, boxes, apply in (
            (QLabel("Camera"), self.camera_boxes, self._apply_camera),
            (self.look_title, self.look_boxes, self._apply_look),
        ):
            row.addSpacing(8)
            row.addWidget(title)
            for axis in "XYZ":
                box = QDoubleSpinBox()
                box.setRange(-1.0e6, 1.0e6)
                box.setDecimals(2)
                box.setPrefix(f"{axis} ")
                box.setKeyboardTracking(False)
                box.editingFinished.connect(apply)
                row.addWidget(box)
                boxes.append(box)
        row.addStretch(1)
        # What the boxes last showed: leaving one unchanged must not edit (a free animation's
        # look-at point is worked out, and putting it back would turn the camera by the rounding).
        self._shown_camera: Vec3 | None = None
        self._shown_look: Vec3 | None = None
        return row

    def coordinate_frame(self) -> int:
        """The frame the coordinates are for: the selected key's, or the playhead's."""
        selection = self.strip.selection
        if len(selection) == 1:
            return next(iter(selection))[1]
        return self.strip.frame

    def refresh_coordinates(self) -> None:
        animation = self.animation
        frame = self.coordinate_frame()
        pose = evaluate(animation, frame) if animation is not None else None
        look = look_point(animation, frame, self.hit) if animation is not None else None
        enabled = pose is not None
        free = animation is not None and animation.animation_type == FREE
        self.coordinate_label.setText(f"At frame {frame}:" if animation is not None else "")
        self.look_title.setText("Aim at" if free else "Look at")
        self.look_title.setToolTip(
            "A free camera stores only its facing: this is where it points, and a point typed "
            "here turns it to face that point."
            if free
            else "The look-at point the camera aims at on this frame."
        )
        for boxes, value, attribute in (
            (self.camera_boxes, pose.position if pose is not None else None, "_shown_camera"),
            (self.look_boxes, look, "_shown_look"),
        ):
            for box in boxes:
                box.setEnabled(enabled)
            if value is None:
                setattr(self, attribute, None)
                continue
            if any(box.hasFocus() for box in boxes):
                continue  # being typed in
            shown = []
            for box, number in zip(boxes, value, strict=True):
                box.blockSignals(True)
                box.setValue(float(number))
                box.blockSignals(False)
                shown.append(box.value())
            setattr(self, attribute, tuple(shown))

    def _typed(self, boxes: list[QDoubleSpinBox], shown: Vec3 | None) -> Vec3 | None:
        """The point typed into a row, or None when it is what the row showed."""
        typed = (boxes[0].value(), boxes[1].value(), boxes[2].value())
        return None if shown is not None and typed == shown else typed

    def _execute(self, command: Command | None) -> None:
        if command is None:
            return
        if isinstance(command, SetCameraValue):
            command.closed = True  # a typed value is its own undo entry
        self.strip.execute(command)

    def _apply_camera(self) -> None:
        animation, typed = self.animation, self._typed(self.camera_boxes, self._shown_camera)
        if animation is None or typed is None:
            return
        self._shown_camera = typed
        self._execute(camera_position_command(animation, self.coordinate_frame(), typed))
        self.refresh_coordinates()

    def _apply_look(self) -> None:
        animation, typed = self.animation, self._typed(self.look_boxes, self._shown_look)
        if animation is None or typed is None:
            return
        self._shown_look = typed
        command, problem = look_at_command(animation, self.coordinate_frame(), typed)
        if problem is not None:
            self.status(problem)
        self._execute(command)
        self.refresh_coordinates()

    @property
    def animation(self) -> CameraAnimation | None:
        return self.strip.animation

    @property
    def hit(self) -> Hit | None:
        """Finds where a free camera points on the terrain; set by the owner."""
        return self.strip.hit

    @hit.setter
    def hit(self, hit: Hit | None) -> None:
        self.strip.hit = hit

    def set_animation(self, animation: CameraAnimation | None) -> None:
        self.strip.set_animation(animation)
        enabled = animation is not None
        for widget in (self.frame_box, self.play_button, self.scale_button):
            widget.setEnabled(enabled)
        self.frame_box.blockSignals(True)
        self.frame_box.setMaximum(self.strip.last_frame)
        self.frame_box.blockSignals(False)
        self.refresh_coordinates()

    def set_frame(self, frame: int) -> None:
        self.strip.set_frame(frame)
        self.frame_box.blockSignals(True)
        self.frame_box.setValue(frame)
        self.frame_box.blockSignals(False)
        self.refresh_coordinates()

    def set_primary(self, ref: KeyRef | None) -> None:
        self.strip.set_primary(ref)

    def _frame_box_changed(self, frame: int) -> None:
        self.frame_requested.emit(frame)

    def step_key(self, direction: int) -> None:
        """Go to the first or last frame (±2), or the previous or next key (±1)."""
        if direction == -2:
            self.frame_requested.emit(0)
        elif direction == 2:
            self.frame_requested.emit(self.strip.last_frame)
        else:
            frame = neighbour_key(self.animation, self.strip.frame, direction)
            if frame is not None:
                self.frame_requested.emit(frame)

    def toggle(self, ref: KeyRef) -> None:
        self.strip.toggle(ref)

    def _strip_changed(self) -> None:
        selection = frozenset(self.strip.selection)
        if selection != self._shown_selection:
            self._shown_selection = selection
            self.selection_changed.emit()
        self.selection_label.setText(selection_text(self.strip.selection))
        strip = self.strip
        most = max(round(strip.content_width() - strip.strip_width()), 0)
        self.scrollbar.blockSignals(True)
        self.scrollbar.setRange(0, most)
        self.scrollbar.setPageStep(max(round(strip.strip_width()), 1))
        self.scrollbar.setValue(round(strip.scale.offset * strip.scale.pixels_per_frame))
        self.scrollbar.blockSignals(False)
        # Only there when zoomed in past the strip's width: a bar that cannot move is clutter.
        self.scrollbar.setVisible(most > 0)
        if hasattr(self, "camera_boxes"):
            self.refresh_coordinates()

    def scale_time(self, factor: float, whole: bool) -> str | None:
        """Scale the selection, or the whole animation, by `factor`; why not, or None when done."""
        problem = self.strip.scale_all(factor) if whole else self.strip.scale_selection(factor)
        if problem is not None:
            self.status(problem)
        return problem

    def ask_scale(self) -> None:
        if self.animation is None:
            return
        dialog = ScaleTimeDialog(self.animation.num_frames, self.strip.selection_span(), self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.scale_time(dialog.factor, dialog.whole)
