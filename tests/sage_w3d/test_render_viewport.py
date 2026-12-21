"""Import-guard tests for `sage_w3d.render.viewport` and the `examples/sage_w3d/view_model.py`
PyQt6 example: both need the `w3d-view` extra (PyQt6, PyOpenGL, numpy, pillow), so this module
skips outright when it is not installed (pattern: `tests/sage_asset/test_ui.py`) rather than
failing the core suite. No GL context is created here - constructing/painting a real
`QOpenGLWidget` needs a display or software rasterizer, which is the smoke-run gate's job
(`examples/sage_w3d/view_model.py --smoke`), not this data-free test."""

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("PyQt6", reason="the [w3d-view] extra (PyQt6) is not installed")
pytest.importorskip("OpenGL", reason="the [w3d-view] extra (PyOpenGL) is not installed")
pytest.importorskip("numpy", reason="the [w3d-view] extra (numpy) is not installed")

from PyQt6.QtCore import QObject  # noqa: E402
from PyQt6.QtOpenGLWidgets import QOpenGLWidget  # noqa: E402

from sage_w3d.render.viewport import (  # noqa: E402
    CAMERA_PRESETS,
    LIGHTING_PRESETS,
    PlaybackController,
    W3DViewport,
)

_EXAMPLE = Path(__file__).parents[2] / "examples" / "sage_w3d" / "view_model.py"


def test_viewport_class_imports_and_is_a_qopenglwidget():
    assert issubclass(W3DViewport, QOpenGLWidget)


def test_camera_presets_cover_the_six_finalbigv2_directions():
    assert set(CAMERA_PRESETS) == {"front", "back", "left", "right", "top", "bottom"}


def test_lighting_presets_cover_the_five_finalbigv2_presets():
    assert set(LIGHTING_PRESETS) == {"Default", "Bright", "Moody", "Top Light", "Side Light"}
    for preset in LIGHTING_PRESETS.values():
        assert set(preset) == {"position", "ambient", "diffuse"}


def test_example_script_imports_without_error():
    spec = importlib.util.spec_from_file_location("view_model", _EXAMPLE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert hasattr(module, "main")
    assert hasattr(module, "BigArchiveResolver")


class TestPlaybackController:
    def test_is_a_qobject(self):
        assert issubclass(PlaybackController, QObject)

    def test_has_the_expected_transport_api(self):
        for name in ("play", "pause", "toggle", "set_frame", "set_evaluator", "frame_changed"):
            assert hasattr(PlaybackController, name)


def test_viewer_window_imports_and_is_a_main_window():
    from PyQt6.QtWidgets import QMainWindow  # noqa: PLC0415 - after the importorskip guard

    from sage_w3d.viewer.window import ViewerWindow  # noqa: PLC0415

    assert issubclass(ViewerWindow, QMainWindow)
