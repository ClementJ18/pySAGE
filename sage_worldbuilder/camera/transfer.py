"""Moving camera keys between places: copied and pasted between frames and animations, a whole
animation converted from free to look-at or back, and a key made into a named camera or keyed from
one.

All of it goes through the **full pose** of a frame (`full_pose`): where the camera stands, both its
rotation and what it looks at, its roll and its field of view. A free animation stores only the
rotation, so what it looks at is where it points, on the terrain when a `Hit` finds it; a look-at
animation stores only the point, so its rotation is the one facing that point, rolled by the key's
roll. A key built from a full pose (`camera_key`) suits either kind of animation.

**Copying** keeps each key's track, its frame relative to the first key copied, its interpolation
and the full pose (camera keys) or point (look-at keys). **Pasting** puts them at a frame, replacing
keys already there and lengthening the animation when they run past its end. Into the other kind of
animation the shot is kept: camera keys pasted into a look-at animation from a free one also key
what the camera looked at, and look-at keys pasted into a free animation are dropped (the camera
keys carry their facing).

**Converting** keeps the name, length and start offset, so scripts that play the animation keep
playing it. Free to look-at keys the camera at its keys' frames and the look-at point at the same
frames; look-at to free keys the camera at every frame either track had a key, so the look-at
point's motion between camera keys survives at its keys. Between keys the two kinds interpolate
differently (a rotation turns, a look-at point slides), so the shot is the same at the keys and
close between them.

**Named cameras** do not store a position: one is a look-at point on the ground, angles and a
zoom (see `named`), so a key made into one keeps what it looks at and from where, and a key taken
from one stands where the 3D view's Go To would put the camera.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from sage_map.assets.camera_animation_list import (
    CameraAnimation,
    FreeCameraAnimationCameraFrame,
    FreeCameraAnimationFrameData,
    LookAtCameraAnimationCameraFrame,
    LookAtCameraAnimationFrameData,
    LookAtCameraAnimationLookAtFrame,
)
from sage_map.assets.named_cameras import NamedCamera
from sage_map.map import Map
from sage_worldbuilder.camera.keys import CAMERA_KEY, LOOK_KEY
from sage_worldbuilder.camera.named import (
    CAMERAS,
    FREE,
    LOOK,
    SPLINE,
    Pose,
    SetKey,
    Vec3,
    camera_keys,
    evaluate,
    look_at_keys,
    named_camera_from_view,
    named_camera_view,
    pose_axes,
    pose_view,
    rotation_angles,
    rotation_for,
    view_pose,
)
from sage_worldbuilder.camera.timeline import Hit, KeyRef, key_index
from sage_worldbuilder.commands.base import Command, CompositeCommand, SetAttribute
from sage_worldbuilder.commands.edits import InsertItem, ReplaceItem

__all__ = [
    "ClipKey",
    "KeyClip",
    "Paste",
    "camera_key",
    "convert_command",
    "converted",
    "copy_keys",
    "full_pose",
    "key_from_named_command",
    "named_camera_command",
    "paste_keys",
    "unique_camera_name",
]


def _vec(values: Iterable[float]) -> Vec3:
    x, y, z = (float(v) for v in values)
    return (x, y, z)


def full_pose(animation: CameraAnimation, frame: float, hit: Hit | None = None) -> Pose | None:
    """The camera's pose at a frame with everything filled in: its rotation and what it looks at
    both, and its roll. None for an animation without keys."""
    pose = evaluate(animation, frame)
    if pose is None:
        return None
    forward, _up = pose_axes(pose)
    if pose.rotation is not None:
        target = None
        if hit is not None:
            target = hit(pose.position, _vec(forward))
        if target is None:
            target = pose_view(pose).target
        roll = rotation_angles(pose.rotation)[2]
        return Pose(pose.position, _vec(target), pose.rotation, roll, pose.fov)
    yaw = math.atan2(forward[0], forward[1])
    pitch = math.asin(max(-1.0, min(1.0, -float(forward[2]))))
    rotation = rotation_for(yaw, pitch, pose.roll)
    return Pose(pose.position, pose.target, rotation, pose.roll, pose.fov)


def camera_key(kind: str, frame: int, method: str, pose: Pose) -> Any:
    """A camera key for an animation of `kind` from a full pose."""
    if kind == FREE:
        rotation = pose.rotation if pose.rotation is not None else (0.0, 0.0, 0.0, 1.0)
        return FreeCameraAnimationCameraFrame(frame, method, pose.position, rotation, pose.fov)
    return LookAtCameraAnimationCameraFrame(frame, method, pose.position, pose.roll, pose.fov)


@dataclass(frozen=True)
class ClipKey:
    """One copied key: its track, its frame after the first copied key's, its interpolation, and
    the full pose (a camera key) or the point (a look-at key)."""

    kind: str
    offset: int
    interpolation: str
    pose: Pose | None = None
    point: Vec3 | None = None


@dataclass(frozen=True)
class KeyClip:
    """Copied keys, and the kind of animation they came from."""

    source: str
    keys: tuple[ClipKey, ...]

    @property
    def length(self) -> int:
        """How many frames the keys span, the first and last included."""
        return max((key.offset for key in self.keys), default=0) + 1

    def describe(self) -> str:
        count = len(self.keys)
        return "1 key" if count == 1 else f"{count} keys"


def copy_keys(
    animation: CameraAnimation, refs: Iterable[KeyRef], hit: Hit | None = None
) -> KeyClip | None:
    """The keys named, copied; None when none of them is there."""
    found: list[tuple[str, int, Any]] = []
    for ref in refs:
        index = key_index(animation, ref)
        if index is None:
            continue
        track = camera_keys(animation) if ref[0] == CAMERA_KEY else look_at_keys(animation)
        found.append((ref[0], ref[1], track[index]))
    if not found:
        return None
    first = min(frame for _kind, frame, _key in found)
    clipped: list[ClipKey] = []
    for kind, frame, key in sorted(found, key=lambda item: (item[1], item[0])):
        method = str(key.interpolation_type)
        if kind == CAMERA_KEY:
            pose = full_pose(animation, frame, hit)
            assert pose is not None  # the animation has this camera key
            # The key's own values, which a full pose evaluated at its frame already has, read
            # straight from the key so no rounding creeps in.
            pose = Pose(
                _vec(key.position),
                pose.target,
                tuple(key.rotation) if animation.animation_type == FREE else pose.rotation,  # type: ignore[arg-type]
                pose.roll,
                float(key.fov),
            )
            clipped.append(ClipKey(kind, frame - first, method, pose=pose))
        else:
            clipped.append(ClipKey(kind, frame - first, method, point=_vec(key.look_at_point)))
    return KeyClip(animation.animation_type, tuple(clipped))


@dataclass(frozen=True)
class Paste:
    """What a paste comes to: the command (None when refused or nothing lands), why not, and how
    many keys had nowhere to go."""

    command: Command | None
    problem: str | None = None
    dropped: int = 0


def paste_keys(animation: CameraAnimation, clip: KeyClip, frame: int) -> Paste:
    """Paste copied keys with the first at `frame`."""
    if frame < 0:
        return Paste(None, "Keys cannot be pasted before frame 0.")
    kind = animation.animation_type
    across = clip.source != kind
    commands: list[Command] = []
    dropped = 0
    last = frame
    looked: set[int] = set()
    for clipped in clip.keys:
        at = frame + clipped.offset
        if clipped.kind == LOOK_KEY:
            if kind == FREE or clipped.point is None:
                dropped += 1
                continue
            looked.add(at)
    for clipped in clip.keys:
        at = frame + clipped.offset
        if clipped.kind == CAMERA_KEY and clipped.pose is not None:
            key = camera_key(kind, at, clipped.interpolation, clipped.pose)
            commands.append(SetKey(camera_keys(animation), key, "Paste Keys"))
            last = max(last, at)
            target = clipped.pose.target
            if kind == LOOK and across and at not in looked and target is not None:
                point = LookAtCameraAnimationLookAtFrame(at, clipped.interpolation, target)
                commands.append(SetKey(look_at_keys(animation), point, "Paste Keys"))
        elif clipped.kind == LOOK_KEY and at in looked and clipped.point is not None:
            point = LookAtCameraAnimationLookAtFrame(at, clipped.interpolation, clipped.point)
            commands.append(SetKey(look_at_keys(animation), point, "Paste Keys"))
            last = max(last, at)
    if not commands:
        return Paste(None, "A free animation has no look-at keys to paste into.", dropped)
    if last >= animation.num_frames:
        commands.insert(0, SetAttribute(animation, "num_frames", last + 1, CAMERAS, "Paste Keys"))
    return Paste(CompositeCommand("Paste Keys", commands), None, dropped)


def converted(animation: CameraAnimation, hit: Hit | None = None) -> CameraAnimation:
    """The animation as the other kind, with the same name, length and start offset."""
    if animation.animation_type == FREE:
        cameras: list[LookAtCameraAnimationCameraFrame] = []
        looks: list[LookAtCameraAnimationLookAtFrame] = []
        for key in camera_keys(animation):
            pose = full_pose(animation, key.frame_index, hit)
            assert pose is not None and pose.target is not None
            method = str(key.interpolation_type)
            cameras.append(
                LookAtCameraAnimationCameraFrame(
                    int(key.frame_index), method, _vec(key.position), pose.roll, float(key.fov)
                )
            )
            looks.append(
                LookAtCameraAnimationLookAtFrame(int(key.frame_index), method, pose.target)
            )
        frame_data: Any = LookAtCameraAnimationFrameData(cameras, looks)
        kind = LOOK
    else:
        track = camera_keys(animation)
        by_frame = {int(key.frame_index): key for key in track}
        frames = sorted({*by_frame, *(int(key.frame_index) for key in look_at_keys(animation))})
        free: list[FreeCameraAnimationCameraFrame] = []
        for frame in frames:
            pose = full_pose(animation, frame)
            if pose is None:
                continue
            own = by_frame.get(frame)
            if own is not None:
                method = str(own.interpolation_type)
            else:
                before = [key for key in track if key.frame_index <= frame]
                method = str((before[-1] if before else track[0]).interpolation_type)
            free.append(camera_key(FREE, frame, method, pose))
        frame_data = FreeCameraAnimationFrameData(free)
        kind = FREE
    return CameraAnimation(
        kind, animation.name, animation.num_frames, animation.start_offset, frame_data
    )


def convert_command(map: Map, animation: CameraAnimation, hit: Hit | None = None) -> Command:
    """Replace the animation in the map's list with its conversion, as one undo entry."""
    chunk = map.camera_animation_list
    listed = chunk.animations if chunk is not None else []
    index = next((i for i, each in enumerate(listed) if each is animation), None)
    if index is None:
        raise ValueError("the animation is not on the map")
    to = "Free" if animation.animation_type == LOOK else "Look-at"
    label = f"Convert to {to} Animation"
    return ReplaceItem(listed, index, converted(animation, hit), CAMERAS, label)


def unique_camera_name(map: Map, base: str) -> str:
    """`base`, or `base 2`, `base 3`, ... for the first no named camera has."""
    cameras = map.named_cameras.cameras if map.named_cameras is not None else []
    taken = {camera.name.lower() for camera in cameras}
    if base.lower() not in taken:
        return base
    number = 2
    while f"{base} {number}".lower() in taken:
        number += 1
    return f"{base} {number}"


def named_camera_command(
    map: Map, animation: CameraAnimation, frame: int, hit: Hit | None = None
) -> tuple[Command | None, NamedCamera | None]:
    """A new named camera showing what the animation's camera sees on a frame, named for the
    animation and frame; `(None, None)` for an animation without keys or a map without the named
    cameras chunk."""
    pose = full_pose(animation, frame, hit)
    if pose is None or map.named_cameras is None:
        return None, None
    name = unique_camera_name(map, f"{animation.name} frame {frame}")
    camera = named_camera_from_view(map, name, pose_view(pose))
    camera.roll = pose.roll
    listed = map.named_cameras.cameras
    return InsertItem(listed, len(listed), camera, CAMERAS, "Named Camera from Key"), camera


def key_from_named_command(
    map: Map, animation: CameraAnimation, frame: int, camera: NamedCamera
) -> Command:
    """Key the animation on a frame where a named camera looks from: the camera key, and for a
    look-at animation the look-at key on the camera's point."""
    view = named_camera_view(map, camera)
    seen = view_pose(view)
    forward = view.forward
    yaw = math.atan2(forward[0], forward[1])
    pitch = math.asin(max(-1.0, min(1.0, -float(forward[2]))))
    roll = float(camera.roll)
    pose = Pose(seen.position, seen.target, rotation_for(yaw, pitch, roll), roll, seen.fov)
    track = camera_keys(animation)
    before = [key for key in track if key.frame_index <= frame]
    method = str(before[-1].interpolation_type) if before else SPLINE
    commands: list[Command] = [
        SetKey(
            track,
            camera_key(animation.animation_type, frame, method, pose),
            "Key from Named Camera",
        )
    ]
    if animation.animation_type == LOOK and pose.target is not None:
        looks = look_at_keys(animation)
        earlier = [key for key in looks if key.frame_index <= frame]
        look_method = str(earlier[-1].interpolation_type) if earlier else method
        commands.append(
            SetKey(
                looks,
                LookAtCameraAnimationLookAtFrame(frame, look_method, pose.target),
                "Key from Named Camera",
            )
        )
    if frame >= animation.num_frames:
        lengthen = SetAttribute(
            animation, "num_frames", frame + 1, CAMERAS, "Key from Named Camera"
        )
        commands.insert(0, lengthen)
    return CompositeCommand("Key from Named Camera", commands)
