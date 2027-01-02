"""Static contract checks; real Blender execution remains a CI requirement."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_blender_workflows_use_bounded_ubuntu_installer():
    names=("blender-bridge","blender-pbr","camera-plan-checkpoint","camera-projection-checkpoint",
      "camera-scene-renderer","canonical-camera","character-pbr","character-render",
      "cycles-persistent-data","fast-camera","multiview-reference","pbr-glb",
      "persistent-pbr","proof-display","rgbd-fusion","studio-tools","video-chunks","video-timeline")
    for n in names:
        s=(ROOT/".github/workflows"/(n+".yml")).read_text()
        assert "uses: ./.github/actions/ubuntu-blender" in s
        assert "sudo apt-get update" not in s
        assert s.index("actions/checkout@")<s.index("uses: ./.github/actions/ubuntu-blender")
    for n in ("video-chunks","video-timeline"):
        assert 'ffmpeg: "true"' in (ROOT/".github/workflows"/(n+".yml")).read_text()

def test_installer_keeps_signed_sources_timeouts_and_real_binary_check():
    s=(ROOT/".github/actions/ubuntu-blender/install.sh").read_text()
    assert "noble-updates" in s and "noble-security" in s
    assert "sourceparts=-" in s and "timeout --signal=TERM" in s
    assert "AllowUnauthenticated" not in s and "trusted=yes" not in s
    assert "blender --version" in s
