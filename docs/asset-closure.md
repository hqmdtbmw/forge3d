# Safe source dependency closure for OBJ import

`forge.distill` reads the selected OBJ and its MTL dependencies within an
explicit asset root. The default root is the OBJ's directory. References may
walk to a sibling only when the caller has selected a common ancestor root.

```sh
python -m forge.distill project/models/part.obj \
  --asset-root project --out build/part.forge.json --report build/part.report.json
python -m pytest -q tests/test_asset_closure.py tests/test_compile_distill.py
```

## Resolution and provenance

- Paths are normalized relative to the source OBJ's directory. Absolute paths,
  drive/UNC paths, escaping parent traversal, Windows device names and
  alternate streams are rejected. Symlinks are not followed.
- On POSIX, directory-descriptor opens use `O_NOFOLLOW`; on other platforms
  the fallback rejects links and checks the opened file identity. For hostile
  concurrent writers, use a read-only isolated root; a portable fallback is
  not a substitute for OS sandboxing.
- The OBJ is read as bounded UTF-8 lines and hashed as parsed. Each resolved
  MTL is read once, bounded to 32 MiB, hashed and parsed from those same bytes.
  Missing libraries are recorded and block full-asset fidelity.
- `forge.asset-closure/1` hashes a canonical manifest containing the raw
  source hash/size and ordered, named dependency records. It replaces the old
  ambiguous concatenation of file bytes. Fingerprints will change from the
  previous scheme. Reported input bytes count the OBJ and unique resolved MTL
  files, not unimported textures or a full game installation.
- MTL v0 imports RGB diffuse `Kd` only. Opacity, specular, maps, other
  directives, missing/duplicate material definitions and out-of-range
  colours are reported as unsupported, so the full-asset gate cannot silently
  pass. Non-finite colour values are rejected. Texture bytes are not loaded
  until a future resolver supports them.
- The output and report must not overwrite the source or its dependencies,
  including through hard links.

## Next gate

A full source closure needs typed texture, normal, animation, rig and geometry
resources, their roles and licences, streamed hashes, and per-target loss
reports. The current closure covers only OBJ plus resolved MTL. Do not use its
size ratio to claim a full-asset 10 GB to MB conversion.
