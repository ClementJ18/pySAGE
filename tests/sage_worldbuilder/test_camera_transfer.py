"""Moving camera keys about: full poses, copying and pasting keys (within an animation and across
the two kinds), converting an animation to the other kind, named cameras made from a frame and
keyed from, and the onion skin's cameras and their pace."""

import math

import pytest

from sage_map.assets.camera_animation_list import CameraAnimationList
from sage_map.assets.named_cameras import NamedCameras
from sage_map.map import Map
from sage_worldbuilder import MapDocument

np = pytest.importorskip("numpy", reason="the [worldbuilder] extra (numpy) is not installed")

from sage_worldbuilder.camera.keys import CAMERA_KEY, LOOK_KEY, ghosts  # noqa: E402
from sage_worldbuilder.camera.named import (  # noqa: E402
    FREE,
    LINEAR,
    LOOK,
    Pose,
    add_animation,
    camera_keys,
    evaluate,
    look_at_keys,
    look_rotation,
    named_camera_view,
    new_animation,
    pose_axes,
    set_camera_key,
    set_interpolation,
    set_look_at_key,
)
from sage_worldbuilder.camera.transfer import (  # noqa: E402
    convert_command,
    converted,
    copy_keys,
    full_pose,
    key_from_named_command,
    named_camera_command,
    paste_keys,
    unique_camera_name,
)

FOV = math.radians(50)


def document_with(kind, keys, length=41, looks=()):
    """A map with one animation of `kind` keyed at each `(frame, position)` (the first replaces
    frame 0's), and for a look-at animation at each `(frame, point)` of `looks`."""
    map = Map()
    map.named_cameras = NamedCameras(version=2, cameras=[], start_pos=0, end_pos=0)
    map.camera_animation_list = CameraAnimationList(
        version=3, animations=[], start_pos=0, end_pos=0
    )
    document = MapDocument(map)
    first = Pose(keys[0][1], (500.0, 500.0, 0.0), (0.0, 0.0, 0.0, 1.0), 0.0, FOV)
    animation = new_animation(map, kind, first)
    animation.num_frames = length
    document.execute(add_animation(map, animation))
    for frame, position in keys:
        target = (500.0, 500.0, 0.0)
        forward = np.subtract(target, position)
        pose = Pose(position, target, look_rotation(forward), 0.0, FOV)
        document.execute(set_camera_key(animation, frame, pose))
    for frame, point in looks:
        document.execute(set_look_at_key(animation, frame, point))
    return document, animation


def same_view(a, b, places=4):
    """Two poses stand at one place and look the same way, the same way up."""
    assert np.allclose(a.position, b.position, atol=10**-places)
    (fa, ua), (fb, ub) = pose_axes(a), pose_axes(b)
    assert np.allclose(fa, fb, atol=10**-places)
    assert np.allclose(ua, ub, atol=10**-places)


def test_a_full_pose_has_both_a_rotation_and_a_target():
    _document, free = document_with(FREE, [(0, (0.0, 0.0, 300.0)), (20, (100.0, 0.0, 300.0))])
    pose = full_pose(free, 10)
    assert pose.rotation is not None and pose.target is not None
    forward = pose_axes(pose)[0]
    toward = np.subtract(pose.target, pose.position)
    assert np.allclose(forward, toward / np.linalg.norm(toward), atol=1e-6)
    # A hit puts the target where the ray meets the ground.
    hit = full_pose(free, 10, lambda origin, direction: (1.0, 2.0, 3.0))
    assert hit.target == (1.0, 2.0, 3.0)

    _document, look = document_with(LOOK, [(0, (0.0, 0.0, 300.0))], looks=[(0, (50.0, 80.0, 0.0))])
    look.frame_data.camera_frames[0].roll = 0.3
    pose = full_pose(look, 0)
    assert pose.target == (50.0, 80.0, 0.0)
    # The rotation built for it sees what the look-at pose sees, roll and all.
    rotated = Pose(pose.position, None, pose.rotation, 0.0, pose.fov)
    same_view(rotated, evaluate(look, 0))


def test_keys_are_copied_and_pasted_at_the_playhead():
    document, animation = document_with(
        FREE, [(0, (0.0, 0.0, 300.0)), (10, (100.0, 0.0, 300.0)), (20, (200.0, 0.0, 300.0))]
    )
    document.execute(set_interpolation(camera_keys(animation)[2], LINEAR))
    clip = copy_keys(animation, [(CAMERA_KEY, 10), (CAMERA_KEY, 20)])
    assert [key.offset for key in clip.keys] == [0, 10]
    assert clip.describe() == "2 keys"
    result = paste_keys(animation, clip, 35)
    document.execute(result.command)
    assert [key.frame_index for key in camera_keys(animation)] == [0, 10, 20, 35, 45]
    # Past the end: the animation grows to take the last.
    assert animation.num_frames == 46
    pasted = camera_keys(animation)
    assert pasted[3].position == pasted[1].position and pasted[4].interpolation_type == LINEAR
    document.stack.undo()
    assert [key.frame_index for key in camera_keys(animation)] == [0, 10, 20]
    assert animation.num_frames == 41


def test_a_paste_replaces_the_keys_it_lands_on():
    document, animation = document_with(FREE, [(0, (0.0, 0.0, 300.0)), (10, (100.0, 0.0, 300.0))])
    clip = copy_keys(animation, [(CAMERA_KEY, 0)])
    document.execute(paste_keys(animation, clip, 10).command)
    assert [key.frame_index for key in camera_keys(animation)] == [0, 10]
    assert camera_keys(animation)[1].position == (0.0, 0.0, 300.0)


def test_free_keys_pasted_into_a_look_at_animation_keep_the_shot():
    document, free = document_with(FREE, [(0, (0.0, 0.0, 300.0)), (10, (100.0, 0.0, 300.0))])
    _other, look = document_with(LOOK, [(0, (9.0, 9.0, 9.0))], looks=[(0, (1.0, 1.0, 0.0))])
    clip = copy_keys(free, [(CAMERA_KEY, 10)])
    result = paste_keys(look, clip, 5)
    _other.execute(result.command)
    assert [key.frame_index for key in look_at_keys(look)] == [0, 5]
    same_view(evaluate(look, 5), evaluate(free, 10))


def test_look_at_keys_do_not_paste_into_a_free_animation():
    _document, look = document_with(
        LOOK, [(0, (0.0, 0.0, 300.0))], looks=[(0, (1.0, 1.0, 0.0)), (8, (5.0, 1.0, 0.0))]
    )
    document, free = document_with(FREE, [(0, (0.0, 0.0, 300.0))])
    both = copy_keys(look, [(CAMERA_KEY, 0), (LOOK_KEY, 0), (LOOK_KEY, 8)])
    result = paste_keys(free, both, 10)
    assert result.dropped == 2
    document.execute(result.command)
    assert [key.frame_index for key in camera_keys(free)] == [0, 10]
    # The camera key brings the look-at track's aim as its rotation.
    same_view(evaluate(free, 10), evaluate(look, 0))
    only_looks = copy_keys(look, [(LOOK_KEY, 8)])
    refused = paste_keys(free, only_looks, 3)
    assert refused.command is None and refused.problem


def test_nothing_is_copied_from_an_empty_selection():
    _document, animation = document_with(FREE, [(0, (0.0, 0.0, 300.0))])
    assert copy_keys(animation, []) is None
    assert copy_keys(animation, [(CAMERA_KEY, 7)]) is None


def test_a_free_animation_converts_to_look_at_and_back():
    keys = [(0, (0.0, 0.0, 300.0)), (15, (300.0, 0.0, 250.0)), (30, (300.0, 400.0, 200.0))]
    document, free = document_with(FREE, keys)
    free.start_offset = 7
    document.execute(set_interpolation(camera_keys(free)[1], LINEAR))
    document.execute(convert_command(document.map, free))
    look = document.map.camera_animation_list.animations[0]
    assert look.animation_type == LOOK
    assert (look.name, look.num_frames, look.start_offset) == (free.name, 41, 7)
    assert [key.frame_index for key in look_at_keys(look)] == [0, 15, 30]
    assert camera_keys(look)[1].interpolation_type == LINEAR
    for frame, _position in keys:
        same_view(evaluate(look, frame), evaluate(free, frame))
    back = converted(look)
    assert back.animation_type == FREE
    for frame, _position in keys:
        same_view(evaluate(back, frame), evaluate(free, frame))
    document.stack.undo()
    assert document.map.camera_animation_list.animations[0] is free


def test_a_look_at_animation_converts_keying_every_frame_either_track_keyed():
    _document, look = document_with(
        LOOK,
        [(0, (0.0, 0.0, 300.0)), (20, (200.0, 0.0, 300.0))],
        looks=[(0, (0.0, 200.0, 0.0)), (10, (100.0, 300.0, 0.0)), (20, (300.0, 300.0, 0.0))],
    )
    look.frame_data.camera_frames[1].roll = -0.4
    free = converted(look)
    assert [key.frame_index for key in camera_keys(free)] == [0, 10, 20]
    for frame in (0, 10, 20):
        same_view(evaluate(free, frame), evaluate(look, frame))


def test_a_frame_becomes_a_named_camera():
    document, animation = document_with(FREE, [(0, (0.0, 0.0, 300.0)), (20, (100.0, 0.0, 300.0))])
    command, camera = named_camera_command(document.map, animation, 20)
    document.execute(command)
    assert camera.name == f"{animation.name} frame 20"
    assert document.map.named_cameras.cameras == [camera]
    view = named_camera_view(document.map, camera)
    forward = pose_axes(evaluate(animation, 20))[0]
    assert np.allclose(view.forward, forward, atol=1e-3)
    _command, again = named_camera_command(document.map, animation, 20)
    assert again.name == f"{animation.name} frame 20 2"
    assert unique_camera_name(document.map, "Fresh") == "Fresh"


def test_a_frame_is_keyed_from_a_named_camera():
    document, look = document_with(LOOK, [(0, (0.0, 0.0, 300.0))], looks=[(0, (1.0, 1.0, 0.0))])
    _command, camera = named_camera_command(document.map, look, 0)
    camera.look_at_point = (400.0, 250.0, 0.0)
    camera.roll = 0.2
    document.execute(key_from_named_command(document.map, look, 50, camera))
    # Past the end: the animation grows to the frame.
    assert look.num_frames == 51
    assert look_at_keys(look)[-1].look_at_point == (400.0, 250.0, 0.0)
    view = named_camera_view(document.map, camera)
    pose = evaluate(look, 50)
    assert np.allclose(pose.position, view.eye, atol=1e-6)
    assert pose.roll == pytest.approx(0.2)

    other, free = document_with(FREE, [(0, (0.0, 0.0, 300.0))])
    other.execute(key_from_named_command(document.map, free, 10, camera))
    same_view(evaluate(free, 10), pose)


def test_the_onion_skin_spaces_cameras_and_paces_them():
    _document, animation = document_with(
        FREE, [(0, (0.0, 0.0, 300.0)), (20, (0.0, 0.0, 300.0)), (40, (400.0, 0.0, 300.0))]
    )
    for key in camera_keys(animation):
        key.interpolation_type = LINEAR
    skin = ghosts(animation, 10)
    assert [ghost.frame for ghost in skin] == [0, 10, 20, 30, 40]
    # Still for the first half, then 20 units a frame.
    assert [ghost.pace for ghost in skin[:2]] == [0.0, 0.0]
    assert skin[3].speed == pytest.approx(20.0)
    assert skin[3].pace == pytest.approx(1.0)
    assert ghosts(animation, 0) == [] and ghosts(None, 5) == []
