/* FORGE native runtime: one ray per pixel + baked-light lookup, sRGB 8-bit out.
 * Same maths as forge.runtime.FastRuntime (the Python path stays the reference
 * and the fallback); tests compare the two frame by frame. */
#include <math.h>
#include <stdint.h>

static inline float clampf(float x, float lo, float hi) { return x < lo ? lo : (x > hi ? hi : x); }

static inline void bilinear(const float *g, int na, int nb, float a, float b, int wrap, float out[3]) {
    a = clampf(a - 0.5f, 0.0f, (float)(na - 1));
    b = b - 0.5f;
    if (wrap) { b = fmodf(b, (float)nb); if (b < 0) b += nb; }
    else b = clampf(b, 0.0f, (float)(nb - 1));
    int a0 = (int)a, b0 = (int)floorf(b);
    int a1 = a0 + 1 < na ? a0 + 1 : na - 1;
    int b1 = wrap ? (b0 + 1) % nb : (b0 + 1 < nb ? b0 + 1 : nb - 1);
    if (wrap) b0 = b0 % nb;
    float fa = a - a0, fb = b - b0;
    for (int c = 0; c < 3; c++) {
        float v00 = g[(a0 * nb + b0) * 3 + c], v01 = g[(a0 * nb + b1) * 3 + c];
        float v10 = g[(a1 * nb + b0) * 3 + c], v11 = g[(a1 * nb + b1) * 3 + c];
        out[c] = (1 - fa) * ((1 - fb) * v00 + fb * v01) + fa * ((1 - fb) * v10 + fb * v11);
    }
}

void forge_render(int w, int h, const float *eye, const float *fwd, const float *right, const float *up,
                  float half, float aspect,
                  int ns, const float *centers, const float *radii, const float *salb,
                  const float *grids, const int *nt, const int *nphi, const long *goff,
                  int has_ground, float gy, float gcx, float gcz, float ghalf, int gn,
                  const float *ggrid, const float *galb, const float *sky,
                  const uint8_t *lut, uint8_t *out, int threads) {
    if (threads < 1) threads = 1;
    #pragma omp parallel for schedule(dynamic, 4) num_threads(threads)
    for (int i = 0; i < h; i++) {
        float v = (1.0f - (i + 0.5f) / h * 2.0f) * half;
        for (int j = 0; j < w; j++) {
            float u = ((j + 0.5f) / w * 2.0f - 1.0f) * half * aspect;
            float d[3];
            for (int c = 0; c < 3; c++) d[c] = fwd[c] + u * right[c] + v * up[c];
            float inv = 1.0f / sqrtf(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
            d[0] *= inv; d[1] *= inv; d[2] *= inv;
            float tbest = INFINITY; int hit = -1;
            for (int k = 0; k < ns; k++) {
                float oc[3] = {eye[0] - centers[3 * k], eye[1] - centers[3 * k + 1], eye[2] - centers[3 * k + 2]};
                float b = oc[0] * d[0] + oc[1] * d[1] + oc[2] * d[2];
                float cq = oc[0] * oc[0] + oc[1] * oc[1] + oc[2] * oc[2] - radii[k] * radii[k];
                float disc = b * b - cq;
                if (disc < 0) continue;
                float sq = sqrtf(disc);
                float t = -b - sq;
                if (t <= 1e-6f) t = -b + sq;   /* camera inside the sphere: the exit hit */
                if (t > 1e-6f && t < tbest) { tbest = t; hit = k; }
            }
            if (has_ground && d[1] < 0) {
                float t = (gy - eye[1]) / d[1];
                if (t > 1e-6f && t < tbest) { tbest = t; hit = ns; }
            }
            float L[3] = {sky[0], sky[1], sky[2]};
            if (hit >= 0 && hit < ns) {
                float n[3];
                for (int c = 0; c < 3; c++) n[c] = (eye[c] + tbest * d[c] - centers[3 * hit + c]) / radii[hit];
                float theta = acosf(clampf(n[1], -1.0f, 1.0f));
                float phi = atan2f(n[2], n[0]); if (phi < 0) phi += 6.28318530718f;
                float g[3];
                bilinear(grids + goff[hit], nt[hit], nphi[hit], theta / 3.14159265359f * nt[hit],
                         phi / 6.28318530718f * nphi[hit], 1, g);
                for (int c = 0; c < 3; c++) L[c] = salb[3 * hit + c] * g[c];
            } else if (hit == ns) {
                float x = eye[0] + tbest * d[0], z = eye[2] + tbest * d[2];
                float a = (x - gcx) / ghalf, cc = (z - gcz) / ghalf;
                float g[3] = {sky[0], sky[1], sky[2]};
                if (fabsf(a) <= 1 && fabsf(cc) <= 1) bilinear(ggrid, gn, gn, (a + 1) / 2 * gn, (cc + 1) / 2 * gn, 0, g);
                for (int c = 0; c < 3; c++) L[c] = galb[c] * g[c];
            }
            uint8_t *o = out + (i * w + j) * 3;
            for (int c = 0; c < 3; c++) {
                int q = (int)(clampf(L[c], 0.0f, 1.0f) * 4095.0f);
                o[c] = lut[q];
            }
        }
    }
}


/* Live shading: the same analytic sky-occlusion light as forge.live.irradiance,
 * computed per pixel from the current state (no bake). */
static inline float cap_share(float h, float sa) {
    if (h >= sa) return h * sa * sa;
    if (h > -sa) return (h + sa) * (h + sa) * sa * 0.25f;
    return 0.0f;
}

void forge_render_live(int w, int h, const float *eye, const float *fwd, const float *right, const float *up,
                       float half, float aspect,
                       int ns, const float *centers, const float *radii, const float *salb,
                       int has_ground, float gy, const float *galb, const float *sky,
                       float occ_light, float ground_light,
                       const uint8_t *lut, uint8_t *out, int threads) {
    if (threads < 1) threads = 1;
    /* per-sphere terms that depend only on the eye, computed once per frame */
    float ocs[3 * 64], cqs[64];
    int nsl = ns < 64 ? ns : 64;
    for (int k = 0; k < nsl; k++) {
        for (int c = 0; c < 3; c++) ocs[3 * k + c] = eye[c] - centers[3 * k + c];
        cqs[k] = ocs[3 * k] * ocs[3 * k] + ocs[3 * k + 1] * ocs[3 * k + 1] + ocs[3 * k + 2] * ocs[3 * k + 2]
                 - radii[k] * radii[k];
    }
    #pragma omp parallel for schedule(dynamic, 4) num_threads(threads)
    for (int i = 0; i < h; i++) {
        float v = (1.0f - (i + 0.5f) / h * 2.0f) * half;
        for (int j = 0; j < w; j++) {
            float u = ((j + 0.5f) / w * 2.0f - 1.0f) * half * aspect;
            float d[3];
            for (int c = 0; c < 3; c++) d[c] = fwd[c] + u * right[c] + v * up[c];
            float inv = 1.0f / sqrtf(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
            d[0] *= inv; d[1] *= inv; d[2] *= inv;
            float tbest = INFINITY; int hit = -1;
            for (int k = 0; k < ns; k++) {
                float oc0, oc1, oc2, cq;
                if (k < 64) { oc0 = ocs[3 * k]; oc1 = ocs[3 * k + 1]; oc2 = ocs[3 * k + 2]; cq = cqs[k]; }
                else {
                    oc0 = eye[0] - centers[3 * k]; oc1 = eye[1] - centers[3 * k + 1]; oc2 = eye[2] - centers[3 * k + 2];
                    cq = oc0 * oc0 + oc1 * oc1 + oc2 * oc2 - radii[k] * radii[k];
                }
                float b = oc0 * d[0] + oc1 * d[1] + oc2 * d[2];
                float disc = b * b - cq;
                if (disc < 0) continue;
                float sq = sqrtf(disc);
                float t = -b - sq;
                if (t <= 1e-6f) t = -b + sq;
                if (t > 1e-6f && t < tbest) { tbest = t; hit = k; }
            }
            if (has_ground && d[1] < 0) {
                float t = (gy - eye[1]) / d[1];
                if (t > 1e-6f && t < tbest) { tbest = t; hit = ns; }
            }
            float L[3] = {sky[0], sky[1], sky[2]};
            if (hit >= 0) {
                float x[3], n[3], alb[3];
                for (int c = 0; c < 3; c++) x[c] = eye[c] + tbest * d[c];
                if (hit < ns) {
                    for (int c = 0; c < 3; c++) { n[c] = (x[c] - centers[3 * hit + c]) / radii[hit]; alb[c] = salb[3 * hit + c]; }
                    float dn = n[0] * d[0] + n[1] * d[1] + n[2] * d[2];
                    if (dn > 0) { n[0] = -n[0]; n[1] = -n[1]; n[2] = -n[2]; }
                } else {
                    n[0] = 0; n[1] = 1; n[2] = 0;
                    for (int c = 0; c < 3; c++) alb[c] = galb[c];
                }
                float E[3] = {sky[0], sky[1], sky[2]};
                if (has_ground && x[1] > gy + 1e-9f) {
                    float down = (1.0f - n[1]) * 0.5f;
                    for (int c = 0; c < 3; c++) E[c] += down * (galb[c] * sky[c] * ground_light - sky[c]);
                }
                for (int k = 0; k < ns; k++) {
                    if (k == hit) continue;
                    float dd[3] = {centers[3 * k] - x[0], centers[3 * k + 1] - x[1], centers[3 * k + 2] - x[2]};
                    float il = 1.0f / fmaxf(sqrtf(dd[0] * dd[0] + dd[1] * dd[1] + dd[2] * dd[2]), 1e-12f);
                    float sa = fminf(radii[k] * il, 1.0f);
                    float hh = (n[0] * dd[0] + n[1] * dd[1] + n[2] * dd[2]) * il;
                    float sh = cap_share(hh, sa);
                    for (int c = 0; c < 3; c++) E[c] += sh * (salb[3 * k + c] * sky[c] * occ_light - sky[c]);
                }
                for (int c = 0; c < 3; c++) L[c] = alb[c] * fmaxf(E[c], 0.0f);
            }
            uint8_t *o = out + (i * w + j) * 3;
            for (int c = 0; c < 3; c++) o[c] = lut[(int)(clampf(L[c], 0.0f, 1.0f) * 4095.0f)];
        }
    }
}


/* Cloth: one frame of XPBD (Macklin et al. 2016) in small substeps, solved
 * Gauss-Seidel, constraint by constraint, with the body's tapered capsules
 * pushed out after every sweep. Double precision. Used by forge.animate.drape;
 * its Python solver is the reference this is tested against. */
static void cloth_collide(int n, double *X, const double *inv_m, int ncaps, const double *caps, double margin) {
    for (int p = 0; p < n; p++) {
        if (inv_m[p] == 0.0) continue;
        double best = 1e300, bn[3] = {0, 0, 0};
        for (int k = 0; k < ncaps; k++) {
            const double *c = caps + 8 * k;          /* a(3) c(3) r0 r1 */
            double ax[3] = {c[3] - c[0], c[4] - c[1], c[5] - c[2]};
            double rel[3] = {X[3 * p] - c[0], X[3 * p + 1] - c[1], X[3 * p + 2] - c[2]};
            double L2 = ax[0] * ax[0] + ax[1] * ax[1] + ax[2] * ax[2];
            double t = (rel[0] * ax[0] + rel[1] * ax[1] + rel[2] * ax[2]) / L2;
            t = t < 0 ? 0 : (t > 1 ? 1 : t);
            double v[3] = {rel[0] - t * ax[0], rel[1] - t * ax[1], rel[2] - t * ax[2]};
            double dist = sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
            double d = dist - (c[6] + (c[7] - c[6]) * t) - margin;
            if (d < best) {
                best = d;
                double iv = 1.0 / (dist > 1e-12 ? dist : 1e-12);
                bn[0] = v[0] * iv; bn[1] = v[1] * iv; bn[2] = v[2] * iv;
            }
        }
        if (best < 0) for (int c = 0; c < 3; c++) X[3 * p + c] -= best * bn[c];
    }
}

void forge_cloth_frame(int n, double *X, double *V, const double *inv_m,
                       int ne, const int *E, const double *L0, const double *comp,
                       int npin, const int *pin, const double *pins0, const double *pins1,
                       int ncaps, const double *caps0, const double *caps1,
                       double dt, int substeps, int iters, double g, double damping, double margin,
                       double *work /* 3n + ne + 8*ncaps */) {
    double h = dt / substeps;
    double *prev = work, *lam = work + 3 * n, *caps = lam + ne;
    for (int s = 1; s <= substeps; s++) {
        double w = (double)s / substeps;
        for (int k = 0; k < 8 * ncaps; k++) caps[k] = (1 - w) * caps0[k] + w * caps1[k];
        for (int p = 0; p < n; p++) {
            for (int c = 0; c < 3; c++) prev[3 * p + c] = X[3 * p + c];
            if (inv_m[p] == 0.0) continue;
            for (int c = 0; c < 3; c++) V[3 * p + c] *= (1.0 - damping);
            V[3 * p + 1] -= g * h;
            for (int c = 0; c < 3; c++) X[3 * p + c] += h * V[3 * p + c];
        }
        for (int q = 0; q < npin; q++)
            for (int c = 0; c < 3; c++) X[3 * pin[q] + c] = (1 - w) * pins0[3 * q + c] + w * pins1[3 * q + c];
        for (int e = 0; e < ne; e++) lam[e] = 0.0;
        for (int it = 0; it < iters; it++) {
            for (int e = 0; e < ne; e++) {
                int i = E[2 * e], j = E[2 * e + 1];
                double wi = inv_m[i], wj = inv_m[j];
                if (wi + wj == 0.0) continue;
                double d[3] = {X[3 * i] - X[3 * j], X[3 * i + 1] - X[3 * j + 1], X[3 * i + 2] - X[3 * j + 2]};
                double L = sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
                if (L < 1e-12) continue;
                double alpha = comp[e] / (h * h);
                double dl = (-(L - L0[e]) - alpha * lam[e]) / (wi + wj + alpha);
                lam[e] += dl;
                for (int c = 0; c < 3; c++) {
                    double corr = dl * d[c] / L;
                    X[3 * i + c] += wi * corr;
                    X[3 * j + c] -= wj * corr;
                }
            }
            cloth_collide(n, X, inv_m, ncaps, caps, margin);
        }
        for (int p = 0; p < n; p++) {
            if (inv_m[p] == 0.0) { for (int c = 0; c < 3; c++) V[3 * p + c] = 0.0; continue; }
            for (int c = 0; c < 3; c++) V[3 * p + c] = (X[3 * p + c] - prev[3 * p + c]) / h;
        }
    }
}
