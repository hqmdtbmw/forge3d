"""Synthetic verifier-unit fixtures only. These are never physical proof."""
import hashlib
import json
from pathlib import Path
import pytest
from forge.kernel_proof import check_kernel, verify_signed, COHORTS
from forge.kernel_transactions import commit, camera_cut
from forge.scenegraph import compile_graph

Image=pytest.importorskip("PIL.Image")


def fixture(root):
    files={}
    def put(name,data):
        p=root/name;p.parent.mkdir(parents=True,exist_ok=True)
        if isinstance(data,(dict,list)):data=json.dumps(data,sort_keys=True).encode()
        p.write_bytes(data)
        files[name]={"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data)}
        return files[name]["sha256"]
    def png(im):
        import io
        out=io.BytesIO();im.save(out,format="PNG");return out.getvalue()
    src=(Path(__file__).resolve().parents[1]/"examples/canonical-world.json").read_bytes()
    input_sha=put("source.json",src)
    g=compile_graph(src.decode())
    patches=[{"op":"set","node":"coat.material","path":["params","albedo"],"value":[.2,.6,.3]}]
    edited=commit(g,patches,expected_source_hash=g.source_hash).graph
    camera=g.scene_settings()["camera"];camera["position"]=[4,3,6]
    cut=camera_cut(g,camera).graph
    size=[32,24]; bundle={"input_sha256":input_sha,"profile_sha256":"a"*64,
        "resolution":size,"files":files,"cohorts":{},"kernel_capture":"kernel.json"}
    manifest={"protocol":"forge.kernel-visible/1","source_file":"source.json",
        "source_hash":g.source_hash,"edited_part":"coat","edit_patches":patches,
        "camera":camera,"camera_cohorts":{},"observations":{}}
    for j,cohort in enumerate(COHORTS):
        rows=[]
        revision=edited.source_hash if cohort.endswith("edit") else cut.source_hash if cohort.endswith("camera") else g.source_hash
        for i in range(20):
            n=j*20+i+1;ident=f"run-{n}";prefix=f"runs/{ident}"
            output=f"{prefix}/out.png";first=f"{prefix}/first.png";settled=f"{prefix}/settled.png"
            log=f"{prefix}/log.json";raw=f"{prefix}/optical.bin";trace=f"{prefix}/trace.json"
            ref=Image.new("RGB",tuple(size),(42,80,100))
            outsha=put(output,png(ref))
            def frame(mark):
                im=Image.new("RGB",(64,40),(0,0,0));im.paste(ref,(1,1))
                im.putpixel((60,1),(n,mark,5));return png(im)
            firstsha=put(first,frame(1));settledsha=put(settled,frame(2))
            rawsha=put(raw,f"synthetic-unit-trace-{n}".encode())
            t0=n*10_000_000_000;t1=t0+100_000_000;t2=t0+200_000_000
            row={"run_id":ident,"input_sha256":input_sha,"profile_sha256":"a"*64,
                "output":output,"capture":first,"log":log,
                "trigger_ns":t0,"first_ns":t1,"settled_ns":t2}
            logsha=put(log,{"run_id":ident,"input_sha256":input_sha,"source_hash":revision,
                "output_sha256":outsha,"cache_mode":cohort.split("_")[0],
                "start_utc":"2027-01-01T00:00:00Z","end_utc":"2027-01-01T00:00:01Z",
                "command":["synthetic-unit-test"],"gates":{"unit":True},"trigger_ns":t0,"first_ns":t1,"settled_ns":t2})
            put(trace,{"protocol":"forge.optical-timing/1","method":"optical-display/1",
                "clock_id":"synthetic-test-clock","uncertainty_ns":0,"run_id":ident,"source_hash":revision,
                "profile_sha256":"a"*64,"output_sha256":outsha,
                "first_capture_sha256":firstsha,"settled_capture_sha256":settledsha,
                "raw_capture_sha256":rawsha,"log_sha256":logsha,
                "trigger_ns":t0,"first_ns":t1,"settled_ns":t2,"scene_rect":[1,1,*size],
                "independent_review":{"reviewer":"synthetic-unit-test-only","physical_display":True,
                  "clock_visible":True,"log_visible":True,"full_scene_visible":True,"no_replay":True}})
            manifest["observations"][ident]={"source_hash":revision,"settled_capture":settled,
                                             "trace":trace,"raw_capture":raw}
            rows.append(row)
        (manifest["camera_cohorts"] if cohort.endswith("camera") else bundle["cohorts"])[cohort]=rows
    put("kernel.json",manifest)
    return bundle,manifest,put


def test_structural_gate_uses_all_six_cohorts(tmp_path):
    bundle,m,_=fixture(tmp_path)
    result=check_kernel(bundle,tmp_path)
    assert set(result)==set(COHORTS)
    assert result["warm_camera"]["settled"]["p99_ms"]==200


def test_reused_or_missing_evidence_fails(tmp_path):
    bundle,m,put=fixture(tmp_path)
    m["observations"]["run-2"]["raw_capture"]=m["observations"]["run-1"]["raw_capture"]
    put("kernel.json",m)
    with pytest.raises(ValueError,match="reused"):check_kernel(bundle,tmp_path)


def test_timing_outlier_and_tampered_file_fail(tmp_path):
    bundle,m,put=fixture(tmp_path)
    r=bundle["cohorts"]["cold_build"][0];r["settled_ns"]=r["trigger_ns"]+1_000_000_001
    log=json.loads((tmp_path/r["log"]).read_text());log["settled_ns"]=r["settled_ns"]
    logsha=put(r["log"],log)
    trace_name=m["observations"][r["run_id"]]["trace"]
    trace=json.loads((tmp_path/trace_name).read_text())
    trace.update(settled_ns=r["settled_ns"],log_sha256=logsha);put(trace_name,trace)
    with pytest.raises(ValueError,match="timed-instant"):check_kernel(bundle,tmp_path)
    (tmp_path/"source.json").write_bytes(b"tampered")
    with pytest.raises(ValueError,match="hash mismatch"):check_kernel(bundle,tmp_path)


def test_unsigned_release_cannot_pass(tmp_path):
    # #26 and #21 must exist and verify a real independently signed envelope.
    with pytest.raises((ValueError,OSError,ImportError)):
        verify_signed(*(str(tmp_path/"missing") for _ in range(9)))


def test_uncertainty_cannot_turn_an_over_budget_run_into_a_pass(tmp_path):
    bundle,m,put=fixture(tmp_path)
    trace_name=m["observations"]["run-1"]["trace"]
    trace=json.loads((tmp_path/trace_name).read_text())
    trace["uncertainty_ns"]=900_000_001
    put(trace_name,trace)
    with pytest.raises(ValueError,match="timed-instant"):check_kernel(bundle,tmp_path)


def test_camera_and_part_must_actually_change(tmp_path):
    bundle,m,put=fixture(tmp_path)
    m["edit_patches"]=[];put("kernel.json",m)
    with pytest.raises(ValueError,match="no effect"):check_kernel(bundle,tmp_path)


def test_camera_cannot_be_a_zoom_only(tmp_path):
    bundle,m,put=fixture(tmp_path)
    g=compile_graph((tmp_path/"source.json").read_text())
    m["camera"]=g.scene_settings()["camera"];m["camera"]["fov_deg"]=25
    put("kernel.json",m)
    with pytest.raises(ValueError,match="viewpoint"):check_kernel(bundle,tmp_path)


def test_full_scene_tile_mismatch_rejected(tmp_path):
    bundle,m,put=fixture(tmp_path)
    r=bundle["cohorts"]["cold_build"][0]
    im=Image.new("RGB",(64,40),(0,0,0))
    import io
    data=io.BytesIO();im.save(data,format="PNG");put(r["capture"],data.getvalue())
    from forge.kernel_proof import _image_check
    with pytest.raises(ValueError,match="tile"):
        _image_check(tmp_path/r["output"],tmp_path/r["capture"],[1,1,32,24],[32,24])


def test_real_collector_rejects_forged_signature_when_integrated(tmp_path):
    pytest.importorskip("forge.release_gate")
    pytest.importorskip("forge.world_proof")
    pytest.importorskip("cryptography")
    import base64
    from datetime import datetime,timezone
    from cryptography.hazmat.primitives import serialization as ser
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from forge.release_gate import sha,public_fingerprint
    key=Ed25519PrivateKey.generate()
    (tmp_path/"key").write_bytes(key.public_key().public_bytes(
        ser.Encoding.PEM,ser.PublicFormat.SubjectPublicKeyInfo))
    for name in ("bundle","policy","record"):(tmp_path/name).write_bytes(b"{}")
    challenge="fresh-unit-test-challenge"
    payload={"protocol":"forge.benchmark-attestation/1","key_id":public_fingerprint(key.public_key()),
             "policy_sha256":sha(b"{}"),"record_sha256":sha(b"{}"),"profile_sha256":"a"*64,
             "collector_revision":"test","challenge":challenge,
             "issued_at":datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),"captures":{}}
    (tmp_path/"attestation").write_text(json.dumps({"payload":payload,
        "signature":base64.b64encode(bytes(64)).decode()}))
    with pytest.raises(ValueError,match="signature"):
        verify_signed(tmp_path/"bundle",tmp_path/"policy",tmp_path/"record",tmp_path/"attestation",
                      tmp_path/"key",tmp_path,sha(b"{}"),public_fingerprint(key.public_key()),challenge)
