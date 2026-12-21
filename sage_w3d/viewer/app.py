"""`sage-w3d-viewer [FILE ...]`: the desktop W3D viewer (needs the `w3d-view` extra). Files named
on the command line are opened at start, as `sage-w3d view` does with one."""

import sys
from pathlib import Path

from sage_utils.extras import require_extra


def main(argv: list[str] | None = None) -> None:
    require_extra("w3d-view", "sage-w3d-viewer", "PyQt6", "OpenGL", "numpy", "PIL")
    # Imported after the check: the window pulls in PyQt6 and PyOpenGL at import time, which is
    # exactly the failure `require_extra` reports in plain language.
    from sage_utils.widgets import run_app  # noqa: PLC0415
    from sage_w3d.viewer.window import APP_NAME, ViewerWindow  # noqa: PLC0415

    paths = [Path(arg) for arg in (sys.argv[1:] if argv is None else argv)]
    run_app(lambda: ViewerWindow(paths), app_name=APP_NAME)


if __name__ == "__main__":
    main()
