"""The camera timeline's model: keys named by track and frame, moving and scaling them in time
(what is refused, one undo entry per drag), deleting and re-interpolating a selection, and the
frame-to-pixel scale with its ruler ticks."""

import math

import pytest

from sage_map.assets.camera_animation_list import CameraAnimationList
from sage_map.assets.named_cameras import NamedCameras
from sage_map.map import Map
from sage_worldbuilder import MapDocument

np = pytest.importorskip("numpy", reason="the [worldbuilder] extra (numpy) is not installed")

from sage_worldbuilder.camera.keys import CAMERA_KEY, LOOK_KEY  # noqa: E402
from sage_worldbuilder.camera.named import (  # noqa: E402  # noqa: E402
    FREE,
    LINEAR,
    LOOK,
    Pose,
    add_animation,
    camera_keys,
    evaluate,
    look_at_keys,
    new_animation,
    pose_axes,
    set_camera_key,
    set_look_at_key,
)
from sage_worldbuilder.camera.timeline import (  # noqa: E402
    TimelineScale,
    camera_position_command,
    delete_keys_command,
    interpolation_command,
    key_index,
    look_at_command,
    look_point,
    moved_frames,
    neighbour_key,
    retime_command,
    retime_error,
    scale_animation,
    scaled_frames,
    selection_text,
    timeline_keys,
)

POSE = Pose((0.0, 0.0, 100.0), (50.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), 0.0, math.radians(50))


def keyed(kind=FREE, frames=(0, 10, 20), length=31, look_frames=()):
    map = Map()
    map.named_cameras = NamedCameras(version=2, cameras=[], start_pos=0, end_pos=0)
    map.camera_animation_list = CameraAnimationList(
        version=3, animations=[], start_pos=0, end_pos=0
    )
    document = MapDocument(map)
    animation = new_animation(map, kind, POSE)
    animation.num_frames = length
    document.execute(add_animation(map, animation))
    for frame in frames:
        if frame:
            moved = Pose((float(frame), 0.0, 100.0), POSE.target, POSE.rotation, 0.0, POSE.fov)
            document.execute(set_camera_key(animation, frame, moved))
    for frame in look_frames:
        document.execute(set_look_at_key(animation, frame, (float(frame), 5.0, 0.0)))
    return document, animation


def frames(animation):
    return [key.frame_index for key in camera_keys(animation)]


def test_keys_are_listed_by_track_and_frame():
    _document, animation = keyed(LOOK, look_frames=(5,))
    keys = timeline_keys(animation)
    assert [key.ref for key in keys] == [
        (LOOK_KEY, 0),
        (LOOK_KEY, 5),
        (CAMERA_KEY, 0),
        (CAMERA_KEY, 10),
        (CAMERA_KEY, 20),
    ]
    assert key_index(animation, (CAMERA_KEY, 20)) == 2
    assert key_index(animation, (CAMERA_KEY, 21)) is None
    _document, free = keyed(FREE)
    assert {key.kind for key in timeline_keys(free)} == {CAMERA_KEY}


def test_moving_keys_past_another_resorts_the_track_and_undoes():
    document, animation = keyed()
    key_at_10 = camera_keys(animation)[1]
    targets = moved_frames([(CAMERA_KEY, 10)], 15)
    assert retime_error(animation, targets) is None
    document.execute(retime_command(animation, targets))
    assert frames(animation) == [0, 20, 25]
    assert camera_keys(animation)[2] is key_at_10
    document.stack.undo()
    assert frames(animation) == [0, 10, 20] and camera_keys(animation)[1] is key_at_10
    document.stack.redo()
    assert frames(animation) == [0, 20, 25]


@pytest.mark.parametrize(
    ("targets", "problem"),
    [
        ({(CAMERA_KEY, 0): 3}, "frame 0 stays"),
        ({(CAMERA_KEY, 10): 20}, "same frame"),
        ({(CAMERA_KEY, 20): 31}, "past the animation's last frame"),
        ({(CAMERA_KEY, 10): -1}, "before frame 0"),
        ({(CAMERA_KEY, 11): 12}, "no longer there"),
    ],
)
def test_moves_that_break_the_track_are_refused(targets, problem):
    _document, animation = keyed()
    assert problem in retime_error(animation, targets)


def test_keys_moving_together_may_pass_through_each_others_frames():
    _document, animation = keyed()
    assert retime_error(animation, moved_frames([(CAMERA_KEY, 10), (CAMERA_KEY, 20)], 10)) is None


def test_a_drag_is_one_undo_entry_until_closed():
    document, animation = keyed()
    first = retime_command(animation, {(CAMERA_KEY, 10): 12})
    document.execute(first)
    document.execute(retime_command(animation, {(CAMERA_KEY, 12): 14}))
    document.execute(retime_command(animation, {(CAMERA_KEY, 14): 16}))
    assert frames(animation) == [0, 16, 20]
    first.closed = True
    document.execute(retime_command(animation, {(CAMERA_KEY, 16): 18}))
    document.stack.undo()
    assert frames(animation) == [0, 16, 20]
    document.stack.undo()
    assert frames(animation) == [0, 10, 20]


def test_keys_scale_about_an_anchor_to_the_nearest_frame():
    refs = [(CAMERA_KEY, 10), (CAMERA_KEY, 20), (CAMERA_KEY, 25)]
    assert scaled_frames(refs, 10, 1.5) == {
        (CAMERA_KEY, 10): 10,
        (CAMERA_KEY, 20): 25,
        (CAMERA_KEY, 25): 33,  # 32.5 rounds up
    }
    # Squeezed too hard, two keys land on one frame: refused.
    document, animation = keyed(frames=(0, 10, 11, 20))
    squeezed = scaled_frames([(CAMERA_KEY, 10), (CAMERA_KEY, 11), (CAMERA_KEY, 20)], 10, 0.1)
    assert "same frame" in retime_error(animation, squeezed)


def test_the_whole_animation_scales_with_its_length():
    document, animation = keyed(LOOK, look_frames=(15,))
    command, problem = scale_animation(animation, 2.0)
    assert problem is None
    document.execute(command)
    assert animation.num_frames == 61
    assert frames(animation) == [0, 20, 40]
    assert [key.frame_index for key in look_at_keys(animation)] == [0, 30]
    document.stack.undo()
    assert animation.num_frames == 31 and frames(animation) == [0, 10, 20]
    assert [key.frame_index for key in look_at_keys(animation)] == [0, 15]
    # Halving keeps the keys apart and the length past the last of them.
    command, problem = scale_animation(animation, 0.5)
    document.execute(command)
    assert frames(animation) == [0, 5, 10] and animation.num_frames == 16
    assert scale_animation(animation, 0.0)[1] is not None
    _document, crowded = keyed(frames=(0, 1, 2))
    assert "same frame" in scale_animation(crowded, 0.4)[1]


def test_a_selection_is_deleted_but_frame_0_stays():
    document, animation = keyed(frames=(0, 10, 20, 25))
    command, problem = delete_keys_command(animation, [(CAMERA_KEY, 10), (CAMERA_KEY, 25)])
    assert problem is None
    document.execute(command)
    assert frames(animation) == [0, 20]
    document.stack.undo()
    assert frames(animation) == [0, 10, 20, 25]
    assert delete_keys_command(animation, [(CAMERA_KEY, 0), (CAMERA_KEY, 10)])[0] is None


def test_a_selection_is_reinterpolated_together():
    document, animation = keyed()
    command = interpolation_command(animation, [(CAMERA_KEY, 10), (CAMERA_KEY, 20)], LINEAR)
    document.execute(command)
    assert [key.interpolation_type for key in camera_keys(animation)][1:] == [LINEAR, LINEAR]
    assert interpolation_command(animation, [(CAMERA_KEY, 10)], LINEAR) is None


def test_neighbouring_keys_and_selection_text():
    _document, animation = keyed(LOOK, look_frames=(15,))
    assert neighbour_key(animation, 10, 1) == 15
    assert neighbour_key(animation, 10, -1) == 0
    assert neighbour_key(animation, 20, 1) is None
    assert selection_text([(CAMERA_KEY, 40)]) == "Camera key, frame 40"
    assert selection_text([(LOOK_KEY, 5)]) == "Look-at key, frame 5"
    assert selection_text([(CAMERA_KEY, 60), (LOOK_KEY, 10), (CAMERA_KEY, 10)]) == (
        "3 keys, frames 10–60"
    )
    assert selection_text([]) == ""


def test_the_scale_maps_frames_to_pixels_and_picks_ticks():
    scale = TimelineScale(pixels_per_frame=10.0)
    assert scale.x(5) == 50.0 and scale.nearest(54) == 5 and scale.nearest(56) == 6
    scale.zoom(2.0, anchor_x=100.0)
    assert scale.pixels_per_frame == 20.0 and scale.frame(100.0) == pytest.approx(10.0)
    scale.fit(201, 1000.0)
    assert scale.pixels_per_frame == 5.0 and scale.offset == 0.0
    minor, major = scale.ticks()
    assert minor * 5.0 >= TimelineScale.MINOR_PIXELS and major * 5.0 >= TimelineScale.MAJOR_PIXELS
    assert major % minor == 0
    assert TimelineScale(pixels_per_frame=0.1).ticks()[1] >= 600


def test_typing_the_camera_position_moves_its_key_or_keys_the_frame():
    document, animation = keyed()
    document.execute(camera_position_command(animation, 10, (1.0, 2.0, 300.0)))
    assert camera_keys(animation)[1].position == (1.0, 2.0, 300.0)
    assert camera_position_command(animation, 10, (1.0, 2.0, 300.0)) is None
    rotation = evaluate(animation, 15).rotation
    document.execute(camera_position_command(animation, 15, (7.0, 8.0, 9.0)))
    assert frames(animation) == [0, 10, 15, 20]
    key = camera_keys(animation)[2]
    assert key.position == (7.0, 8.0, 9.0)
    assert key.rotation == pytest.approx(rotation)  # keyed with the facing it had there


def test_typing_a_look_at_point_moves_or_sets_the_look_at_key():
    document, animation = keyed(LOOK, look_frames=(10,))
    command, problem = look_at_command(animation, 10, (5.0, 6.0, 7.0))
    document.execute(command)
    assert look_at_keys(animation)[1].look_at_point == (5.0, 6.0, 7.0)
    command, _problem = look_at_command(animation, 25, (50.0, 60.0, 0.0))
    document.execute(command)
    assert [key.frame_index for key in look_at_keys(animation)] == [0, 10, 25]
    assert look_point(animation, 25) == (50.0, 60.0, 0.0)
    assert look_at_command(animation, 25, (50.0, 60.0, 0.0)) == (None, None)


def test_a_free_camera_is_turned_to_face_a_typed_point():
    document, animation = keyed()
    target = (500.0, 300.0, 0.0)
    command, problem = look_at_command(animation, 10, target)
    assert problem is None
    document.execute(command)
    pose = evaluate(animation, 10)
    facing = np.asarray(target) - np.asarray(pose.position)
    assert pose_axes(pose)[0] == pytest.approx(facing / np.linalg.norm(facing))
    # Where it points comes back as the look-at point: on the ground without terrain...
    assert look_point(animation, 10) == pytest.approx(target, abs=1e-6)
    # ...or wherever the terrain is hit.
    assert look_point(animation, 10, lambda origin, direction: (1.0, 2.0, 3.0)) == (1.0, 2.0, 3.0)
    assert look_at_command(animation, 10, pose.position)[1] is not None
    # A frame between keys gets a key of its own.
    command, _problem = look_at_command(animation, 15, target)
    document.execute(command)
    assert frames(animation) == [0, 10, 15, 20]
