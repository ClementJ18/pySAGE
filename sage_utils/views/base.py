"""The primitives every view module builds on: the `safe` degradation guard, raw-field
readers, generic model traversal, and the tiny display formatters."""

from sage_ini.model.inheritance import inherited_modules

__all__ = [
    "all_modules",
    "find_behavior",
    "fmt_stat",
    "percent",
    "safe",
    "upgrade_names",
]


def safe(getter, default=None):
    try:
        return getter()
    except Exception:  # noqa: BLE001  (lazy conversion may raise; UI degrades gracefully)
        return default


def upgrade_names(raw) -> list[str]:
    """Split a raw upgrade field (a name or whitespace-separated names) into names."""
    if raw is None:
        return []
    values = raw if isinstance(raw, list) else [raw]
    names: list[str] = []
    for value in values:
        names.extend(str(value).split())
    return names


def all_modules(obj):
    """The behavior modules `obj` runs, its own first, then those it inherits: a module a
    `ChildObject` removes, replaces or redeclares under the same tag is left out
    (`sage_ini.model.inheritance`)."""
    yield from inherited_modules(obj)


def find_behavior(obj, behavior_type):
    """The first module of `behavior_type` `obj` runs (`all_modules`), or None."""
    return next((m for m in inherited_modules(obj) if isinstance(m, behavior_type)), None)


def percent(value) -> str:
    """A damage scalar as a rounded percentage: 1.0 -> '100%', 1.254 -> '125%'."""
    try:
        return f"{round(float(value) * 100)}%"
    except (TypeError, ValueError):
        return str(value)


def fmt_stat(value) -> str:
    """A numeric stat rounded to a whole number for display, or an em dash when absent."""
    return "-" if value is None else str(round(float(value)))
