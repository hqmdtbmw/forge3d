"""Semantic parts: every piece of a FORGE recipe stays separate and replaceable.

Body, garments, hair, accessories, materials (and, as they land, rig and
motion) are named parts of the recipe, never baked into each other. These
operations edit one part and prove nothing else moved: each returns the recipe
plus a check that every other part is byte-for-byte unchanged.
"""

from __future__ import annotations

import copy
import json

KINDS = ("spheres", "boxes", "meshes")


def part_names(recipe: dict) -> list[str]:
    return [e.get("name", f"{k}[{i}]") for k in KINDS for i, e in enumerate(recipe.get(k, []))]


def _entries(recipe: dict) -> dict:
    """name -> (kind, entry, material albedo) for every named part."""
    out = {}
    mats = recipe.get("materials", [])
    for k in KINDS:
        for i, e in enumerate(recipe.get(k, [])):
            name = e.get("name", f"{k}[{i}]")
            alb = mats[e.get("material", 0)]["albedo"] if mats else None
            out[name] = (k, {kk: v for kk, v in e.items() if kk != "material"}, alb)
    return out


def _canon(x) -> str:
    return json.dumps(x, sort_keys=True, separators=(",", ":"))


def untouched(before: dict, after: dict, changed: set[str]) -> bool:
    """True if every part not in `changed` is identical (geometry and colour)."""
    a, b = _entries(before), _entries(after)
    keep = set(a) - changed
    return all(n in b and _canon(a[n]) == _canon(b[n]) for n in keep)


def remove_part(recipe: dict, name: str) -> dict:
    out = copy.deepcopy(recipe)
    found = False
    for k in KINDS:
        kept = [e for e in out.get(k, []) if e.get("name") != name]
        found |= len(kept) != len(out.get(k, []))
        out[k] = kept
    if not found:
        raise KeyError(f"no part named {name!r}; parts: {part_names(recipe)}")
    return out


def take_part(recipe: dict, name: str) -> tuple[str, dict, tuple]:
    for k in KINDS:
        for e in recipe.get(k, []):
            if e.get("name") == name:
                return k, e, tuple(recipe["materials"][e.get("material", 0)]["albedo"])
    raise KeyError(f"no part named {name!r}")


def add_part(recipe: dict, kind: str, entry: dict, albedo) -> dict:
    out = copy.deepcopy(recipe)
    if not out.get("materials"):
        # a recipe without materials renders with Scene's default grey at index 0;
        # keep that default so existing parts don't pick up the new part's colour
        out["materials"] = [{"albedo": [0.8, 0.8, 0.8]}]
    out["materials"].append({"albedo": list(albedo)})
    e = copy.deepcopy(entry)
    e["material"] = len(out["materials"]) - 1
    out.setdefault(kind, []).append(e)
    return out


def swap_part(recipe: dict, old: str, donor: dict, new: str) -> dict:
    """Replace part `old` with part `new` taken from another recipe."""
    kind, entry, alb = take_part(donor, new)
    return add_part(remove_part(recipe, old), kind, entry, alb)
