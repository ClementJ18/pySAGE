"""The modules an object runs and the draws it shows, assembled as the engine does for a
`ChildObject`: it starts from its parent's, drops those its `RemoveModule` tags name, swaps
those its `ReplaceModule` blocks name, adds its `AddModule` modules, then its own; an own module
that redeclares an inherited module's tag takes that module's place. Tags compare in any case.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator

__all__ = ["inherited_modules", "object_draws", "object_modules", "template_chain"]


def template_chain(obj: object) -> list[object]:
    """The template, then the templates it inherits from, each once."""
    chain: list[object] = []
    current: object | None = obj
    while current is not None and all(current is not seen for seen in chain):
        chain.append(current)
        current = getattr(current, "parent", None)
    return chain


def _tag(module: object) -> str:
    return str(getattr(module, "tag", None) or "").lower()


def _removed_tags(owner: object) -> set[str]:
    """The tags `owner` itself removes, read from its own fields: through a `ChildObject` the
    attribute would come from the parent when the child names none."""
    fields = getattr(owner, "_fields", None)
    raw = fields.get("RemoveModule") if isinstance(fields, dict) else None
    values = raw if isinstance(raw, list) else [raw] if raw is not None else []
    return {word.lower() for value in values for word in str(value).split()}


def _wrapped(owner: object, group: str) -> list[tuple[object, object]]:
    """`(wrapper, module)` for each of `owner`'s `AddModule` / `ReplaceModule` blocks."""
    return [
        (wrapper, getattr(wrapper, "module", None)) for wrapper in getattr(owner, group, None) or []
    ]


def _first_word(value: object) -> str:
    words = str(value or "").split()
    return words[0] if words else ""


def _assemble(
    obj: object, own: Callable[[object], list], wanted: Callable[[object], bool]
) -> list[object]:
    modules: list[object] = []
    for depth, owner in enumerate(reversed(template_chain(obj))):
        removed = _removed_tags(owner)
        replacements = {
            _first_word(getattr(wrapper, "name", None)).lower(): module
            for wrapper, module in _wrapped(owner, "ReplaceModule")
        }
        kept: list[object] = []
        for module in modules:
            tag = _tag(module)
            if tag and tag in removed:
                continue
            if tag and tag in replacements:
                replacement = replacements[tag]
                if replacement is not None and wanted(replacement):
                    kept.append(replacement)
                continue
            kept.append(module)
        kept += [m for _, m in _wrapped(owner, "AddModule") if m is not None and wanted(m)]
        if not depth:
            modules = kept + list(own(owner))
            continue
        positions = {_tag(m): i for i, m in enumerate(kept) if _tag(m)}
        for module in own(owner):
            index = positions.get(_tag(module)) if _tag(module) else None
            if index is None:
                kept.append(module)
            else:
                kept[index] = module
        modules = kept
    return modules


def _is_draw(module: object) -> bool:
    from sage_ini.model.objects import Draw  # noqa: PLC0415 - avoids an import cycle

    return isinstance(module, Draw)


def object_draws(obj: object) -> list[object]:
    """The `Draw` modules the object shows, in the engine's order."""
    return _assemble(obj, lambda owner: getattr(owner, "Draw", None) or [], _is_draw)


def object_modules(obj: object) -> list[object]:
    """The behaviour and body modules the object runs, in the engine's order."""
    return _assemble(
        obj, lambda owner: getattr(owner, "modules", None) or [], lambda m: not _is_draw(m)
    )


def inherited_modules(obj: object) -> Iterator[object]:
    """`object_modules`, the object's own first, then each parent's in turn."""
    live = {id(module) for module in object_modules(obj)}
    seen: set[int] = set()
    for owner in template_chain(obj):
        brought = [
            *(getattr(owner, "modules", None) or []),
            *(m for _, m in _wrapped(owner, "AddModule")),
            *(m for _, m in _wrapped(owner, "ReplaceModule")),
        ]
        for module in brought:
            if module is not None and id(module) in live and id(module) not in seen:
                seen.add(id(module))
                yield module
