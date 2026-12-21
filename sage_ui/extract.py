"""The Extract Images dialog: crop a command set's button icons out of textures.

Seeded with a unit's active command set buttons; the user loads image sources, previews
a button's cropped icon and saves one or all. Optional toggles frame a command-button icon
with its active/passive ability overlay (as the wiki's icons are), or center the crop on
the parchment portrait background. The Qt wrapper around the headless `sage_utils.textures`.
"""

from pathlib import Path

from PIL import Image
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from sage_utils.textures import (
    TextureSource,
    ability_overlay,
    composite_on_background,
    crop_mapped_image,
    default_background,
    frame_icon,
)
from sage_utils.views import flatten_button_images
from sage_utils.widgets import CopyableLabel as QLabel
from sage_utils.widgets import SourceLoader, card, pil_to_pixmap

# Image sources are remembered under their own app key, separate from the data sources.
TEXTURE_SOURCES_APP = "sage_ui_textures"


class ExtractImageDialog(QDialog):
    """Crop and save the button icons of one unit's command set. `entries` are the
    `command_button_images` dicts, flattened to one row per image; a button with no image
    is a row with `image` None (shown but not selectable)."""

    def __init__(self, unit_label: str, command_set_name: str, entries, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Extract Images")
        self.resize(820, 560)
        self._entries = flatten_button_images(entries)
        self._source: TextureSource | None = None
        self._background = default_background()  # parchment behind portraits, if bundled

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(12)

        heading = QLabel(f"{unit_label}  ·  {command_set_name or 'icons'}")
        heading.setObjectName("objName")
        root.addWidget(heading)

        # Indexing the texture archives runs on the shared SourceLoader (the same controller the
        # data sources use); it owns the panel, its Load button and the background build.
        self.loader = SourceLoader(
            self,
            build=lambda sources, _progress: TextureSource(sources),
            app_name=TEXTURE_SOURCES_APP,
            on_loaded=self._on_textures_loaded,
            on_failed=self._on_textures_failed,
            collapse_on_load=True,
            verb="Indexing",
            noun="image source",
            empty_message="Add an image folder or .big file first.",
            title="IMAGE SOURCES",
            expanded_hint="IMAGE SOURCES - texture folders / .big archives with the .dds files",
            item_label=lambda kind, path: f"[{kind}]  {Path(path).name}  -  {path}",
            list_max_height=120,
            show_status=True,
        )
        self.sources_panel = self.loader.panel
        self.status = self.sources_panel.status
        self.loader.restore_saved()
        root.addWidget(self.sources_panel)

        body = QHBoxLayout()
        body.setSpacing(12)

        list_card, list_layout = card("Buttons")
        self.button_list = QListWidget()
        self.button_list.currentRowChanged.connect(self._on_select)
        list_layout.addWidget(self.button_list)
        body.addWidget(list_card, 1)

        preview_card, preview_layout = card("Preview")
        self.preview = QLabel("Load an image source, then pick a button.")
        self.preview.setObjectName("muted")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(260, 260)
        self.preview.setWordWrap(True)
        preview_layout.addWidget(self.preview, 1)
        body.addWidget(preview_card, 1)

        root.addLayout(body, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.overlay_button = QPushButton("Overlay on background")
        self.overlay_button.setCheckable(True)
        self.overlay_button.setToolTip(
            "Center the image on the parchment portrait background"
            if self._background is not None
            else "No background image is bundled"
        )
        self.overlay_button.setEnabled(self._background is not None)
        self.overlay_button.toggled.connect(self._on_background_toggled)
        actions.addWidget(self.overlay_button)
        has_frames = ability_overlay("active") is not None
        self.frame_button = QPushButton("Ability frame")
        self.frame_button.setCheckable(True)
        self.frame_button.setToolTip(
            "Frame command-button icons with the active / passive ability overlay"
            if has_frames
            else "No ability overlay is bundled"
        )
        self.frame_button.setEnabled(has_frames)
        self.frame_button.toggled.connect(self._on_frame_toggled)
        actions.addWidget(self.frame_button)
        actions.addStretch(1)
        self.save_one_button = QPushButton("Save image…")
        self.save_one_button.setToolTip("Save the selected button's icon as a PNG")
        self.save_one_button.clicked.connect(self._save_one)
        self.save_all_button = QPushButton("Save all…")
        self.save_all_button.setToolTip("Save every button's icon into a chosen folder")
        self.save_all_button.clicked.connect(self._save_all)
        self.save_all_button.setObjectName("primary")
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        for button in (self.save_one_button, self.save_all_button, close):
            actions.addWidget(button)
        root.addLayout(actions)

        self._populate_buttons()
        self._update_actions()

    def _populate_buttons(self) -> None:
        """List every button; those with no icon are shown disabled (nothing to crop)."""
        for entry in self._entries:
            has_image = entry["image"] is not None
            label = entry["text"] if has_image else f"{entry['text']}  (no image)"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, entry)
            if not has_image:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            self.button_list.addItem(item)

    def _on_textures_loaded(self, source: TextureSource) -> None:
        self._source = source
        # The shared loader has already re-enabled Load and collapsed the panel.
        self.status.setText(f"Indexed {len(source)} texture(s). Pick a button to preview.")
        self._update_actions()
        self._refresh_preview()

    def _on_textures_failed(self, message: str) -> None:
        # The shared loader has already re-enabled Load.
        self.status.setText(f"Could not index the image sources - {message}")

    def _current_entry(self) -> dict | None:
        item = self.button_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def _on_select(self, _row: int) -> None:
        self._refresh_preview()
        self._update_actions()

    def _refresh_preview(self) -> None:
        entry = self._current_entry()
        if self._source is None:
            self._set_preview_message("Load an image source, then pick a button.")
            return
        if entry is None or entry["image"] is None:
            self._set_preview_message("Pick a button with an icon.")
            return
        picture = crop_mapped_image(self._source, entry["image"])
        if picture is None:
            texture = getattr(entry["image"], "Texture", "?")
            self._set_preview_message(f"Texture not found in the sources:\n{texture}")
            return
        picture = self._compose(picture, entry)
        pixmap = pil_to_pixmap(picture)
        # Scale down to fit the preview box, but never upscale a small icon past 2x.
        target = min(self.preview.width(), self.preview.height(), picture.width * 2)
        if target > 0 and (pixmap.width() > target or pixmap.height() > target):
            pixmap = pixmap.scaled(
                target,
                target,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        self.preview.setText("")
        self.preview.setPixmap(pixmap)

    def _on_background_toggled(self, checked: bool) -> None:
        if checked:  # the frame and the parchment are alternatives
            self.frame_button.setChecked(False)
        self._refresh_preview()

    def _on_frame_toggled(self, checked: bool) -> None:
        if checked:
            self.overlay_button.setChecked(False)
        self._refresh_preview()

    def _compose(self, picture: Image.Image, entry: dict) -> Image.Image:
        """The crop as the toggles ask: framed with the entry's ability overlay (command
        buttons only; the portrait and object button stay bare), or centered on the parchment
        background, else as-is. Honoured by both the preview and the save actions so a saved
        PNG matches the preview."""
        if self.frame_button.isChecked():
            overlay = ability_overlay(entry.get("overlay"))
            return frame_icon(picture, overlay) if overlay is not None else picture
        if self.overlay_button.isChecked() and self._background is not None:
            return composite_on_background(picture, self._background)
        return picture

    def _set_preview_message(self, text: str) -> None:
        self.preview.setPixmap(QPixmap())
        self.preview.setText(text)

    def _update_actions(self) -> None:
        entry = self._current_entry()
        loaded = self._source is not None
        self.save_one_button.setEnabled(loaded and entry is not None and entry["image"] is not None)
        self.save_all_button.setEnabled(loaded and any(e["image"] for e in self._entries))

    def _save_one(self) -> None:
        entry = self._current_entry()
        if self._source is None or entry is None or entry["image"] is None:
            return
        picture = crop_mapped_image(self._source, entry["image"])
        if picture is None:
            QMessageBox.warning(
                self, "Not found", f"The texture for “{entry['text']}” isn't in the sources."
            )
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save image", f"{entry['name']}.png", "PNG image (*.png)"
        )
        if not path:
            return
        self._compose(picture, entry).save(path)
        self.status.setText(f"Saved {Path(path).name}.")

    def _save_all(self) -> None:
        if self._source is None:
            return
        folder = QFileDialog.getExistingDirectory(self, "Save all icons to a folder")
        if not folder:
            return
        saved, missing = 0, []
        for entry in self._entries:
            if entry["image"] is None:
                continue
            picture = crop_mapped_image(self._source, entry["image"])
            if picture is None:
                missing.append(entry["text"])
                continue
            self._compose(picture, entry).save(str(Path(folder) / f"{entry['name']}.png"))
            saved += 1
        message = f"Saved {saved} icon(s) to {folder}."
        if missing:
            message += f"\n\n{len(missing)} texture(s) not found:\n" + "\n".join(missing)
        QMessageBox.information(self, "Save all", message)
        self.status.setText(f"Saved {saved} icon(s).")
