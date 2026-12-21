"""The viewer's saved preferences: recent files, where to look up skeletons and textures, and the
view toggles, kept as JSON in the per-user config folder (`sage_utils.config`)."""

from dataclasses import asdict, dataclass, field, fields

from sage_utils.config import read_json, write_json

__all__ = ["MAX_RECENT", "ViewerSettings"]

_APP = "sage_w3d_viewer"
_FILE = "settings.json"
MAX_RECENT = 10


@dataclass(slots=True)
class ViewerSettings:
    recent_files: list[str] = field(default_factory=list)
    art_directories: list[str] = field(default_factory=list)
    archives: list[str] = field(default_factory=list)
    auto_art_root: bool = True
    lighting: str = "Default"
    # 0-1 RGB, or None for the theme's canvas colour.
    background: list[float] | None = None
    show_bones: bool = False
    wireframe: bool = False
    loop: bool = True
    speed: float = 1.0

    @classmethod
    def load(cls) -> "ViewerSettings":
        """The saved settings; any value missing or of the wrong type keeps its default."""
        saved = read_json(_APP, _FILE, {})
        settings = cls()
        if not isinstance(saved, dict):
            return settings
        for item in fields(cls):
            value = saved.get(item.name)
            default = getattr(settings, item.name)
            if value is None:
                continue
            if isinstance(default, list) and isinstance(value, list):
                setattr(settings, item.name, [v for v in value if isinstance(v, str)])
            elif item.name == "background" and isinstance(value, list) and len(value) == 3:
                setattr(settings, item.name, [float(v) for v in value])
            elif isinstance(default, bool) and isinstance(value, bool):
                setattr(settings, item.name, value)
            elif isinstance(default, float) and isinstance(value, (int, float)):
                setattr(settings, item.name, float(value))
            elif isinstance(default, str) and isinstance(value, str):
                setattr(settings, item.name, value)
        return settings

    def save(self) -> None:
        write_json(_APP, _FILE, asdict(self))

    def add_recent(self, path: str) -> None:
        """Put `path` first in the recent files, keeping at most `MAX_RECENT`."""
        kept = [p for p in self.recent_files if p.lower() != path.lower()]
        self.recent_files = [path, *kept][:MAX_RECENT]
