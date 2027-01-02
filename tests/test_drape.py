"""Garment drape on the animated mannequin: the rigid garment fails the gate,
the simulated one passes it, and the gate itself can't be fooled by a limb
poking through between cloth vertices or by degenerate mesh faces."""

import numpy as np
import pytest

from forge.animate.drape import BodyMesh, Drape, rigid_baseline, simulate, surface_samples
from forge.animate.motion import jump, walk
from forge.animate.skin import _capsule, _nearest_face, bone_transforms, rest_joints
from forge.runtime_native import load

native = pytest.mark.skipif(load() is None, reason="no C compiler for the cloth kernel")


def test_a_rigid_skirt_is_cut_by_the_legs():
    r = rigid_baseline(walk(seconds=0.5), every=10)
    assert r["cloth_through_body_frames"] >= 4 and r["worst_depth_m"] > 0.02


@native
@pytest.mark.parametrize("motion", [lambda: walk(seconds=1.0), lambda: jump(seconds=2.5)], ids=["walk", "jump"])
def test_the_simulated_skirt_never_enters_the_body(motion):
    m = motion()
    r = simulate(m, every=2)
    assert r["solver"] == "native"
    assert r["defect_frames"] == {"cloth_through_body": 0, "overstretch": 0}, r
    assert r["worst"]["stretch"] <= 0.10
    assert r["min_clearance_to_skin_m"] > 0
    assert r["fit_clearance_at_start_m"]["min"] > 0


def test_surface_samples_catch_a_limb_between_vertices():
    b_ = BodyMesh.__new__(BodyMesh)
    V, F = _capsule(np.array([0.0, -0.5, 0.0]), np.array([0.0, 0.5, 0.0]), 0.05, 0.05)
    b_.parts = [("body_test", V, F, ("pelvis", "chest"), (np.array([0.0, -0.5, 0.0]), np.array([0.0, 0.5, 0.0]), 0.05, 0.05))]
    tr = {("pelvis", "chest"): (np.eye(3), np.zeros(3), np.zeros(3))}
    # one cloth quad, 0.3 m across, with the limb straight through its middle
    X = np.array([[-0.15, 0.0, -0.15], [0.15, 0.0, -0.15], [0.15, 0.0, 0.15], [-0.15, 0.0, 0.15]])
    Fq = np.array([[0, 1, 2], [0, 2, 3]])
    assert np.all(b_.clearance(X, tr) > 0)                    # every vertex is outside...
    assert b_.clearance(surface_samples(X, Fq), tr).min() < 0   # ...but the cloth is pierced


def test_capsule_meshes_have_no_degenerate_faces_and_nan_never_wins():
    V, F = _capsule(np.zeros(3), np.array([0.0, 1.0, 0.0]), 0.2, 0.2)
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    assert (np.linalg.norm(np.cross(B - A, C - A), axis=1) > 1e-14).all()
    Fd = np.vstack([F, [[0, 0, 0]]])                         # add a zero-area face back in
    k = _nearest_face(np.array([[0.0, -0.3, 0.0]]), V, Fd)
    assert k[0] != len(Fd) - 1


@native
def test_native_and_python_solvers_settle_the_same_drape():
    from forge.animate.skeleton import Biped
    b = Biped()
    rest = rest_joints(b)
    tr = bone_transforms(rest, rest, b)
    a, p = Drape(b), Drape(b, native=False, substeps=16, iters=10)
    for _ in range(60):
        a.step(tr, tr, 1 / 120)
        p.step(tr, tr, 1 / 120)
    assert np.abs(a.X - p.X).max() < 0.02                   # Gauss-Seidel vs Jacobi: same shape within 2 cm
