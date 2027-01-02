import os,subprocess,sys
import pytest
from forge.render_admission import render_slot,RenderBusy

def test_exclusive_and_release_after_exception(tmp_path):
    p=tmp_path/"slot.lock"
    with pytest.raises(RuntimeError):
        with render_slot("test",p):
            with pytest.raises(RenderBusy):
                with render_slot("other",p):pass
            raise RuntimeError("test release")
    with render_slot("after",p):pass

def test_other_process_fails_closed_and_crash_releases(tmp_path):
    p=tmp_path/"slot.lock"
    env=dict(os.environ,FORGE_RENDER_SLOT=str(p))
    code="from forge.render_admission import render_slot; import time; " \
         "s=render_slot('child'); s.__enter__(); print('ready',flush=True); time.sleep(30)"
    child=subprocess.Popen([sys.executable,"-c",code],stdout=subprocess.PIPE,text=True,env=env)
    try:
        assert child.stdout.readline().strip()=="ready"
        with pytest.raises(RenderBusy):
            with render_slot("parent",p):pass
    finally:
        child.kill();child.wait();child.stdout.close()
    with render_slot("recovered",p):pass

def test_capture_and_session_entrypoints_reject_busy_slot(tmp_path):
    p=tmp_path/"slot.lock"
    env=dict(os.environ,FORGE_RENDER_SLOT=str(p))
    with render_slot("owner",p):
        for script in ("tools/scan-walk-capture.py","tools/measure-human-session.py"):
            result=subprocess.run([sys.executable,script,"--help"],env=env,capture_output=True,text=True)
            assert result.returncode==75
            assert '"status": "BUSY"' in result.stderr
