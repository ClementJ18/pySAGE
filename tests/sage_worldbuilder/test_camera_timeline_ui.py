"""Qt-level tests for the camera timeline: its dock, keys selected and kept in step with the
Cameras panel, scrubbing, dragging keys in time, scaling a selection by its span bar and the
whole animation by Scale Time. Headless via the Qt 'offscreen' platform; marked `full`."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # headless; must precede the Qt import

import pytest

pytestmark = pytest.mark.full

pytest.importorskip("PyQt6", reason="the [worldbuilder] extra (PyQt6) is not installed")
pytest.importorskip("numpy", reason="the [worldbuilder] extra (numpy) is not installed")

from PyQt6.QtCore import QPoint, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QAbstractButton, QApplication, QLabel  # noqa: E402

from sage_worldbuilder import MapDocument  # noqa: E402
from sage_worldbuilder.camera.keys import CAMERA_KEY, LOOK_KEY  # noqa: E402
from sage_worldbuilder.camera.named import (  # noqa: E402
    FREE,
    LOOK,
    CameraView,
    camera_keys,
    look_at_keys,
)
from sage_worldbuilder.new_map import NewMapOptions, new_map  # noqa: E402
from sage_worldbuilder.settings import Settings  # noqa: E402
from sage_worldbuilder.ui.camera_timeline import ROW_HEIGHT, SPAN_HEIGHT  # noqa: E402
from sage_worldbuilder.ui.window import MainWindow  # noqa: E402
from sage_worldbuilder.viewport import ViewOptions  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication([])


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    install = tmp_path / "install"
    install.mkdir()
    monkeypatch.setattr("sage_worldbuilder.gamedata.user_data_dir", lambda game: tmp_path)
    settings = Settings(install=str(install), view=ViewOptions(view_3d=False))
    window = MainWindow(settings, load_game_data=False)
    window._set_document(MapDocument(new_map(NewMapOptions(width=64, height=64, border=4))))
    window.current_view = lambda: CameraView((100.0, 200.0, 0.0), 30.0, 60.0, 500.0, 50.0)
    window.resize(1400, 900)
    yield window
    window.document = None
    window.close()


def animated(window, kind=LOOK, keys=(10, 20), length=41):
    """An animation keyed at frame 0 and `keys`, the timeline sized and fitted to it."""
    window.camera_animations_action.trigger()
    panel = window.camera_panel
    panel.add_animation(kind)
    panel.animation_length.setValue(length)
    panel.animation_length.editingFinished.emit()
    for frame in keys:
        panel.set_camera_key(frame)
    strip = panel.timeline.strip
    strip.resize(64 + 16 + 400, strip.minimumHeight())
    strip.fit()
    return panel, panel.selected_animation(), strip


def at(strip, kind, frame):
    rows = {LOOK_KEY: 0, CAMERA_KEY: 1}
    return QPoint(
        round(strip.frame_x(frame)), SPAN_HEIGHT + ROW_HEIGHT * rows[kind] + ROW_HEIGHT // 2
    )


def frames(animation):
    return [key.frame_index for key in camera_keys(animation)]


def test_the_timeline_docks_along_the_bottom_with_camera_animations(window):
    assert not window.camera_timeline_dock.isVisibleTo(window)
    window.camera_animations_action.trigger()
    assert window.camera_timeline_dock.isVisibleTo(window)
    area = window.dockWidgetArea(window.camera_timeline_dock)
    assert area == Qt.DockWidgetArea.BottomDockWidgetArea
    # The transport is the timeline's.
    assert window.camera_panel.play_button is window.camera_panel.timeline.play_button


def test_clicking_a_key_selects_it_and_shows_its_frame_without_moving_the_playhead(window):
    panel, animation, strip = animated(window)
    panel.frame_slider.setValue(5)
    QTest.mouseClick(strip, Qt.MouseButton.LeftButton, pos=at(strip, CAMERA_KEY, 20))
    assert strip.selection == {(CAMERA_KEY, 20)}
    assert panel.timeline.selection_label.text() == "Camera key, frame 20"
    assert panel.key_list.currentRow() == 2  # the panel and the 3D view follow
    assert panel.frame == 5
    QTest.mouseDClick(strip, Qt.MouseButton.LeftButton, pos=at(strip, CAMERA_KEY, 20))
    assert panel.frame == 20


def test_choosing_a_key_in_the_panel_selects_it_in_the_timeline(window):
    panel, _animation, strip = animated(window)
    panel.key_list.setCurrentRow(1)
    assert strip.selection == {(CAMERA_KEY, 10)} and strip.primary == (CAMERA_KEY, 10)


def test_the_ruler_scrubs(window):
    panel, _animation, strip = animated(window)
    y = strip.ruler_top() + 10
    QTest.mousePress(strip, Qt.MouseButton.LeftButton, pos=QPoint(round(strip.frame_x(12)), y))
    QTest.mouseMove(strip, QPoint(round(strip.frame_x(30)), y))
    QTest.mouseRelease(strip, Qt.MouseButton.LeftButton, pos=QPoint(round(strip.frame_x(30)), y))
    assert panel.frame == 30
    assert panel.timeline.frame_box.value() == 30


def test_the_scroll_bar_shows_only_when_there_is_something_to_scroll(window):
    panel, _animation, strip = animated(window)
    window.show()
    QApplication.processEvents()
    scrollbar = panel.timeline.scrollbar
    assert not scrollbar.isVisible()  # fitted: the whole animation is in view
    strip.zoom(4.0)
    QApplication.processEvents()
    assert scrollbar.isVisible() and scrollbar.maximum() > 0
    scrollbar.setValue(scrollbar.maximum())
    assert strip.frame_x(strip.last_frame) <= strip.width()  # scrolled to the end
    strip.fit()
    QApplication.processEvents()
    assert not scrollbar.isVisible()


def test_dragging_a_key_moves_it_in_time_as_one_undo_entry(window):
    panel, animation, strip = animated(window)
    QTest.mousePress(strip, Qt.MouseButton.LeftButton, pos=at(strip, CAMERA_KEY, 10))
    for frame in (13, 17, 25):
        QTest.mouseMove(strip, at(strip, CAMERA_KEY, frame))
    QTest.mouseRelease(strip, Qt.MouseButton.LeftButton, pos=at(strip, CAMERA_KEY, 25))
    assert frames(animation) == [0, 20, 25]
    # The moved key stays chosen, at its new place in the list.
    assert strip.selection == {(CAMERA_KEY, 25)}
    assert panel.key_list.currentRow() == 2
    window.document.stack.undo()
    assert frames(animation) == [0, 10, 20]


def test_a_drag_past_the_end_or_onto_frame_0_is_refused(window):
    _panel, animation, strip = animated(window)
    QTest.mousePress(strip, Qt.MouseButton.LeftButton, pos=at(strip, CAMERA_KEY, 20))
    QTest.mouseMove(strip, at(strip, CAMERA_KEY, 40))
    QTest.mouseMove(strip, QPoint(strip.width() - 1, at(strip, CAMERA_KEY, 40).y()))
    QTest.mouseRelease(strip, Qt.MouseButton.LeftButton, pos=at(strip, CAMERA_KEY, 40))
    assert frames(animation) == [0, 10, 40]  # held at the last frame, not past it
    QTest.mousePress(strip, Qt.MouseButton.LeftButton, pos=at(strip, CAMERA_KEY, 0))
    QTest.mouseMove(strip, at(strip, CAMERA_KEY, 5))
    QTest.mouseRelease(strip, Qt.MouseButton.LeftButton, pos=at(strip, CAMERA_KEY, 5))
    assert frames(animation) == [0, 10, 40]


def test_several_keys_are_selected_and_moved_together(window):
    panel, animation, strip = animated(window, keys=(10, 20, 30))
    QTest.mouseClick(strip, Qt.MouseButton.LeftButton, pos=at(strip, CAMERA_KEY, 10))
    QTest.mouseClick(
        strip,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.ShiftModifier,
        at(strip, CAMERA_KEY, 20),
    )
    assert strip.selection == {(CAMERA_KEY, 10), (CAMERA_KEY, 20)}
    QTest.mousePress(strip, Qt.MouseButton.LeftButton, pos=at(strip, CAMERA_KEY, 20))
    QTest.mouseMove(strip, at(strip, CAMERA_KEY, 25))
    QTest.mouseRelease(strip, Qt.MouseButton.LeftButton, pos=at(strip, CAMERA_KEY, 25))
    assert frames(animation) == [0, 15, 25, 30]
    assert strip.selection == {(CAMERA_KEY, 15), (CAMERA_KEY, 25)}
    assert panel.timeline.selection_label.text() == "2 keys, frames 15–25"


def test_a_shift_drag_over_empty_track_selects_what_it_spans(window):
    _panel, _animation, strip = animated(window, keys=(10, 20, 30))
    start = QPoint(round(strip.frame_x(5)), SPAN_HEIGHT + 2)
    end = QPoint(round(strip.frame_x(25)), SPAN_HEIGHT + 2 * ROW_HEIGHT - 2)
    shift = Qt.KeyboardModifier.ShiftModifier
    QTest.mouseClick(strip, Qt.MouseButton.LeftButton, pos=start)  # clear the selection first
    QTest.mousePress(strip, Qt.MouseButton.LeftButton, shift, start)
    QTest.mouseMove(strip, end)
    QTest.mouseRelease(strip, Qt.MouseButton.LeftButton, shift, end)
    assert strip.selection == {(CAMERA_KEY, 10), (CAMERA_KEY, 20)}


def test_a_drag_over_empty_track_moves_the_camera_along_its_path(window):
    panel, animation, strip = animated(window, keys=(10, 20, 30))
    panel.frame_slider.setValue(0)
    QTest.mouseClick(strip, Qt.MouseButton.LeftButton, pos=at(strip, CAMERA_KEY, 20))
    y = SPAN_HEIGHT + ROW_HEIGHT + ROW_HEIGHT // 2
    start = QPoint(round(strip.frame_x(12)), y)
    QTest.mouseClick(strip, Qt.MouseButton.LeftButton, pos=start)
    assert strip.selection == set() and panel.frame == 0  # a click only clears the selection
    scenes = []
    panel.scene_changed.connect(scenes.append)
    QTest.mousePress(strip, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(strip, QPoint(round(strip.frame_x(15)), y))
    assert panel.frame == 15
    QTest.mouseMove(strip, QPoint(round(strip.frame_x(18)), y))
    QTest.mouseRelease(strip, Qt.MouseButton.LeftButton, pos=QPoint(round(strip.frame_x(18)), y))
    assert panel.frame == 18
    assert frames(animation) == [0, 10, 20, 30]  # nothing moved but the playhead
    previews = [scene.preview.position for scene in scenes if scene.preview is not None]
    assert len(set(previews)) >= 2  # the camera travelled between the keys


def test_the_span_bar_scales_the_selection_about_its_other_end(window):
    _panel, animation, strip = animated(window, keys=(10, 20))
    QTest.mouseClick(strip, Qt.MouseButton.LeftButton, pos=at(strip, CAMERA_KEY, 10))
    QTest.mouseClick(
        strip,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.ControlModifier,
        at(strip, CAMERA_KEY, 20),
    )
    handle = QPoint(round(strip.frame_x(20)), SPAN_HEIGHT // 2)
    QTest.mousePress(strip, Qt.MouseButton.LeftButton, pos=handle)
    QTest.mouseMove(strip, QPoint(round(strip.frame_x(30)), SPAN_HEIGHT // 2))
    QTest.mouseRelease(
        strip, Qt.MouseButton.LeftButton, pos=QPoint(round(strip.frame_x(30)), SPAN_HEIGHT // 2)
    )
    assert frames(animation) == [0, 10, 30]
    assert strip.selection == {(CAMERA_KEY, 10), (CAMERA_KEY, 30)}
    window.document.stack.undo()
    assert frames(animation) == [0, 10, 20]


def test_scale_time_stretches_the_whole_animation(window):
    panel, animation, strip = animated(window, keys=(10, 20))
    QTest.mouseClick(strip, Qt.MouseButton.LeftButton, pos=at(strip, CAMERA_KEY, 20))
    assert panel.timeline.scale_time(1.5, whole=True) is None
    assert frames(animation) == [0, 15, 30] and animation.num_frames == 61
    assert look_at_keys(animation)[0].frame_index == 0
    assert strip.selection == {(CAMERA_KEY, 30)}
    assert panel.frame_slider.maximum() == 60
    assert panel.timeline.scale_time(1.5, whole=False) is not None  # one key: nothing to span


def test_delete_and_set_key_from_the_timeline(window):
    panel, animation, strip = animated(window, kind=FREE, keys=(10, 20))
    QTest.mouseClick(strip, Qt.MouseButton.LeftButton, pos=at(strip, CAMERA_KEY, 10))
    QTest.keyClick(strip, Qt.Key.Key_Delete)
    assert frames(animation) == [0, 20]
    panel.timeline.key_requested.emit(CAMERA_KEY, 33)
    assert frames(animation) == [0, 20, 33]


def type_into(boxes, values):
    for box, value in zip(boxes, values, strict=True):
        box.setFocus()
        box.setValue(value)
    boxes[-1].editingFinished.emit()
    boxes[-1].clearFocus()


def test_coordinates_are_typed_for_the_selected_key_or_the_playhead(window):
    panel, animation, strip = animated(window, keys=(10, 20))
    timeline = panel.timeline
    QTest.mouseClick(strip, Qt.MouseButton.LeftButton, pos=at(strip, CAMERA_KEY, 20))
    assert timeline.coordinate_label.text() == "At frame 20:"
    type_into(timeline.camera_boxes, (11.0, 22.0, 333.0))
    assert camera_keys(animation)[2].position == (11.0, 22.0, 333.0)
    type_into(timeline.look_boxes, (40.0, 50.0, 0.0))
    assert [key.frame_index for key in look_at_keys(animation)] == [0, 20]
    assert look_at_keys(animation)[1].look_at_point == (40.0, 50.0, 0.0)
    # With no key selected, the playhead's frame gets the key.
    QTest.mouseClick(strip, Qt.MouseButton.LeftButton, pos=QPoint(round(strip.frame_x(30)), 2))
    panel.frame_slider.setValue(30)
    assert strip.selection == set() and timeline.coordinate_label.text() == "At frame 30:"
    type_into(timeline.camera_boxes, (1.0, 2.0, 3.0))
    assert frames(animation) == [0, 10, 20, 30]


def test_leaving_a_free_cameras_aim_untouched_does_not_turn_it(window):
    panel, animation, strip = animated(window, kind=FREE, keys=(10,))
    timeline = panel.timeline
    assert timeline.look_title.text() == "Aim at"
    QTest.mouseClick(strip, Qt.MouseButton.LeftButton, pos=at(strip, CAMERA_KEY, 10))
    rotation = camera_keys(animation)[1].rotation
    depth = len(window.document.stack._done)
    timeline.look_boxes[0].editingFinished.emit()
    assert camera_keys(animation)[1].rotation == rotation
    assert len(window.document.stack._done) == depth
    type_into(timeline.look_boxes, (900.0, 900.0, 0.0))
    assert camera_keys(animation)[1].rotation != rotation


def test_no_button_is_narrower_than_its_text_and_the_dock_stays_short(window):
    panel, _animation, _strip = animated(window)
    window.show()
    QApplication.processEvents()
    timeline = panel.timeline
    for widget in [*timeline.findChildren(QAbstractButton), *timeline.findChildren(QLabel)]:
        if not widget.isVisible() or not widget.text():
            continue
        text = widget.fontMetrics().horizontalAdvance(widget.text())
        assert widget.width() >= text, widget.text()
    # One row of controls, the strip, its scroll bar and the coordinates: no tall column.
    assert timeline.sizeHint().height() < 220
    assert window.camera_timeline_dock.height() < 300


def test_the_keys_stay_on_the_map_while_the_timeline_is_open(window):
    panel, animation, _strip = animated(window)
    window.show()
    window.camera_dock.hide()  # the Cameras panel closed, or another panel in front of it
    QApplication.processEvents()
    assert window.camera_timeline_dock.isVisibleTo(window)
    scene = window.map_view.camera_scene
    assert scene is not None and scene.animation is animation
    window.camera_timeline_dock.hide()
    QApplication.processEvents()
    assert window.map_view.camera_scene is None


def test_the_top_down_view_draws_every_key_and_both_paths(window, monkeypatch):
    _panel, _animation, _strip = animated(window, keys=(10, 20))
    window.camera_panel.set_look_key(15)
    window.show()
    QApplication.processEvents()
    scene = window.map_view.camera_scene
    assert scene.camera_path and scene.look_at_path
    labels = []
    monkeypatch.setattr(
        "sage_worldbuilder.ui.overlays.draw_label",
        lambda painter, point, text, *args, **kwargs: labels.append(text),
    )
    window.map_view.grab()
    assert {"f0", "f10", "f20", "f15"} <= set(labels)


def test_keys_are_copied_and_pasted_with_the_keyboard(window):
    panel, animation, strip = animated(window, FREE)
    strip.selection = {(CAMERA_KEY, 10), (CAMERA_KEY, 20)}
    strip.setFocus()
    QTest.keyClick(strip, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    panel.frame_slider.setValue(30)
    QTest.keyClick(strip, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
    assert frames(animation) == [0, 10, 20, 30, 40]
    # What landed is selected.
    assert strip.selection == {(CAMERA_KEY, 30), (CAMERA_KEY, 40)}
    QTest.keyClick(strip, Qt.Key.Key_X, Qt.KeyboardModifier.ControlModifier)
    assert frames(animation) == [0, 10, 20]
    # The copy outlives the animation: it pastes into another, of the other kind.
    panel.add_animation(LOOK)
    other = panel.selected_animation()
    panel.animation_length.setValue(41)
    panel.animation_length.editingFinished.emit()
    strip.paste(5)
    assert [key.frame_index for key in camera_keys(other)] == [0, 5, 15]
    assert [key.frame_index for key in look_at_keys(other)] == [0, 5, 15]
