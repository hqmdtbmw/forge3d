"""Action compiler v0: typed adjustments -> validated scene edits, instantly.

    "make the big ball red"   "move the small ball left 0.3"   "ball 2 bigger"
    "add a blue ball"          "remove the red ball"            "brighter"

No model is needed to run it, which is the point of the one-shot law: a weak or
blind model (or a person typing) only has to say what it wants in plain words.
The engine resolves which object is meant, applies the edit, then re-runs the
physics repair so the result is always physically valid (an enlarged ball is
lifted out of the floor, a moved ball lands where gravity puts it), and shows
a noise-free preview. Anything it can't parse is refused with the reason,
never guessed.
"""

from __future__ import annotations

import re
import time

import numpy as np

from .perfect.repair import rebuild, settle as _settle
from .render.scene import Material, Scene, Sphere

COLOURS = {"red": (0.75, 0.12, 0.10), "green": (0.15, 0.55, 0.20), "blue": (0.10, 0.25, 0.70),
           "yellow": (0.85, 0.75, 0.15), "orange": (0.85, 0.40, 0.10), "white": (0.85, 0.85, 0.85),
           "black": (0.04, 0.04, 0.04), "grey": (0.45, 0.45, 0.45), "gray": (0.45, 0.45, 0.45),
           "purple": (0.45, 0.15, 0.60), "pink": (0.85, 0.45, 0.60), "brown": (0.40, 0.25, 0.12)}
# finishes: (metallic, roughness, base colour or None to keep it); "matte" is the exact Lambertian
FINISHES = {"chrome": (1.0, 0.05, (0.95, 0.95, 0.95)), "gold": (1.0, 0.25, (0.98, 0.78, 0.34)),
            "silver": (1.0, 0.15, (0.97, 0.96, 0.91)), "copper": (1.0, 0.3, (0.95, 0.64, 0.54)),
            "metal": (1.0, 0.3, None), "metallic": (1.0, 0.3, None),
            "shiny": (None, 0.12, None), "glossy": (None, 0.2, None), "polished": (None, 0.08, None),
            "rough": (None, 0.8, None), "matte": ("lambert", None, None)}
DIRS = {"left": (-1, 0, 0), "right": (1, 0, 0), "forward": (0, 0, 1), "back": (0, 0, -1),
        "backward": (0, 0, -1), "up": (0, 1, 0), "down": (0, -1, 0)}


class ActionError(ValueError):
    pass


def _target(scene: Scene, words: str) -> list[int]:
    n = len(scene.spheres)
    if n == 0:
        raise ActionError("there are no objects to change")
    m = re.search(r"\b(?:ball|sphere|object)\s+(\d+)\b", words)
    if m:
        k = int(m.group(1)) - 1
        if not 0 <= k < n:
            raise ActionError(f"there is no object {k + 1}; objects are numbered 1 to {n}")
        return [k]
    if re.search(r"\b(all|everything|every)\b", words):
        return list(range(n))
    radii = [s.radius for s in scene.spheres]
    if re.search(r"\b(big|biggest|large|largest)\b", words):
        return [int(np.argmax(radii))]
    if re.search(r"\b(small|smallest|little|tiny)\b", words):
        return [int(np.argmin(radii))]
    for name, rgb in COLOURS.items():
        if re.search(rf"\bthe {name}\b", words):
            alb = np.array([scene.materials[s.material].albedo for s in scene.spheres])
            return [int(np.argmin(np.linalg.norm(alb - np.array(rgb), axis=1)))]
    mats = [scene.materials[s.material] for s in scene.spheres]
    rough = np.array([1.0 if m.roughness is None else m.roughness for m in mats])
    metal = np.array([m.metallic or 0.0 for m in mats])
    for name, (fm, fr, rgb) in FINISHES.items():
        if not re.search(rf"\bthe {name}\b", words):
            continue
        if rgb is not None:      # gold, silver, copper, chrome: nearest such metal
            alb = np.array([m.albedo for m in mats])
            cost = np.linalg.norm(alb - np.array(rgb), axis=1) + (1 - metal)
            return [int(np.argmin(cost))]
        if fm == 1.0:            # "the metal ball"
            return [int(np.argmax(metal))]
        if fm == "lambert" or name == "rough":
            return [int(np.argmax(rough))]
        return [int(np.argmin(rough))]   # shiny, glossy, polished
    if n == 1:
        return [0]
    raise ActionError("which object? say 'ball 2', 'the big ball', 'the red ball' or 'all'")


def apply(scene: Scene, text: str, settle_edits: bool = True) -> tuple[Scene, str]:
    """Apply one typed adjustment. Returns (new scene, what was done).
    settle_edits=False leaves positions as edited (a live world simulates the rest)."""
    def settle(sc):
        return _settle(sc) if settle_edits else (sc, [])
    words = " " + text.lower().strip() + " "
    spheres = list(scene.spheres)
    mats = list(scene.materials)

    if re.search(r"\b(brighter|darker)\b", words):
        g = 1.4 if "brighter" in words else 1 / 1.4
        return rebuild(scene, environment=tuple(v * g for v in scene.environment)), \
            f"light x{g:.2f}"

    m = re.search(r"\badd (?:a |an )?(\w+ )?(ball|sphere)\b", words)
    if m:
        colour = (m.group(1) or "grey").strip()
        if colour not in COLOURS:
            raise ActionError(f"unknown colour {colour!r}")
        mats.append(Material(COLOURS[colour]))
        r = float(np.median([s.radius for s in spheres])) if spheres else 0.3
        x = max((s.center[0] + s.radius for s in spheres), default=0.0) + r * 1.2
        spheres.append(Sphere((x, 5.0, 0.0), r, len(mats) - 1))
        out, _ = settle(rebuild(scene, materials=mats, spheres=spheres))
        return out, f"added a {colour} ball"

    targets = _target(scene, words)

    if re.search(r"\b(remove|delete)\b", words):
        keep = [s for i, s in enumerate(spheres) if i not in targets]
        out, _ = settle(rebuild(scene, spheres=keep))
        return out, f"removed object(s) {[t + 1 for t in targets]}"

    # the property asked for is the last colour or finish word ("make the gold ball red" -> red);
    # earlier ones describe which object is meant
    words_only = words.strip()
    props = [(mm.start(), name) for name in list(FINISHES) + list(COLOURS)
             for mm in re.finditer(rf"\b{name}\b", words_only)]
    asks = re.search(r"\b(?:make|paint|colou?r|turn)\b", words_only)
    if props and (asks or words_only.endswith(max(props)[1])):
        _, name = max(props)
        for t in targets:
            old = mats[spheres[t].material]
            if name in FINISHES:
                metal, rough, rgb = FINISHES[name]
                base = rgb or old.albedo
                if metal == "lambert":
                    new = Material(base)
                else:
                    new = Material(base, old.metallic if metal is None else metal,
                                   rough if rough is not None else old.roughness)
                    if new.metallic is None:
                        new = Material(base, 0.0, new.roughness)
            else:
                new = Material(COLOURS[name], old.metallic, old.roughness)   # a new colour keeps the finish
            mats.append(new)
            s = spheres[t]
            spheres[t] = Sphere(s.center, s.radius, len(mats) - 1)
        return rebuild(scene, materials=mats, spheres=spheres), f"object(s) {[t + 1 for t in targets]} -> {name}"

    m = re.search(r"\b(bigger|larger|smaller)\b(?:\s+by\s+(\d*\.?\d+))?", words)
    if m:
        f = float(m.group(2)) if m.group(2) else 1.25
        f = f if m.group(1) != "smaller" else 1 / f
        for t in targets:
            s = spheres[t]
            spheres[t] = Sphere(s.center, s.radius * f, s.material)
        out, _ = settle(rebuild(scene, spheres=spheres))
        return out, f"object(s) {[t + 1 for t in targets]} scaled x{f:.2f}"

    m = re.search(r"\bmove\b.*\b(" + "|".join(DIRS) + r")\b(?:\s+(?:by\s+)?(\d*\.?\d+))?", words)
    if m:
        step = float(m.group(2)) if m.group(2) else None
        d = np.array(DIRS[m.group(1)], dtype=float)
        for t in targets:
            s = spheres[t]
            spheres[t] = Sphere(tuple(np.asarray(s.center) + d * (step if step is not None else s.radius)),
                                s.radius, s.material)
        out, _ = settle(rebuild(scene, spheres=spheres))
        return out, f"object(s) {[t + 1 for t in targets]} moved {m.group(1)}"

    raise ActionError(f"I don't know how to do {text!r} yet")


def timed_apply(scene: Scene, text: str):
    """Apply + noise-free preview; returns (scene, frame, message, milliseconds)."""
    from .render.preview import shade
    t0 = time.perf_counter()
    out, msg = apply(scene, text)
    frame = shade(out)
    return out, frame, msg, (time.perf_counter() - t0) * 1000
