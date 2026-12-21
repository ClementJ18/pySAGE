"""The W3D viewer window: the asset tree on the left, the OpenGL viewport on the right with the
polygon and frame counters drawn over it, and docks for the selected entry's properties and its
meshes. Menus follow the original W3D Viewer's (File, View, Object, Animation, Hierarchy,
Lighting, Camera, Background).

Reading files, building scenes and looking up animations run one at a time on a worker thread,
so a large art folder or a heavy model never freezes the window."""

from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import cast

from PyQt6.QtCore import QEvent, QObject, QPoint, Qt, QTimer
from PyQt6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QDragEnterEvent,
    QDragMoveEvent,
    QDropEvent,
    QGuiApplication,
    QKeySequence,
)
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QColorDialog,
    QDialog,
    QDialogButtonBox,
    QDockWidget,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMenuBar,
    QPushButton,
    QSlider,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QToolBar,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from sage_utils.widgets import ThemeAction, add_help_menu, run_worker
from sage_w3d.render.pose import PoseEvaluator
from sage_w3d.render.scene import Scene
from sage_w3d.render.viewport import (
    CAMERA_PRESETS,
    LIGHTING_PRESETS,
    PlaybackController,
    W3DViewport,
)
from sage_w3d.viewer.library import (
    MODEL_SUFFIX,
    TEXTURE_SUFFIXES,
    TREE_KINDS,
    ArtSources,
    Asset,
    AssetKind,
    AssetLibrary,
    Prepared,
    describe,
)
from sage_w3d.viewer.settings import ViewerSettings

__all__ = ["APP_NAME", "ViewerWindow"]

APP_NAME = "sage_w3d_viewer"
APP_TITLE = "W3D Viewer"
_OPEN_FILTER = "W3D models and textures (*.w3d *.dds *.tga);;W3D models (*.w3d);;All files (*)"
_SPEEDS = (0.25, 0.5, 1.0, 2.0, 4.0)
_BACKGROUNDS: dict[str, tuple[float, float, float]] = {
    "Black": (0.0, 0.0, 0.0),
    "Grey": (0.5, 0.5, 0.5),
    "White": (1.0, 1.0, 1.0),
}
_AUTO_ROTATE_DEGREES = 0.6
_AUTO_ROTATE_MS = 16
_OVERLAY_STYLE = (
    "QLabel { color: #e6e6e6; background: rgba(0, 0, 0, 110); padding: 2px 5px;"
    " font-family: Consolas, monospace; font-size: 11px; }"
)

_GUIDE_HTML = """
<h3>Opening files</h3>
<p><b>File &gt; Open</b> (or drag files onto the window) adds <code>.w3d</code> models and
<code>.dds</code>/<code>.tga</code> textures to the tree. Files stay open until
<b>File &gt; Clear</b>, so a model and its animation files can be opened together.</p>
<h3>The tree</h3>
<p>Everything the open files hold, by kind. Click an entry to show it. An H-LOD or skeleton
lists the animations that play on it; click one to play it on that model.</p>
<h3>Skeletons, textures and animations</h3>
<p>A model's skeleton and textures are looked up in its own folder, the <code>art</code> folder
above it, then the folders and <code>.big</code> archives under <b>File &gt; Asset sources</b>.
Add the game's folder there to see models that use the base game's skeletons. Animation
files for a model's skeleton are found automatically the first time it is shown.</p>
<h3>Viewport</h3>
<p>Drag to orbit, wheel or +/- to zoom, arrow keys to turn. Space plays and pauses,
comma and period step one frame. B shows the skeleton, W the wireframe.</p>
"""


@dataclass(frozen=True, slots=True)
class _Selection:
    asset: Asset
    animation: Asset | None = None


class _Overlay(QObject):
    """Text pinned to the viewport's corners, like the original's camera, polygon and frame
    readouts, kept in place when the viewport resizes."""

    def __init__(self, viewport: QWidget) -> None:
        super().__init__(viewport)
        self._viewport = viewport
        self.top_left = self._label()
        self.top_right = self._label()
        self.bottom_right = self._label()
        viewport.installEventFilter(self)

    def _label(self) -> QLabel:
        label = QLabel(self._viewport)
        label.setStyleSheet(_OVERLAY_STYLE)
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        label.hide()
        return label

    def set_text(self, label: QLabel, text: str) -> None:
        label.setText(text)
        label.setVisible(bool(text))
        label.adjustSize()
        self._place()

    def eventFilter(self, watched: QObject | None, event: QEvent | None) -> bool:
        if event is not None and event.type() == QEvent.Type.Resize:
            self._place()
        return False

    def _place(self) -> None:
        margin = 6
        width, height = self._viewport.width(), self._viewport.height()
        self.top_left.move(margin, margin)
        self.top_right.move(width - self.top_right.width() - margin, margin)
        self.bottom_right.move(
            width - self.bottom_right.width() - margin,
            height - self.bottom_right.height() - margin,
        )


class _FileDrop(QObject):
    """Opens files dropped on any widget it is installed on. Item views refuse drops of their
    own, so the tree's viewport needs this rather than relying on the window's drop handling."""

    def __init__(self, parent: QObject, open_paths: Callable[[list[Path]], None]) -> None:
        super().__init__(parent)
        self._open_paths = open_paths

    def install(self, widget: QWidget | None) -> None:
        if widget is not None:
            widget.setAcceptDrops(True)
            widget.installEventFilter(self)

    def eventFilter(self, watched: QObject | None, event: QEvent | None) -> bool:
        if isinstance(event, (QDragEnterEvent, QDragMoveEvent)):
            if _dropped_paths(event):
                event.acceptProposedAction()
            else:
                event.ignore()
            return True
        if isinstance(event, QDropEvent):
            paths = _dropped_paths(event)
            if paths:
                event.acceptProposedAction()
                self._open_paths(paths)
            return True
        return False


def _dropped_paths(event: QDropEvent) -> list[Path]:
    """The files in a drag that the viewer can open."""
    data = event.mimeData()
    if data is None or not data.hasUrls():
        return []
    suffixes = (MODEL_SUFFIX, *TEXTURE_SUFFIXES)
    return [
        Path(url.toLocalFile())
        for url in data.urls()
        if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in suffixes
    ]


class _SourcesDialog(QDialog):
    """Edit where skeletons, textures and animations are looked up: folders and `.big`
    archives, searched top to bottom after the opened file's own folder."""

    def __init__(self, settings: ViewerSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Asset sources")
        self.resize(640, 420)
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                "Skeletons, textures and animation files are looked up in the opened file's "
                "folder, then in these folders and .big archives, top to bottom."
            )
        )
        self._list = QListWidget()
        self._list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        for directory in settings.art_directories:
            self._add(directory)
        for archive in settings.archives:
            self._add(archive)
        layout.addWidget(self._list, 1)

        buttons = QHBoxLayout()
        for text, handler in (
            ("Add folder…", self._add_folder),
            ("Add .big…", self._add_archives),
            ("Add game folder…", self._add_game_folder),
            ("Remove", self._remove),
        ):
            button = QPushButton(text)
            button.clicked.connect(handler)
            buttons.addWidget(button)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        self._auto = QCheckBox("Also search the art folder above the opened file")
        self._auto.setChecked(settings.auto_art_root)
        layout.addWidget(self._auto)

        box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        layout.addWidget(box)

    def _add(self, path: str) -> None:
        if not self._list.findItems(path, Qt.MatchFlag.MatchFixedString):
            self._list.addItem(path)

    def _add_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Add an art folder")
        if folder:
            self._add(str(Path(folder)))

    def _add_archives(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "Add .big archives", "", "BIG (*.big)")
        for file in files:
            self._add(str(Path(file)))

    def _add_game_folder(self) -> None:
        """Every archive in a game folder that can hold models or textures."""
        folder = QFileDialog.getExistingDirectory(self, "Add a game folder's archives")
        if not folder:
            return
        for archive in sorted(Path(folder).glob("*.big")):
            name = archive.name.lower()
            if "w3d" in name or "texture" in name:
                self._add(str(archive))

    def _remove(self) -> None:
        for item in self._list.selectedItems():
            self._list.takeItem(self._list.row(item))

    def apply_to(self, settings: ViewerSettings) -> None:
        items = [self._list.item(i) for i in range(self._list.count())]
        entries = [item.text() for item in items if item is not None]
        settings.archives = [e for e in entries if e.lower().endswith(".big")]
        settings.art_directories = [e for e in entries if not e.lower().endswith(".big")]
        settings.auto_art_root = self._auto.isChecked()


class ViewerWindow(QMainWindow):
    def __init__(
        self,
        paths: list[Path] | None = None,
        extra_directories: list[Path] | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1280, 820)
        self._settings = ViewerSettings.load()
        self._extra_directories = list(extra_directories or [])
        self._library = AssetLibrary(self._make_sources())
        self._current: _Selection | None = None
        self._prepared: Prepared | None = None
        self._searched: set[str] = set()
        self._jobs: deque[tuple[str, Callable[[], object], Callable[[object], None]]] = deque()
        self._busy = False

        self._viewport = W3DViewport(_empty_scene())
        self._controller = PlaybackController(self._viewport, parent=self)
        self._controller.frame_changed.connect(self._on_frame_changed)
        self._overlay = _Overlay(self._viewport)
        self._rotate_timer = QTimer(self)
        self._rotate_timer.setInterval(_AUTO_ROTATE_MS)
        self._rotate_timer.timeout.connect(lambda: self._viewport.orbit(_AUTO_ROTATE_DEGREES))

        self._build_tree_panel()
        drop = _FileDrop(self, self.open_paths)
        for widget in (self, self._tree, self._tree.viewport(), self._filter, self._viewport):
            drop.install(widget)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._tree_panel)
        splitter.addWidget(self._viewport)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([300, 980])
        self.setCentralWidget(splitter)

        self._build_docks()
        self._build_transport()
        self._build_menus()
        self._apply_view_settings()
        self._rebuild_tree()
        self._update_overlay()
        self._status("Open a .w3d with File > Open, or drop one here.")

        if paths:
            self.open_paths(paths)

    def _status(self, message: str) -> None:
        bar = self.statusBar()
        if bar is not None:
            bar.showMessage(message)

    def _make_sources(self) -> ArtSources:
        settings = self._settings
        return ArtSources(
            [*self._extra_directories, *settings.art_directories],
            settings.archives,
            auto_art_root=settings.auto_art_root,
        )

    def _build_tree_panel(self) -> None:
        self._tree_panel = QWidget()
        layout = QVBoxLayout(self._tree_panel)
        layout.setContentsMargins(0, 0, 0, 0)
        self._filter = QLineEdit()
        self._filter.setPlaceholderText("Filter…")
        self._filter.setClearButtonEnabled(True)
        self._filter.textChanged.connect(self._rebuild_tree)
        layout.addWidget(self._filter)
        self._tree = QTreeWidget()
        self._tree.setHeaderHidden(True)
        self._tree.itemSelectionChanged.connect(self._on_tree_selection)
        self._tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tree.customContextMenuRequested.connect(self._tree_menu)
        layout.addWidget(self._tree, 1)

    def _build_docks(self) -> None:
        self._properties = QTableWidget(0, 2)
        self._properties.setHorizontalHeaderLabels(["Property", "Value"])
        rows_header = self._properties.verticalHeader()
        if rows_header is not None:
            rows_header.setVisible(False)
        columns_header = self._properties.horizontalHeader()
        if columns_header is not None:
            columns_header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
            columns_header.setStretchLastSection(True)
        self._properties.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._properties_dock = QDockWidget("Properties", self)
        self._properties_dock.setObjectName("properties")
        self._properties_dock.setWidget(self._properties)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self._properties_dock)

        self._meshes = QListWidget()
        self._meshes.itemChanged.connect(self._on_mesh_toggled)
        self._meshes_dock = QDockWidget("Sub-objects", self)
        self._meshes_dock.setObjectName("sub_objects")
        self._meshes_dock.setWidget(self._meshes)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self._meshes_dock)
        self.resizeDocks([self._properties_dock], [360], Qt.Orientation.Horizontal)

    def _build_transport(self) -> None:
        bar = QToolBar("Animation", self)
        bar.setObjectName("animation")
        bar.setMovable(False)
        self._play_button = QPushButton("Play")
        self._play_button.clicked.connect(self._toggle_play)
        bar.addWidget(self._play_button)
        for text, handler in (("|◀", self._step_back), ("▶|", self._step_forward)):
            button = QPushButton(text)
            button.setFixedWidth(36)
            button.clicked.connect(handler)
            bar.addWidget(button)
        self._slider = QSlider(Qt.Orientation.Horizontal)
        self._slider.valueChanged.connect(self._on_scrub)
        bar.addWidget(self._slider)
        self._frame_label = QLabel()
        self._frame_label.setMinimumWidth(150)
        bar.addWidget(self._frame_label)
        self.addToolBar(Qt.ToolBarArea.BottomToolBarArea, bar)
        self._transport = bar
        bar.hide()

    def _action(
        self,
        menu: QMenu,
        text: str,
        handler: Callable[[], None] | None = None,
        shortcut: str | QKeySequence.StandardKey | None = None,
        checkable: bool = False,
        checked: bool = False,
        local: bool = False,
    ) -> QAction:
        """A menu entry. A `local` shortcut only fires with the tree or viewport focused, so a
        letter or Space still types into the filter box."""
        action = QAction(text, self)
        if shortcut is not None:
            action.setShortcut(QKeySequence(shortcut))
        if local:
            action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            self._viewport.addAction(action)
            self._tree.addAction(action)
        if checkable:
            action.setCheckable(True)
            action.setChecked(checked)
            if handler is not None:
                action.toggled.connect(lambda _checked: handler())
        elif handler is not None:
            action.triggered.connect(lambda _checked=False: handler())
        menu.addAction(action)
        return action

    def _build_menus(self) -> None:
        bar = self.menuBar()
        if bar is None:
            return
        settings = self._settings

        file_menu = _submenu(bar, "&File")
        self._action(file_menu, "&Open…", self._open_dialog, QKeySequence.StandardKey.Open)
        self._recent_menu = _submenu(file_menu, "Open &Recent")
        self._recent_menu.aboutToShow.connect(self._fill_recent)
        self._action(file_menu, "Re&load", self._reload, "F5")
        self._action(file_menu, "&Clear", self._clear, QKeySequence.StandardKey.New)
        file_menu.addSeparator()
        self._action(file_menu, "Asset &sources…", self._edit_sources)
        self._action(file_menu, "Save &screenshot…", self._save_screenshot, "Ctrl+Shift+S")
        file_menu.addSeparator()
        self._action(file_menu, "E&xit", self._exit, QKeySequence.StandardKey.Quit)

        view_menu = _submenu(bar, "&View")
        view_menu.addAction(self._properties_dock.toggleViewAction())
        view_menu.addAction(self._meshes_dock.toggleViewAction())
        view_menu.addSeparator()
        self._wireframe_action = self._action(
            view_menu, "&Wireframe", self._on_view_toggles, "W", True, settings.wireframe, True
        )
        view_menu.addSeparator()
        view_menu.addAction(ThemeAction(self))

        object_menu = _submenu(bar, "&Object")
        self._action(object_menu, "&Reset view", self._viewport.reset_camera, "Home", local=True)
        self._rotate_action = self._action(
            object_menu, "&Auto-rotate", self._on_auto_rotate, "R", True, local=True
        )
        object_menu.addSeparator()
        self._action(object_menu, "Find &animations", self._find_animations, "Ctrl+Shift+A")

        anim_menu = _submenu(bar, "&Animation")
        self._action(anim_menu, "&Play / Pause", self._toggle_play, "Space", local=True)
        self._action(anim_menu, "&Stop", self._stop)
        self._action(anim_menu, "Step &back", self._step_back, ",", local=True)
        self._action(anim_menu, "Step &forward", self._step_forward, ".", local=True)
        anim_menu.addSeparator()
        self._loop_action = self._action(
            anim_menu, "&Loop", self._on_loop, checkable=True, checked=settings.loop
        )
        speed_menu = _submenu(anim_menu, "Spee&d")
        speed_group = QActionGroup(self)
        for speed in _SPEEDS:
            action = self._action(
                speed_menu,
                f"{speed:g}x",
                partial(self._set_speed, speed),
                checkable=True,
                checked=speed == settings.speed,
            )
            speed_group.addAction(action)

        hierarchy_menu = _submenu(bar, "&Hierarchy")
        self._bones_action = self._action(
            hierarchy_menu,
            "Show &bones",
            self._on_view_toggles,
            "B",
            True,
            settings.show_bones,
            True,
        )

        lighting_menu = _submenu(bar, "&Lighting")
        lighting_group = QActionGroup(self)
        for preset in LIGHTING_PRESETS:
            action = self._action(
                lighting_menu,
                preset,
                partial(self._set_lighting, preset),
                checkable=True,
                checked=preset == settings.lighting,
            )
            lighting_group.addAction(action)

        camera_menu = _submenu(bar, "&Camera")
        for index, preset in enumerate(CAMERA_PRESETS, start=1):
            self._action(
                camera_menu,
                preset.capitalize(),
                partial(self._viewport.set_camera_preset, preset),
                f"Ctrl+{index}",
            )
        camera_menu.addSeparator()
        self._action(camera_menu, "&Reset", self._viewport.reset_camera)

        background_menu = _submenu(bar, "&Background")
        self._action(background_menu, "&Theme colour", lambda: self._set_background(None))
        for name, color in _BACKGROUNDS.items():
            self._action(background_menu, name, partial(self._set_background, color))
        self._action(background_menu, "&Colour…", self._pick_background)

        add_help_menu(
            self,
            guide_title=f"Getting started with the {APP_TITLE}",
            guide_html=_GUIDE_HTML,
            about_title=f"About the {APP_TITLE}",
            about_html=(
                f"<b>{APP_TITLE}</b><p>Browse and play SAGE <code>.w3d</code> models, skeletons, "
                "animations and textures. Part of pySAGE (<code>sage_w3d</code>).</p>"
            ),
            report_app=APP_NAME,
            report_state=self.bug_report_state,
        )

    def _exit(self) -> None:
        self.close()

    def _apply_view_settings(self) -> None:
        settings = self._settings
        self._viewport.set_lighting(settings.lighting)
        self._viewport.set_wireframe(settings.wireframe)
        self._viewport.set_show_bones(settings.show_bones)
        background = settings.background
        self._viewport.set_background(
            (background[0], background[1], background[2]) if background else None
        )
        self._controller.loop = settings.loop
        self._controller.speed = settings.speed

    def bug_report_state(self) -> Mapping[str, str]:
        state = {"files": str(len(self._library.files))}
        if self._current is not None:
            state["asset"] = f"{self._current.asset.kind.value}: {self._current.asset.name}"
            state["source"] = self._current.asset.source
            if self._current.animation is not None:
                state["animation"] = self._current.animation.name
        return state

    def _run(self, tag: str, work: Callable[[], object], done: Callable[[object], None]) -> None:
        """Queue `work` for the worker thread and `done` for its result, one job at a time: the
        library is not shared between threads. A new job tagged `prepare` replaces one still
        waiting, so clicking quickly through the tree only builds the last entry."""
        if tag == "prepare":
            self._jobs = deque(job for job in self._jobs if job[0] != "prepare")
        self._jobs.append((tag, work, done))
        self._next_job()

    def _next_job(self) -> None:
        if self._busy or not self._jobs:
            return
        self._busy = True
        _, work, done = self._jobs.popleft()

        def finished(result: object) -> None:
            self._busy = False
            try:
                done(result)
            finally:
                self._next_job()

        def failed(message: str) -> None:
            self._busy = False
            self._status(message)
            self._next_job()

        run_worker(self, work, finished, failed)

    def open_paths(self, paths: list[Path], reselect: tuple[AssetKind, str] | None = None) -> None:
        """Add `paths` to the library and show the first model they hold, or the entry keyed
        `reselect` when it is still there."""
        wanted = [p for p in paths if p.suffix.lower() in (MODEL_SUFFIX, *TEXTURE_SUFFIXES)]
        if not wanted:
            return
        library = self._library

        def work() -> object:
            added: list[Asset] = []
            errors: list[str] = []
            for path in wanted:
                try:
                    added += library.open(path)
                except (OSError, ValueError) as exc:
                    errors.append(f"{path.name}: {exc}")
            return added, errors

        def done(result: object) -> None:
            added, errors = cast(tuple[list[Asset], list[str]], result)
            for path in wanted:
                if path.is_file():
                    self._settings.add_recent(str(path))
            self._settings.save()
            self._rebuild_tree()
            if errors:
                self._status("; ".join(errors))
            if reselect is not None:
                kept = [a for a in self._library.assets(reselect[0]) if a.key == reselect]
                if kept:
                    self._select(_Selection(kept[0]), force=True)
                    return
            first = _first_to_show(added)
            if first is not None:
                self._select(_Selection(first))

        self._status(f"Opening {', '.join(p.name for p in wanted)}…")
        self._run("open", work, done)

    def _open_dialog(self) -> None:
        start = self._settings.recent_files[0] if self._settings.recent_files else ""
        files, _ = QFileDialog.getOpenFileNames(self, "Open", str(Path(start).parent), _OPEN_FILTER)
        self.open_paths([Path(f) for f in files])

    def _fill_recent(self) -> None:
        self._recent_menu.clear()
        recent = self._settings.recent_files
        if not recent:
            empty = self._recent_menu.addAction("(none)")
            if empty is not None:
                empty.setEnabled(False)
            return
        for index, path in enumerate(recent, start=1):
            action = self._recent_menu.addAction(f"&{index % 10} {path}")
            if action is not None:
                action.triggered.connect(partial(self._open_recent, path))

    def _open_recent(self, path: str, _checked: bool = False) -> None:
        self.open_paths([Path(path)])

    def _reload(self) -> None:
        files = [Path(f) for f in self._library.files if Path(f).is_file()]
        current = self._current
        self._library.clear()
        self._library.set_sources(self._make_sources())
        self._searched.clear()
        self._prepared = None
        self.open_paths(files, current.asset.key if current is not None else None)

    def _clear(self) -> None:
        self._controller.set_evaluator(None)
        self._library.clear()
        self._searched.clear()
        self._current = None
        self._prepared = None
        self._viewport.set_scene(_empty_scene(), {})
        self._rebuild_tree()
        self._show_properties(None)
        self._fill_meshes(None)
        self._update_overlay()
        self._transport.hide()
        self.setWindowTitle(APP_TITLE)

    def _edit_sources(self) -> None:
        dialog = _SourcesDialog(self._settings, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        dialog.apply_to(self._settings)
        self._settings.save()
        self._library.set_sources(self._make_sources())
        self._searched.clear()
        if self._current is not None:
            self._select(self._current, force=True)

    def _save_screenshot(self) -> None:
        name = self._current.asset.name if self._current is not None else "w3d"
        path, _ = QFileDialog.getSaveFileName(
            self, "Save screenshot", f"{Path(name).stem}.png", "PNG (*.png)"
        )
        if path:
            self._viewport.grabFramebuffer().save(path)
            self._status(f"Saved {path}")

    def _rebuild_tree(self) -> None:
        """Fill the tree from the library, keeping the selection and what was expanded."""
        root = self._tree.invisibleRootItem()
        expanded = {
            item.data(0, Qt.ItemDataRole.UserRole + 1)
            for item in (_walk(root) if root is not None else [])
            if item.isExpanded()
        }
        text = self._filter.text().strip().lower()
        self._tree.blockSignals(True)
        self._tree.clear()
        selected_item: QTreeWidgetItem | None = None
        for kind in TREE_KINDS:
            assets = self._library.assets(kind)
            category = QTreeWidgetItem([kind.value])
            category.setData(0, Qt.ItemDataRole.UserRole + 1, kind.value)
            category.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self._tree.addTopLevelItem(category)
            shown = 0
            for asset in assets:
                animations = (
                    self._library.animations_for(asset.hierarchy_name)
                    if kind in (AssetKind.HLOD, AssetKind.HIERARCHY)
                    else []
                )
                matching = [a for a in animations if text in a.name.lower()]
                if text and text not in asset.name.lower() and not matching:
                    continue
                shown += 1
                item = self._tree_item(asset, _Selection(asset))
                category.addChild(item)
                if self._is_current(_Selection(asset)):
                    selected_item = item
                for animation in (
                    matching if text and text not in asset.name.lower() else animations
                ):
                    child = self._tree_item(animation, _Selection(asset, animation))
                    item.addChild(child)
                    if self._is_current(_Selection(asset, animation)):
                        selected_item = child
                key = item.data(0, Qt.ItemDataRole.UserRole + 1)
                item.setExpanded(bool(text) or key in expanded)
            category.setText(0, f"{kind.value} ({shown})" if shown else kind.value)
            category.setExpanded(
                bool(text) or kind.value in expanded or (shown > 0 and not expanded)
            )
        if selected_item is not None:
            self._tree.setCurrentItem(selected_item)
            self._tree.scrollToItem(selected_item)
        self._tree.blockSignals(False)

    def _tree_item(self, asset: Asset, selection: _Selection) -> QTreeWidgetItem:
        item = QTreeWidgetItem([asset.name])
        item.setToolTip(0, asset.source)
        item.setData(0, Qt.ItemDataRole.UserRole, selection)
        key = f"{selection.asset.kind.value}/{selection.asset.name.lower()}"
        if selection.animation is not None:
            key += f"/{selection.animation.name.lower()}"
        item.setData(0, Qt.ItemDataRole.UserRole + 1, key)
        return item

    def _is_current(self, selection: _Selection) -> bool:
        current = self._current
        if current is None or current.asset.key != selection.asset.key:
            return False
        if (current.animation is None) != (selection.animation is None):
            return False
        return current.animation is None or (
            selection.animation is not None and current.animation.key == selection.animation.key
        )

    def _tree_menu(self, position: QPoint) -> None:
        item = self._tree.itemAt(position)
        selection = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        if not isinstance(selection, _Selection):
            return
        asset = selection.asset
        menu = QMenu(self)
        find = menu.addAction("Find animations", lambda: self._find_animations(asset))
        if find is not None:
            find.setEnabled(bool(asset.hierarchy_name))
        menu.addAction("Copy name", lambda: _copy(asset.name))
        menu.addAction("Copy file path", lambda: _copy(asset.source))
        viewport = self._tree.viewport()
        if viewport is not None:
            menu.exec(viewport.mapToGlobal(position))

    def _on_tree_selection(self) -> None:
        items = self._tree.selectedItems()
        selection = items[0].data(0, Qt.ItemDataRole.UserRole) if items else None
        if isinstance(selection, _Selection):
            self._select(selection)

    def _select(self, selection: _Selection, force: bool = False) -> None:
        """Show `selection`. Playing another animation on the model already shown only swaps
        the animation; anything else rebuilds the scene on the worker thread."""
        previous = self._current
        self._current = selection
        self._highlight(selection)
        prepared = self._prepared
        if (
            not force
            and prepared is not None
            and previous is not None
            and previous.asset.key == selection.asset.key
            and prepared.asset.key == selection.asset.key
        ):
            self._play(selection.animation, prepared)
            self._after_show(selection)
            return
        library = self._library
        self._status(f"Loading {selection.asset.name}…")
        self._run(
            "prepare",
            lambda: library.prepare(selection.asset, selection.animation),
            lambda result: self._show(selection, result),  # type: ignore[arg-type]
        )

    def _highlight(self, selection: _Selection) -> None:
        """Select `selection`'s row in the tree without showing it again."""
        root = self._tree.invisibleRootItem()
        for item in _walk(root) if root is not None else []:
            shown = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(shown, _Selection) and self._is_current(shown):
                if item is not self._tree.currentItem():
                    self._tree.blockSignals(True)
                    self._tree.setCurrentItem(item)
                    self._tree.blockSignals(False)
                    self._tree.scrollToItem(item)
                return

    def _show(self, selection: _Selection, prepared: Prepared) -> None:
        if self._current is not selection:
            return
        self._prepared = prepared
        self._controller.set_evaluator(None)
        self._viewport.set_scene(prepared.scene, prepared.textures)
        self._play(selection.animation, prepared, prepared.evaluator)
        self._fill_meshes(prepared)
        self._after_show(selection)
        notes = prepared.notes
        self._status(
            f"{len(notes)} note(s), see Properties" if notes else f"{selection.asset.name}"
        )
        self._maybe_find_animations(selection.asset)

    def _play(
        self, animation: Asset | None, prepared: Prepared, evaluator: PoseEvaluator | None = None
    ) -> None:
        if animation is not None and evaluator is None:
            hierarchy = prepared.scene.hierarchy
            chunk = animation.chunk
            if hierarchy is not None and chunk is not None:
                evaluator = PoseEvaluator(hierarchy, chunk)  # type: ignore[arg-type]
        self._controller.set_evaluator(evaluator)
        self._transport.setVisible(evaluator is not None)
        if evaluator is not None:
            self._slider.blockSignals(True)
            self._slider.setRange(0, max(evaluator.num_frames - 1, 0))
            self._slider.setValue(0)
            self._slider.blockSignals(False)
            self._controller.play()
        self._sync_play_button()
        self._update_overlay()

    def _after_show(self, selection: _Selection) -> None:
        asset = selection.asset
        title = (
            asset.name
            if selection.animation is None
            else (f"{asset.name} - {selection.animation.name}")
        )
        self.setWindowTitle(f"{title} - {APP_TITLE}")
        self._show_properties(selection)
        self._update_overlay()

    def _maybe_find_animations(self, asset: Asset) -> None:
        """Look up the skeleton's animation files the first time a model on it is shown."""
        name = asset.hierarchy_name.lower()
        if not name or name in self._searched:
            return
        if asset.kind not in (AssetKind.HLOD, AssetKind.HIERARCHY):
            return
        self._searched.add(name)
        self._find_animations(asset, quiet=True)

    def _find_animations(self, asset: Asset | None = None, quiet: bool = False) -> None:
        if asset is None:
            asset = self._current.asset if self._current is not None else None
        if asset is None or not asset.hierarchy_name:
            self._status("Select a model or skeleton first.")
            return
        library = self._library
        target = asset

        def done(result: object) -> None:
            added: list[Asset] = result  # type: ignore[assignment]
            if added:
                self._rebuild_tree()
            if added or not quiet:
                self._status(f"{len(added)} animation(s) found for {target.hierarchy_name}")

        self._run("find", lambda: library.find_animations(target), done)

    def _show_properties(self, selection: _Selection | None) -> None:
        rows: list[tuple[str, str]] = []
        if selection is not None:
            rows = describe(selection.asset)
            if selection.animation is not None:
                rows.append(("", ""))
                rows += [("Animation " + k.lower(), v) for k, v in describe(selection.animation)]
            prepared = self._prepared
            if prepared is not None and prepared.asset is selection.asset:
                rows.append(("Polygons", str(prepared.polygon_count)))
                rows += [("Note", note) for note in prepared.notes]
        self._properties.setRowCount(len(rows))
        for row, (label, value) in enumerate(rows):
            self._properties.setItem(row, 0, QTableWidgetItem(label))
            cell = QTableWidgetItem(value)
            cell.setToolTip(value)
            self._properties.setItem(row, 1, cell)

    def _fill_meshes(self, prepared: Prepared | None) -> None:
        self._meshes.blockSignals(True)
        self._meshes.clear()
        if prepared is not None:
            for mesh in prepared.scene.meshes:
                item = QListWidgetItem(mesh.name)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked)
                item.setToolTip(f"{len(mesh.indices) // 3} triangles, texture {mesh.texture}")
                self._meshes.addItem(item)
        self._meshes.blockSignals(False)

    def _on_mesh_toggled(self, item: QListWidgetItem) -> None:
        self._viewport.set_mesh_visible(item.text(), item.checkState() == Qt.CheckState.Checked)
        self._update_overlay()

    def _update_overlay(self) -> None:
        current = self._current
        overlay = self._overlay
        overlay.set_text(
            overlay.top_left,
            f"{current.asset.kind.value}: {current.asset.name}" if current is not None else "",
        )
        overlay.set_text(overlay.top_right, f"Polys {self._viewport.polygon_count}")
        evaluator = self._controller.evaluator
        if evaluator is None:
            overlay.set_text(overlay.bottom_right, "")
        else:
            overlay.set_text(
                overlay.bottom_right,
                f"Frame {int(self._controller.frame)}/{max(evaluator.num_frames - 1, 0)}"
                f" at {evaluator.frame_rate * self._controller.speed:g} fps",
            )

    def _on_frame_changed(self, frame: float) -> None:
        self._slider.blockSignals(True)
        self._slider.setValue(int(frame))
        self._slider.blockSignals(False)
        evaluator = self._controller.evaluator
        total = max(evaluator.num_frames - 1, 0) if evaluator is not None else 0
        self._frame_label.setText(f"  {int(frame)} / {total}")
        self._update_overlay()
        self._sync_play_button()

    def _sync_play_button(self) -> None:
        self._play_button.setText("Pause" if self._controller.playing else "Play")

    def _toggle_play(self) -> None:
        self._controller.toggle()
        self._sync_play_button()

    def _stop(self) -> None:
        self._controller.pause()
        self._controller.set_frame(0.0)
        self._sync_play_button()

    def _step(self, delta: int) -> None:
        evaluator = self._controller.evaluator
        if evaluator is None:
            return
        self._controller.pause()
        span = max(evaluator.num_frames - 1, 1)
        self._controller.set_frame(float((int(self._controller.frame) + delta) % (span + 1)))
        self._sync_play_button()

    def _step_back(self) -> None:
        self._step(-1)

    def _step_forward(self) -> None:
        self._step(1)

    def _on_scrub(self, value: int) -> None:
        self._controller.pause()
        self._controller.set_frame(float(value))
        self._sync_play_button()

    def _on_loop(self) -> None:
        self._settings.loop = self._loop_action.isChecked()
        self._controller.loop = self._settings.loop
        self._settings.save()

    def _set_speed(self, speed: float) -> None:
        self._settings.speed = speed
        self._controller.speed = speed
        self._settings.save()
        self._update_overlay()

    def _on_view_toggles(self) -> None:
        self._settings.wireframe = self._wireframe_action.isChecked()
        self._settings.show_bones = self._bones_action.isChecked()
        self._viewport.set_wireframe(self._settings.wireframe)
        self._viewport.set_show_bones(self._settings.show_bones)
        self._settings.save()

    def _on_auto_rotate(self) -> None:
        if self._rotate_action.isChecked():
            self._rotate_timer.start()
        else:
            self._rotate_timer.stop()

    def _set_lighting(self, preset: str) -> None:
        self._settings.lighting = preset
        self._viewport.set_lighting(preset)
        self._settings.save()

    def _set_background(self, color: tuple[float, float, float] | None) -> None:
        self._settings.background = list(color) if color is not None else None
        self._viewport.set_background(color)
        self._settings.save()

    def _pick_background(self) -> None:
        current = self._settings.background or [0.5, 0.5, 0.5]
        color = QColorDialog.getColor(QColor.fromRgbF(*current), self, "Background colour")
        if color.isValid():
            self._set_background((color.redF(), color.greenF(), color.blueF()))


def _first_to_show(assets: list[Asset]) -> Asset | None:
    """What to show after opening a file: its model, else its skeleton, else anything."""
    for kind in (AssetKind.HLOD, AssetKind.HIERARCHY, AssetKind.MESH, AssetKind.TEXTURE):
        for asset in assets:
            if asset.kind is kind:
                return asset
    return assets[0] if assets else None


def _submenu(parent: QMenuBar | QMenu, title: str) -> QMenu:
    menu = parent.addMenu(title)
    if menu is None:
        raise RuntimeError(f"Qt refused to add the {title!r} menu")
    return menu


def _walk(root: QTreeWidgetItem) -> list[QTreeWidgetItem]:
    items: list[QTreeWidgetItem] = []
    for index in range(root.childCount()):
        child = root.child(index)
        if child is not None:
            items.append(child)
            items += _walk(child)
    return items


def _copy(text: str) -> None:
    clipboard = QGuiApplication.clipboard()
    if clipboard is not None:
        clipboard.setText(text)


def _empty_scene() -> Scene:
    return Scene(meshes=[], bounds=((0.0, 0.0, 0.0), (0.0, 0.0, 0.0)), bones=[], diagnostics=[])
