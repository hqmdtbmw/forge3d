"""Energy-conserving metallic-roughness BRDF (the glTF 2.0 material model).

    f = m * f_metal(F0 = base)  +  (1 - m) * [ f_spec(F0 = 0.04) + f_diffuse ]

- Specular: GGX microfacets (alpha = roughness^2), height-correlated Smith
  masking, Schlick Fresnel, sampled from the distribution of visible normals
  (Heitz 2018).
- Single-scattering GGX loses energy at high roughness (light that bounces
  between microfacets more than once is dropped: up to ~40% for a rough white
  metal). A multiple-scattering lobe restores it (Kulla & Conty 2017), from
  albedo tables this module computes once.
- The diffuse layer only gets the light the dielectric specular didn't take,
  weighted so that the layer as a whole reflects exactly what came in.

Result: a white material (base 1) reflects all incoming light for every
metallic and roughness value, so a white sphere vanishes in a white furnace.
That is the gate (tests/test_pbr.py), and the reason a rough metal looks as
bright as it should instead of darkening.

Materials with no metallic/roughness set stay pure Lambertian, exactly as
before, so existing scenes and their references are unchanged.
"""

from __future__ import annotations

import numpy as np

N_MU, N_A = 64, 32
ALPHA_MIN = 2e-3
F0_DIELECTRIC = 0.04


def _onb(n):
    s = np.where(n[:, 2] >= 0, 1.0, -1.0)
    a = -1.0 / (s + n[:, 2])
    b = n[:, 0] * n[:, 1] * a
    t = np.stack([1 + s * n[:, 0] ** 2 * a, s * b, -s * n[:, 0]], axis=1)
    bt = np.stack([b, s + n[:, 1] ** 2 * a, -n[:, 1]], axis=1)
    return t, bt


def _lambda_g1(alpha, c):
    """Smith G1 for GGX, c = cos(theta) > 0."""
    a2 = alpha * alpha
    return 2 * c / (c + np.sqrt(a2 + (1 - a2) * c * c))


def _g2(alpha, no, ni):
    a2 = alpha * alpha
    return 2 * no * ni / (no * np.sqrt(a2 + (1 - a2) * ni * ni) + ni * np.sqrt(a2 + (1 - a2) * no * no))


def _d(alpha, nh):
    a2 = alpha * alpha
    k = nh * nh * (a2 - 1) + 1
    return a2 / (np.pi * k * k)


def _sample_vndf(wo, alpha, u1, u2):
    """Visible-normal sample in the local frame (z = normal). wo: (n, 3)."""
    vh = np.stack([alpha * wo[:, 0], alpha * wo[:, 1], wo[:, 2]], axis=1)
    vh /= np.linalg.norm(vh, axis=1, keepdims=True)
    lensq = vh[:, 0] ** 2 + vh[:, 1] ** 2
    inv = np.where(lensq > 0, 1 / np.sqrt(np.maximum(lensq, 1e-30)), 0.0)
    t1 = np.where((lensq > 0)[:, None], np.stack([-vh[:, 1] * inv, vh[:, 0] * inv, np.zeros_like(inv)], axis=1),
                  np.array([1.0, 0.0, 0.0]))
    t2 = np.cross(vh, t1)
    r, phi = np.sqrt(u1), 2 * np.pi * u2
    p1, p2 = r * np.cos(phi), r * np.sin(phi)
    s = 0.5 * (1 + vh[:, 2])
    p2 = (1 - s) * np.sqrt(np.maximum(0, 1 - p1 * p1)) + s * p2
    nh = p1[:, None] * t1 + p2[:, None] * t2 + np.sqrt(np.maximum(0, 1 - p1 * p1 - p2 * p2))[:, None] * vh
    h = np.stack([alpha * nh[:, 0], alpha * nh[:, 1], np.maximum(1e-9, nh[:, 2])], axis=1)
    return h / np.linalg.norm(h, axis=1, keepdims=True)


class _Tables:
    """Directional albedos of the single-scattering GGX lobe, on a (roughness, cos) grid:
    A + B*... split so that E(F0) = F0 * A + B for Schlick Fresnel, E1 = A + B at F0 = 1."""

    def __init__(self, samples: int = 4096, seed: int = 7):
        rng = np.random.default_rng(seed)
        self.mu = (np.arange(N_MU) + 0.5) / N_MU
        self.r = np.linspace(0, 1, N_A)
        k = int(np.sqrt(samples))
        g = (np.arange(k) + 0.5) / k
        u1, u2 = [x.ravel() for x in np.meshgrid(g, g)]
        A = np.zeros((N_A, N_MU))
        B = np.zeros((N_A, N_MU))
        Dn = np.zeros((N_A, N_MU))
        for ia, rough in enumerate(self.r):
            alpha = max(ALPHA_MIN, rough * rough)
            for im, mu in enumerate(self.mu):
                j1 = (u1 + rng.random() / k) % 1.0   # randomly shifted stratified points
                j2 = (u2 + rng.random() / k) % 1.0
                wo = np.tile([np.sqrt(1 - mu * mu), 0.0, mu], (len(j1), 1))
                h = _sample_vndf(wo, alpha, j1, j2)
                oh = np.sum(wo * h, axis=1)
                wi = 2 * oh[:, None] * h - wo
                ni = wi[:, 2]
                ok = ni > 0
                wgt = np.where(ok, _g2(alpha, mu, np.maximum(ni, 1e-9)) / _lambda_g1(alpha, mu), 0.0)
                w5 = (1 - np.clip(oh, 0, 1)) ** 5
                A[ia, im] = np.mean(wgt * (1 - w5))
                B[ia, im] = np.mean(wgt * w5)
                Dn[ia, im] = np.mean(~ok)
        self.A, self.B = A, B
        self.Down = Dn   # share of visible-normal reflections that point below the surface
        self.E1 = np.clip(A + B, 0, 1)
        self.E1avg = 2 * np.sum(self.E1 * self.mu, axis=1) / N_MU
        # full dielectric specular albedo (single + multiple scattering), and its average
        self.Es = self.spec_albedo(np.full(N_A, F0_DIELECTRIC)[:, None], self.E1, self.A, self.B, self.E1avg[:, None])
        self.Esavg = 2 * np.sum(self.Es * self.mu, axis=1) / N_MU

    @staticmethod
    def f_ms_scale(F0, E1avg):
        favg = F0 + (1 - F0) / 21.0
        return favg * favg * E1avg / (1 - favg * (1 - E1avg))

    def spec_albedo(self, F0, E1, A, B, E1avg):
        return F0 * A + B + (1 - E1) * self.f_ms_scale(F0, E1avg)

    def lookup(self, table, rough, mu):
        """Bilinear lookup; table is (N_A, N_MU) or (N_A,)."""
        x = np.clip(rough, 0, 1) * (N_A - 1)
        i0 = np.minimum(x.astype(int), N_A - 2)
        fx = x - i0
        if table.ndim == 1:
            return (1 - fx) * table[i0] + fx * table[i0 + 1]
        y = np.clip(mu * N_MU - 0.5, 0, N_MU - 1)
        j0 = np.minimum(y.astype(int), N_MU - 2)
        fy = y - j0
        return ((1 - fx) * ((1 - fy) * table[i0, j0] + fy * table[i0, j0 + 1]) +
                fx * ((1 - fy) * table[i0 + 1, j0] + fy * table[i0 + 1, j0 + 1]))


_T = None


def tables() -> _Tables:
    """The albedo tables, computed once (~2 s) and cached on disk, keyed by this
    file's contents so a change to the model can never reuse stale tables."""
    global _T
    if _T is not None:
        return _T
    import hashlib
    import os
    from pathlib import Path
    tag = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:16]
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    path = Path(base) / "forge" / "pbr" / f"tables_{tag}.npz"
    fields = ("A", "B", "Down", "E1", "E1avg", "Es", "Esavg", "mu", "r")
    try:
        data = np.load(path)
        T = _Tables.__new__(_Tables)
        for f in fields:
            setattr(T, f, data[f])
    except (OSError, KeyError, ValueError):
        T = _Tables()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(f".{os.getpid()}.npz")
            np.savez(tmp, **{f: getattr(T, f) for f in fields})
            os.replace(tmp, path)
        except OSError:
            pass   # read-only home: keep the tables in memory only
    _T = T
    return T


def _eval_local(wo, wi, base, metal, rough):
    """BRDF * cos(theta_i) in the local frame. All inputs per ray; base (n, 3)."""
    T = tables()
    alpha = np.maximum(ALPHA_MIN, rough * rough)
    no = np.clip(wo[:, 2], 1e-4, 1)
    ni = wi[:, 2]
    up = ni > 0
    ni = np.clip(ni, 1e-9, 1)
    h = wo + wi
    h /= np.maximum(np.linalg.norm(h, axis=1, keepdims=True), 1e-12)
    nh = np.clip(h[:, 2], 0, 1)
    oh = np.clip(np.sum(wo * h, axis=1), 0, 1)
    spec_core = _d(alpha, nh) * _g2(alpha, no, ni) / (4 * no)          # D G / (4 no ni) * ni
    w5 = ((1 - oh) ** 5)[:, None]
    E1o, E1i = T.lookup(T.E1, rough, no), T.lookup(T.E1, rough, ni)
    E1avg = T.lookup(T.E1avg, rough, no)
    ms_core = ((1 - E1o) * (1 - E1i) / (np.pi * np.maximum(1 - E1avg, 1e-6)) * ni)[:, None]

    def spec(F0):
        F = F0 + (1 - F0) * w5
        return F * spec_core[:, None] + _Tables.f_ms_scale(F0, E1avg[:, None]) * ms_core

    F0m = base
    f_metal = spec(F0m)
    f_diel_spec = spec(np.full_like(base, F0_DIELECTRIC))
    Eso, Esi = T.lookup(T.Es, rough, no), T.lookup(T.Es, rough, ni)
    Esavg = T.lookup(T.Esavg, rough, no)
    f_diff = base / np.pi * ((1 - Eso) * (1 - Esi) / np.maximum(1 - Esavg, 1e-6) * ni)[:, None]
    m = metal[:, None]
    f = m * f_metal + (1 - m) * (f_diel_spec + f_diff)
    return np.where(up[:, None], f, 0.0)


def _lobe_mass(T, table):
    """Per-roughness probability mass over cos-theta bins for a lobe shaped like
    (1 - albedo(mu)) * mu, with 10% of plain cosine mixed in so every direction
    above the surface can be drawn."""
    g = np.clip(1 - table, 0, None) * T.mu
    g = g / np.maximum(g.sum(axis=1, keepdims=True), 1e-12)
    edges = np.arange(N_MU + 1) / N_MU
    cos_mass = edges[1:] ** 2 - edges[:-1] ** 2
    return 0.9 * g + 0.1 * cos_mass


def _tab(T):
    if not hasattr(T, "mass_ms"):
        T.mass_ms, T.mass_diff = _lobe_mass(T, T.E1), _lobe_mass(T, T.Es)
        T.cdf_ms, T.cdf_diff = np.cumsum(T.mass_ms, 1), np.cumsum(T.mass_diff, 1)
    return T


def _row(rough):
    return np.clip(np.rint(rough * (N_A - 1)).astype(int), 0, N_A - 1)


def _tab_pdf(mass, rough, ni):
    """Solid-angle pdf of a tabulated lobe (piecewise constant in cos theta)."""
    j = np.clip((ni * N_MU).astype(int), 0, N_MU - 1)
    return np.where(ni > 0, mass[_row(rough), j] * N_MU / (2 * np.pi), 0.0)


def _tab_sample(cdf, rough, u1, u2, u3):
    c = cdf[_row(rough)]
    j = np.minimum((c < (u1 * c[:, -1])[:, None]).sum(axis=1), N_MU - 1)
    z = (j + u2) / N_MU
    s, phi = np.sqrt(np.maximum(0, 1 - z * z)), 2 * np.pi * u3
    return np.stack([s * np.cos(phi), s * np.sin(phi), z], axis=1)


def _down(T, rough, mu):
    """Share of visible-normal reflections below the surface, interpolated on the
    grid. It enters the pdf of the redrawn samples; the rest of the pdf is exact."""
    return np.clip(T.lookup(T.Down, rough, mu), 0, 1)


def lobe_probabilities(wo_cos, base, metal, rough):
    """Chance of drawing each lobe: single-scattering specular (visible normals),
    multiple scattering and diffuse (tabulated), each in proportion to the energy
    it reflects toward this view. With the right shares and shapes every sample
    carries about the same weight, so noise stays low for mirrors and rough
    surfaces alike."""
    T = tables()
    mu = np.clip(wo_cos, 1e-4, 1)
    A, B, E1 = T.lookup(T.A, rough, mu), T.lookup(T.B, rough, mu), T.lookup(T.E1, rough, mu)
    E1avg = T.lookup(T.E1avg, rough, mu)
    lum = np.clip(base.mean(axis=1), 1e-3, 1)
    ss_m, ms_m = lum * A + B, (1 - E1) * _Tables.f_ms_scale(lum, E1avg)
    ss_d, ms_d = F0_DIELECTRIC * A + B, (1 - E1) * _Tables.f_ms_scale(F0_DIELECTRIC, E1avg)
    diff = lum * (1 - T.lookup(T.Es, rough, mu))
    # lobe 0: specular, drawn from visible normals; a reflection that would point below
    # the surface is redrawn from the multiple-scattering shape instead (that is where
    # the light it stands for ends up). lobe 1: diffuse, tabulated.
    p = np.stack([metal * (ss_m + ms_m) + (1 - metal) * (ss_d + ms_d), (1 - metal) * diff], 1)
    p = np.maximum(p / np.maximum(p.sum(1, keepdims=True), 1e-9), 0.02)
    return p / p.sum(1, keepdims=True)


def _pdf_local(wo, wi, rough, p):
    T = _tab(tables())
    alpha = np.maximum(ALPHA_MIN, rough * rough)
    no = np.clip(wo[:, 2], 1e-4, 1)
    ni = wi[:, 2]
    h = wo + wi
    h /= np.maximum(np.linalg.norm(h, axis=1, keepdims=True), 1e-12)
    nh = np.clip(h[:, 2], 0, 1)
    pdf_spec = _lambda_g1(alpha, no) * _d(alpha, nh) / (4 * no) + _down(T, rough, no) * _tab_pdf(T.mass_ms, rough, ni)
    mix = p[:, 0] * pdf_spec + p[:, 1] * _tab_pdf(T.mass_diff, rough, ni)
    return np.where(ni > 0, mix, 0.0)


def sample(n, wo_world, base, metal, rough, rng):
    """Sample an outgoing direction. Returns (wi_world, weight) with
    weight = f * cos / pdf, where pdf is the one-sample mixture of all three
    lobes' pdfs, so the estimate is unbiased for the whole BRDF. Directions
    below the surface get weight 0."""
    T = _tab(tables())
    t, b = _onb(n)
    wo = np.stack([np.sum(wo_world * t, 1), np.sum(wo_world * b, 1), np.sum(wo_world * n, 1)], axis=1)
    wo[:, 2] = np.clip(wo[:, 2], 1e-4, 1)
    wo /= np.linalg.norm(wo, axis=1, keepdims=True)
    p = lobe_probabilities(wo[:, 2], base, metal, rough)
    k = len(n)
    u0, u1, u2, u3 = rng.random(k), rng.random(k), rng.random(k), rng.random(k)
    alpha = np.maximum(ALPHA_MIN, rough * rough)
    h = _sample_vndf(wo, alpha, u1, u2)
    wi_s = 2 * np.sum(wo * h, 1)[:, None] * h - wo
    below = wi_s[:, 2] <= 0
    if below.any():
        v1, v2, v3 = rng.random(k), rng.random(k), rng.random(k)
        wi_s[below] = _tab_sample(T.cdf_ms, rough[below], v1[below], v2[below], v3[below])
    wi_d = _tab_sample(T.cdf_diff, rough, u1, u2, u3)
    wi = np.where((u0 < p[:, 0])[:, None], wi_s, wi_d)
    pdf = _pdf_local(wo, wi, rough, p)
    f = _eval_local(wo, wi, base, metal, rough)
    weight = np.where((pdf > 0)[:, None], f / np.maximum(pdf, 1e-30)[:, None], 0.0)
    wi_world = wi[:, :1] * t + wi[:, 1:2] * b + wi[:, 2:] * n
    return wi_world, weight


def eval_world(n, wo_world, wi_world, base, metal, rough):
    """BRDF * cos for world-space directions (used by tests and light baking)."""
    t, b = _onb(n)
    loc = lambda v: np.stack([np.sum(v * t, 1), np.sum(v * b, 1), np.sum(v * n, 1)], axis=1)
    return _eval_local(loc(wo_world), loc(wi_world), base, metal, rough)
