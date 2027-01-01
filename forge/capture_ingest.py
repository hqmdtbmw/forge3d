"""Package an original V4L2 capture without promoting driver time to optical time."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

FIELDS = ["frame_index", "sequence", "driver_timestamp_ns", "flags", "byte_offset", "byte_length"]
TIMESTAMP_MASK, MONOTONIC = 0xe000, 0x2000
SOURCE_MASK, EOF_SOURCE, SOE_SOURCE = 0x70000, 0, 0x10000
ERROR_FLAG = 0x40


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def validate_capture(directory):
    """Verify framing, order and raw JPEG boundaries; never certify exposure times."""
    directory = Path(directory).resolve(strict=True)
    paths = [directory / name for name in ("camera.mjpg", "driver.csv", "capture.json")]
    if any(not p.is_file() or p.is_symlink() for p in paths):
        raise ValueError("complete regular capture files required")
    raw, table, meta_path = paths
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if (meta.get("protocol") != "forge.v4l2-acquisition/1"
        or meta.get("format") != "MJPEG"
        or meta.get("timestamp_clock") != "v4l2-driver-monotonic"
        or meta.get("physical_verified") is not False
        or meta.get("exposure_end_verified") is not False):
        raise ValueError("unexpected acquisition metadata")
    for key, limit in (("width", 16384), ("height", 16384), ("fps", 1000), ("frames", 1000000)):
        if type(meta.get(key)) is not int or not 1 <= meta[key] <= limit:
            raise ValueError("invalid " + key)
    count = 0
    offset = 0
    last_seq = last_ts = None
    sources = set()
    with table.open(newline="", encoding="utf-8") as f, raw.open("rb") as data:
        rows = csv.DictReader(f)
        if rows.fieldnames != FIELDS:
            raise ValueError("invalid driver CSV columns")
        for row in rows:
            try:
                if None in row or any(not isinstance(row[k], str) or not row[k].isdecimal() for k in FIELDS):
                    raise ValueError("invalid driver row")
                idx, seq, ts, flags, start, length = (int(row[k]) for k in FIELDS)
            except (KeyError, TypeError) as exc:
                raise ValueError("invalid driver row") from exc
            if (idx != count or not 0 <= seq < (1 << 32) or not 0 < flags < (1 << 32)
                or flags & ERROR_FLAG or flags & TIMESTAMP_MASK != MONOTONIC
                or flags & SOURCE_MASK not in (EOF_SOURCE, SOE_SOURCE)
                or ts <= 0 or (last_ts is not None and ts <= last_ts)
                or (last_seq is not None and (seq - last_seq) % (1 << 32) != 1)
                or start != offset or length < 4):
                raise ValueError("discontinuous or invalid driver evidence")
            sources.add(flags & SOURCE_MASK)
            # Inspect boundaries without allocating an untrusted frame length.
            if length > raw.stat().st_size - offset:
                raise ValueError("truncated raw frame")
            if data.read(2) != b"\xff\xd8":
                raise ValueError("missing JPEG start")
            data.seek(length - 4, 1)
            if data.read(2) != b"\xff\xd9":
                raise ValueError("missing JPEG end")
            offset += length
            count += 1
            if count > meta["frames"]:
                raise ValueError("extra frames")
            last_seq, last_ts = seq, ts
        if data.read(1) or count != meta["frames"]:
            raise ValueError("frame count or trailing bytes mismatch")
    return meta, paths, sorted(sources)


def package_capture(directory, output, *, ffmpeg="ffmpeg", ffprobe="ffprobe"):
    meta, inputs, sources = validate_capture(directory)
    before = {p.name: sha256(p) for p in inputs}
    output = Path(output).absolute()
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".forge-capture-", dir=output.parent))
    try:
        video = stage / "camera.mkv"
        # Stream-copy JPEGs. Container PTS are for playback only, not timing evidence.
        subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-protocol_whitelist", "file,pipe",
            "-f", "mjpeg", "-framerate", str(meta["fps"]), "-i", str(inputs[0]),
            "-map", "0:v:0", "-c:v", "copy", "-f", "matroska", str(video)],
            check=True, capture_output=True)
        probe = subprocess.run([ffprobe, "-v", "error", "-protocol_whitelist", "file,pipe",
            "-select_streams", "v:0", "-count_frames", "-show_entries",
            "stream=codec_name,width,height,nb_read_frames", "-of", "json", str(video)],
            check=True, capture_output=True, text=True)
        streams = json.loads(probe.stdout).get("streams", [])
        if (len(streams) != 1 or streams[0].get("codec_name") != "mjpeg"
            or streams[0].get("width") != meta["width"] or streams[0].get("height") != meta["height"]
            or str(streams[0].get("nb_read_frames")) != str(meta["frames"])):
            raise ValueError("remuxed stream does not match acquisition")
        if before != {p.name: sha256(p) for p in inputs}:
            raise ValueError("capture inputs changed during packaging")
        # Preserve the raw driver evidence alongside the remux; no overwrite.
        for p in inputs:
            shutil.copyfile(p, stage / p.name)
            if sha256(stage / p.name) != before[p.name]:
                raise ValueError("capture changed during copy")
        manifest = {"protocol": "forge.capture-package-unattested/1",
            "physical_verified": False, "exposure_end_verified": False,
            "input_sha256": before, "video_sha256": sha256(video),
            "driver_timestamp_source_flags": sources,
            "note": "Container timestamps are playback-only. Independently calibrate driver times "
                    "to exposure end and the external trigger clock before optical analysis."}
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        if output.exists():
            raise FileExistsError(output)
        stage.rename(output)
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        print(package_capture(args.capture, args.out))
        return 0
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as exc:
        print(json.dumps({"physical_verified": False, "error": str(exc)}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
