"""A camera animation's keys laid out in time, the way WorldBuilder's animation timeline shows
them, and the edits made there: moving keys to other frames and scaling them in time.

Each track (the camera's keys, and a look-at animation's look-at keys) is a row of keys at their
frames. A key in the timeline is named by its track and frame, `(kind, frame)`: a track holds at
most one key per frame, and unlike a key's index in its track, the pair stays meaningful while the
keys are re-sorted under a drag.

Moving and scaling both come down to giving some keys new frames (`moved_frames`,
`scaled_frames`), checked by `retime_error` and made by one `RetimeKeys` command. What is refused:
the key at frame 0 leaving it (every corpus track starts with one, and `delete_key` keeps it too),
two keys of a track landing on one frame, and a key landing past the animation's last frame.
Scaling the whole animation (`scale_animation`) scales its length with its keys.

Coordinates are typed for a frame: where the camera stands (`camera_position_command`) and what it
looks at (`look_at_command`), each moving the key at that frame or setting one there. A free
animation stores no look-at point, only the camera's facing: its look-at point is where the camera
points, on the terrain when a `Hit` finds it (`look_point`), and typing one turns the camera to
face it.

`TimelineScale` turns frames into pixels and back and picks the ruler's ticks; it knows nothing of
Qt, so the widget and the tests share it.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Mapping, MutableSequence, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import numpy as np

from sage_map.assets.camera_animation_list import CameraAnimation
from sage_worldbuilder.camera.keys import CAMERA_KEY, LOOK_KEY, SetCameraValue
from sage_worldbuilder.camera.named import (
    CAMERAS,
    FREE,
    LOOK,
    Pose,
    Vec3,
    camera_keys,
    evaluate,
    look_at_keys,
    look_rotation,
    pose_axes,
    pose_view,
    set_camera_key,
    set_interpolation,
    set_look_at_key,
)
from sage_worldbuilder.changes import Change
from sage_worldbuilder.commands.base import Command, CompositeCommand, SetAttribute
from sage_worldbuilder.commands.edits import RemoveItem

if TYPE_CHECKING:
    from sage_worldbuilder.document import MapDocument

__all__ = [
    "Hit",
    "KeyRef",
    "RetimeKeys",
    "TimelineKey",
    "TimelineScale",
    "camera_position_command",
    "delete_keys_command",
    "interpolation_command",
    "key_index",
    "look_at_command",
    "look_point",
    "moved_frames",
    "neighbour_key",
    "retime_command",
    "retime_error",
    "scale_animation",
    "scaled_frames",
    "selection_text",
    "timeline_keys",
    "tracks",
]

# A key in the timeline: its track's kind (CAMERA_KEY or LOOK_KEY) and its frame.
KeyRef = tuple[str, int]
# Where a ray from a point along a direction first meets the terrain, or None when it misses.
Hit = Callable[[Vec3, Vec3], "Vec3 | None"]


@dataclass(frozen=True)
class TimelineKey:
    """One key as the timeline draws it."""

    kind: str
    frame: int
    interpolation: str
    # Its place in its track.
    index: int

    @property
    def ref(self) -> KeyRef:
        return (self.kind, self.frame)


def tracks(animation: CameraAnimation) -> list[tuple[str, MutableSequence[Any]]]:
    """The animation's tracks as `(kind, keys)`: the look-at track (a look-at animation only),
    then the camera's, top to bottom as the timeline shows them."""
    listed: list[tuple[str, MutableSequence[Any]]] = []
    if animation.animation_type == LOOK:
        listed.append((LOOK_KEY, look_at_keys(animation)))
    listed.append((CAMERA_KEY, camera_keys(animation)))
    return listed


def _track(animation: CameraAnimation, kind: str) -> MutableSequence[Any]:
    return camera_keys(animation) if kind == CAMERA_KEY else look_at_keys(animation)


def timeline_keys(animation: CameraAnimation | None) -> list[TimelineKey]:
    """Every key of an animation, track by track."""
    if animation is None:
        return []
    return [
        TimelineKey(kind, int(key.frame_index), str(key.interpolation_type), index)
        for kind, track in tracks(animation)
        for index, key in enumerate(track)
    ]


def key_index(animation: CameraAnimation, ref: KeyRef) -> int | None:
    """Where a key sits in its track, or None when its track has no key at that frame."""
    kind, frame = ref
    return next(
        (i for i, key in enumerate(_track(animation, kind)) if key.frame_index == frame), None
    )


def _existing(animation: CameraAnimation, refs: Iterable[KeyRef]) -> list[KeyRef]:
    return [ref for ref in refs if key_index(animation, ref) is not None]


def moved_frames(refs: Iterable[KeyRef], delta: int) -> dict[KeyRef, int]:
    """Where keys go moved `delta` frames along."""
    return {ref: ref[1] + delta for ref in refs}


def _round(value: float) -> int:
    return math.floor(value + 0.5)


def scaled_frames(refs: Iterable[KeyRef], anchor: float, factor: float) -> dict[KeyRef, int]:
    """Where keys go scaled in time by `factor` about the frame `anchor`, to the nearest frame."""
    return {ref: _round(anchor + (ref[1] - anchor) * factor) for ref in refs}


def retime_error(
    animation: CameraAnimation, targets: Mapping[KeyRef, int], length: int | None = None
) -> str | None:
    """Why the keys cannot go to the frames `targets` gives them, or None when they can.

    `length` is the animation's length once the edit is made (its own by default)."""
    last = (animation.num_frames if length is None else length) - 1
    for kind, track in tracks(animation):
        moving = {frame: to for (k, frame), to in targets.items() if k == kind}
        if not moving:
            continue
        frames = [int(key.frame_index) for key in track]
        if any(frame not in frames for frame in moving):
            return "A key being moved is no longer there."
        if moving.get(0, 0) != 0:
            return "The key at frame 0 stays at frame 0."
        landed = [moving.get(frame, frame) for frame in frames]
        if min(landed) < 0:
            return "A key cannot go before frame 0."
        if max(landed) > last:
            return f"A key cannot go past the animation's last frame ({last})."
        if len(set(landed)) != len(landed):
            return "Two keys would land on the same frame."
    return None


class RetimeKeys(Command):
    """Give keys new frames, keeping each track in frame order.

    A drag in the timeline pushes one of these a step, and they merge while the drag is open, so
    the whole drag is one undo entry; `closed` ends it, as on `SetCameraValue`."""

    def __init__(
        self,
        moves: Sequence[tuple[MutableSequence[Any], Any, int]],
        label: str = "Move Keys",
    ) -> None:
        # (track, key, new frame) for each key moved.
        self.moves = list(moves)
        self.label = label
        self.closed = False
        # The tracks as they stood before the first step, and the frames the keys had.
        self._orders: list[tuple[MutableSequence[Any], list[Any]]] = []
        self._frames: list[tuple[Any, int]] = []
        self._done = False

    def do(self, document: MapDocument) -> None:
        if not self._done:
            seen: list[MutableSequence[Any]] = []
            for track, _key, _frame in self.moves:
                if not any(track is other for other in seen):
                    seen.append(track)
            self._orders = [(track, list(track)) for track in seen]
            self._frames = [(key, int(key.frame_index)) for _track, key, _frame in self.moves]
            self._done = True
        self._apply()

    def _apply(self) -> None:
        for _track, key, frame in self.moves:
            key.frame_index = frame
        for track, _order in self._orders:
            track[:] = sorted(track, key=lambda key: key.frame_index)

    def undo(self, document: MapDocument) -> None:
        for key, frame in self._frames:
            key.frame_index = frame
        for track, order in self._orders:
            track[:] = order

    def changes(self) -> tuple[Change, ...]:
        return (CAMERAS,)

    def merge(self, following: Command) -> bool:
        if (
            self.closed
            or not isinstance(following, RetimeKeys)
            or following.label != self.label
            or {id(key) for _t, key, _f in following.moves}
            != {id(key) for _t, key, _f in self.moves}
        ):
            return False
        self.moves = following.moves
        return True


def retime_command(
    animation: CameraAnimation, targets: Mapping[KeyRef, int], label: str = "Move Keys"
) -> RetimeKeys | None:
    """The command giving keys their new frames; check `retime_error` first. None when a key
    named is not in its track."""
    moves = []
    for (kind, frame), to in targets.items():
        track = _track(animation, kind)
        index = key_index(animation, (kind, frame))
        if index is None:
            return None
        moves.append((track, track[index], int(to)))
    return RetimeKeys(moves, label)


def scale_animation(animation: CameraAnimation, factor: float) -> tuple[Command | None, str | None]:
    """Scale a whole animation in time about frame 0: every key, and its length.

    Returns `(command, None)`, or `(None, why not)`."""
    if factor <= 0:
        return None, "The scale must be above zero."
    keys = timeline_keys(animation)
    targets = scaled_frames((key.ref for key in keys), 0.0, factor)
    last = max(targets.values(), default=0)
    length = max(_round((animation.num_frames - 1) * factor) + 1, last + 1, 1)
    problem = retime_error(animation, targets, length)
    if problem is not None:
        return None, problem
    commands: list[Command] = []
    if length != animation.num_frames:
        commands.append(
            SetAttribute(animation, "num_frames", length, CAMERAS, "Scale Animation Time")
        )
    retime = retime_command(animation, targets, "Scale Animation Time")
    if retime is not None:
        commands.append(retime)
    return CompositeCommand("Scale Animation Time", commands), None


def delete_keys_command(
    animation: CameraAnimation, refs: Iterable[KeyRef]
) -> tuple[Command | None, str | None]:
    """Remove keys; the key at frame 0 stays. Returns `(command, None)`, or `(None, why not)`."""
    refs = _existing(animation, refs)
    if any(frame == 0 for _kind, frame in refs):
        return None, "The key at frame 0 cannot be removed."
    if not refs:
        return None, "No key is selected."
    removals: list[Command] = []
    for kind, track in tracks(animation):
        indices = sorted(
            (key_index(animation, ref) for ref in refs if ref[0] == kind),
            key=lambda i: -(i or 0),
        )
        removals += [RemoveItem(track, i, CAMERAS, "Delete Keys") for i in indices if i is not None]
    return CompositeCommand("Delete Keys", removals), None


def interpolation_command(
    animation: CameraAnimation, refs: Iterable[KeyRef], method: str
) -> Command | None:
    """Set the interpolation of keys; None when none of them changes."""
    commands: list[Command] = []
    for ref in _existing(animation, refs):
        key = _track(animation, ref[0])[key_index(animation, ref) or 0]
        if key.interpolation_type != method:
            commands.append(set_interpolation(key, method))
    return CompositeCommand("Set Interpolation", commands) if commands else None


def neighbour_key(animation: CameraAnimation | None, frame: int, direction: int) -> int | None:
    """The frame of the nearest key of any track after `frame` (direction 1) or before it (-1)."""
    frames = {key.frame for key in timeline_keys(animation)}
    if direction > 0:
        return min((f for f in frames if f > frame), default=None)
    return max((f for f in frames if f < frame), default=None)


def selection_text(refs: Iterable[KeyRef]) -> str:
    """What is selected, in words: "Camera key, frame 40", or "3 keys, frames 10-60"."""
    refs = sorted(refs, key=lambda ref: (ref[1], ref[0]))
    if not refs:
        return ""
    if len(refs) == 1:
        kind, frame = refs[0]
        return f"{'Camera' if kind == CAMERA_KEY else 'Look-at'} key, frame {frame}"
    first, last = refs[0][1], refs[-1][1]
    span = f"frame {first}" if first == last else f"frames {first}–{last}"
    return f"{len(refs)} keys, {span}"


# Ruler steps, in frames: a tick every so many frames, from one up.
_STEPS = (1, 2, 5)


def _step(minimum_frames: float) -> int:
    """The smallest 1, 2, 5, 10, 20, 50, ... step no shorter than `minimum_frames`."""
    scale = 1
    while True:
        for base in _STEPS:
            if base * scale >= minimum_frames:
                return base * scale
        scale *= 10


@dataclass
class TimelineScale:
    """Frames to pixels and back along the timeline, measured from the left of its strip."""

    pixels_per_frame: float = 8.0
    # The frame at the left edge (scrolled), possibly between frames.
    offset: float = 0.0

    MIN_PIXELS_PER_FRAME = 0.05
    MAX_PIXELS_PER_FRAME = 64.0
    # Ruler spacing on screen: minor ticks no closer than this, labelled ones no closer than that.
    MINOR_PIXELS = 5.0
    MAJOR_PIXELS = 60.0

    def x(self, frame: float) -> float:
        return (frame - self.offset) * self.pixels_per_frame

    def frame(self, x: float) -> float:
        return x / self.pixels_per_frame + self.offset

    def nearest(self, x: float) -> int:
        return _round(self.frame(x))

    def zoom(self, factor: float, anchor_x: float = 0.0) -> None:
        """Zoom by `factor`, keeping the frame under `anchor_x` where it is."""
        under = self.frame(anchor_x)
        self.pixels_per_frame = min(
            max(self.pixels_per_frame * factor, self.MIN_PIXELS_PER_FRAME),
            self.MAX_PIXELS_PER_FRAME,
        )
        self.offset = under - anchor_x / self.pixels_per_frame

    def fit(self, frames: int, width: float) -> None:
        """Show frames 0 to `frames - 1` across `width` pixels."""
        self.pixels_per_frame = min(
            max(width / max(frames - 1, 1), self.MIN_PIXELS_PER_FRAME), self.MAX_PIXELS_PER_FRAME
        )
        self.offset = 0.0

    def ticks(self) -> tuple[int, int]:
        """The ruler's minor and labelled steps, in frames; the labelled is a multiple of the
        minor."""
        minor = _step(self.MINOR_PIXELS / self.pixels_per_frame)
        major = _step(max(self.MAJOR_PIXELS / self.pixels_per_frame, minor))
        while major % minor:
            major = _step(major + 1)
        return minor, major


def _key_at(track: Sequence[Any], frame: int) -> Any | None:
    return next((key for key in track if key.frame_index == frame), None)


def look_point(animation: CameraAnimation, frame: int, hit: Hit | None = None) -> Vec3 | None:
    """What the camera looks at on a frame: a look-at animation's look-at point, or for a free
    one where the camera points (on the terrain when `hit` finds it). None without keys."""
    pose = evaluate(animation, frame)
    if pose is None:
        return None
    if pose.target is not None:
        return pose.target
    if hit is not None:
        forward = pose_axes(pose)[0]
        found = hit(pose.position, (float(forward[0]), float(forward[1]), float(forward[2])))
        if found is not None:
            return found
    return pose_view(pose).target


def _with(pose: Pose, position: Vec3 | None = None, rotation: Any = None) -> Pose:
    return Pose(
        position if position is not None else pose.position,
        pose.target,
        rotation if rotation is not None else pose.rotation,
        pose.roll,
        pose.fov,
    )


def camera_position_command(
    animation: CameraAnimation, frame: int, position: Vec3
) -> Command | None:
    """Put the camera at a position on a frame: moving its key there, or keying it there with the
    pose it has on that frame. None when nothing changes or the animation has no camera key."""
    place = (float(position[0]), float(position[1]), float(position[2]))
    key = _key_at(camera_keys(animation), frame)
    if key is not None:
        if tuple(key.position) == place:
            return None
        return SetCameraValue(key, "position", place, "Move Camera Key")
    pose = evaluate(animation, frame)
    if pose is None:
        return None
    return set_camera_key(animation, frame, _with(pose, position=place))


def look_at_command(
    animation: CameraAnimation, frame: int, point: Vec3
) -> tuple[Command | None, str | None]:
    """Make the camera look at a point on a frame. A look-at animation moves its look-at key there
    or keys one; a free animation turns its camera key there (or keys one) to face the point.

    Returns `(command, None)`, `(None, None)` when nothing changes, or `(None, why not)`."""
    place = (float(point[0]), float(point[1]), float(point[2]))
    if animation.animation_type != FREE:
        key = _key_at(look_at_keys(animation), frame)
        if key is not None:
            if tuple(key.look_at_point) == place:
                return None, None
            return SetCameraValue(key, "look_at_point", place, "Move Look-at Point"), None
        return set_look_at_key(animation, frame, place), None
    pose = evaluate(animation, frame)
    if pose is None:
        return None, "The animation has no camera key."
    facing = np.asarray(place) - np.asarray(pose.position, dtype=np.float64)
    if float(np.linalg.norm(facing)) < 1e-6:
        return None, "The camera cannot look at the point it stands on."
    rotation = look_rotation(facing)
    key = _key_at(camera_keys(animation), frame)
    if key is not None:
        if tuple(key.rotation) == rotation:
            return None, None
        return SetCameraValue(key, "rotation", rotation, "Aim Camera Key"), None
    return set_camera_key(animation, frame, _with(pose, rotation=rotation)), None
