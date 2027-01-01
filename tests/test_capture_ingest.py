"""Parser/command tests only. Byte sentinels are not footage or proof."""
import csv
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from forge.capture_ingest import FIELDS, validate_capture

ROOT = Path(__file__).resolve().parents[1]


def fixture(directory, *, sequences=(0, 1), flags=0x2000):
    directory.mkdir()
    # Deliberately not a decodable image. Exercise byte framing only.
    frames = [b"\xff\xd8abc\xff\xd9" for _ in sequences]
    (directory / "camera.mjpg").write_bytes(b"".join(frames))
    (directory / "capture.json").write_text(json.dumps({
        "protocol": "forge.v4l2-acquisition/1", "width": 100, "height": 80,
        "fps": 120, "frames": len(frames), "format": "MJPEG",
        "timestamp_clock": "v4l2-driver-monotonic",
        "physical_verified": False, "exposure_end_verified": False,
    }))
    with (directory / "driver.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(FIELDS)
        offset = 0
        for i, (seq, frame) in enumerate(zip(sequences, frames)):
            writer.writerow([i, seq, 1000 + i * 100, flags, offset, len(frame)])
            offset += len(frame)
    return directory


def test_byte_framing_and_sequence_wrap(tmp_path):
    d = fixture(tmp_path / "capture", sequences=(2**32 - 1, 0))
    meta, paths, sources = validate_capture(d)
    assert meta["frames"] == 2 and len(paths) == 3 and sources == [0]


@pytest.mark.parametrize("sequences,flags", [((0, 2), 0x2000), ((0, 1), 0x4000),
                                            ((0, 1), 0x2040), ((0, 1), 0x22000)])
def test_reject_discontinuous_or_unsupported(tmp_path, sequences, flags):
    d = fixture(tmp_path / "capture", sequences=sequences, flags=flags)
    with pytest.raises(ValueError, match="invalid driver"):
        validate_capture(d)


def test_reject_truncation_and_claimed_certification(tmp_path):
    d = fixture(tmp_path / "capture")
    raw = d / "camera.mjpg"
    raw.write_bytes(raw.read_bytes()[:-1])
    with pytest.raises(ValueError, match="truncated"):
        validate_capture(d)
    meta = d / "capture.json"
    data = json.loads(meta.read_text())
    data["physical_verified"] = True
    meta.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="metadata"):
        validate_capture(d)


@pytest.mark.skipif(sys.platform != "linux" or not shutil.which("cc")
                    or not Path("/usr/include/linux/videodev2.h").exists(),
                    reason="Linux V4L2 headers and C compiler required")
def test_native_recorder_compiles_and_fails_closed_without_device(tmp_path):
    exe = tmp_path / "record"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                    str(ROOT / "tools/capture/v4l2_record.c"), "-o", str(exe)], check=True)
    usage = subprocess.run([str(exe)], capture_output=True)
    assert usage.returncode == 2
    target = tmp_path / "not-created"
    missing = subprocess.run([str(exe), str(tmp_path / "missing-device"), str(target),
                              "1920", "1080", "120", "20"], capture_output=True)
    assert missing.returncode != 0 and not target.exists()
