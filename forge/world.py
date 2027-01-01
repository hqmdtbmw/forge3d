"""Compile a strict static OBJ subset into a shared occupancy field and web player."""

import argparse
import json
from pathlib import Path

# Unit cube, Y up. Cyclic shifts preserve winding.
CORNERS = [(x, y, z) for y in range(2) for z in range(2) for x in range(2)]
FACES = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1),
         (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]


def _cycle(face):
    return min(face[k:] + face[:k] for k in range(4))


def distill(lines):
    """Recognise closed, outward unit boxes by topology, ignoring object labels."""
    vertices, cells, faces = [], set(), []
    for number, line in enumerate(lines, 1):
        tokens = line.partition("#")[0].split()
        if not tokens:
            continue
        tag, *args = tokens
        if tag in ("o", "g"):
            continue
        if tag == "v" and len(args) == 3:
            p = tuple(map(float, args))
            if not all(v.is_integer() and 0 <= v <= 4096 for v in p):
                raise ValueError(f"line {number}: expected grid coordinates")
            vertices.append(tuple(map(int, p)))
        elif tag == "f" and len(args) == 4:
            indices = list(map(int, args))
            if not all(1 <= i <= len(vertices) for i in indices):
                raise ValueError(f"line {number}: bad vertex index")
            faces.append(tuple(vertices[i-1] for i in indices))
            if len(faces) == 6:
                x, y, z = map(min, zip(*(v for face in faces for v in face)))
                corners = [(x+a, b, z+c) for a, b, c in CORNERS]
                expected = {_cycle(tuple(corners[i] for i in f)) for f in FACES}
                if y or {_cycle(f) for f in faces} != expected or (x, z) in cells:
                    raise ValueError(f"line {number}: unsupported or duplicate solid")
                cells.add((x, z))
                faces.clear()
        else:
            raise ValueError(f"line {number}: unsupported OBJ statement {tag}")
    if faces or not cells:
        raise ValueError("incomplete world")
    w = max(x for x, z in cells) + 1
    h = max(z for x, z in cells) + 1
    if w * h > 1_000_000:
        raise ValueError("world exceeds cell budget")
    rows = [''.join('#' if (x, z) in cells else '.' for x in range(w)) for z in range(h)]
    if any('.' in edge for edge in (rows[0], rows[-1])) or any(
            r[0] != '#' or r[-1] != '#' for r in rows):
        raise ValueError("world must be enclosed")
    floor = [(x, z) for z, row in enumerate(rows) for x, c in enumerate(row) if c == '.']
    if len(floor) < 2:
        raise ValueError("need two walkable cells")
    queue = [floor[0]]
    seen = set(queue)
    for x, z in queue:
        for p in ((x+1, z), (x-1, z), (x, z+1), (x, z-1)):
            if rows[p[1]][p[0]] == '.' and p not in seen:
                seen.add(p)
                queue.append(p)
    if len(seen) != len(floor):
        raise ValueError("disconnected floor")
    palette = list(dict.fromkeys(rows))
    return dict(version=1, palette=palette, row_ids=[palette.index(r) for r in rows],
                start=queue[0], goal=queue[-1])


def fixture(n=256):
    """Synthetic slalom course with alternating openings, exported as raw quads."""
    index = 1
    for z in range(n):
        for x in range(n):
            if x not in (0, n-1) and z not in (0, n-1):
                if x % 5 or (z < 3 if x % 10 else z >= n-3):
                    continue
            for a, b, c in CORNERS:
                yield f"v {x+a} {b} {z+c}\n"
            for face in FACES:
                yield "f " + " ".join(str(index+i) for i in face) + "\n"
            index += 8


def build(source, output):
    with source.open() as f:
        world = distill(f)
    data = json.dumps(world, separators=(',', ':'))
    player = Path(__file__).with_name("world.html").read_text()
    output.mkdir(parents=True, exist_ok=True)
    (output / "world.json").write_text(data)
    (output / "play.html").write_text(player.replace("WORLD_DATA", data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fixture", action="store_true", help="create a new synthetic OBJ")
    args = parser.parse_args()
    if args.fixture:
        with args.source.open("x") as f:
            f.writelines(fixture())
    build(args.source, args.output)
