/* FORGE native runtime: one ray per pixel + baked-light lookup, sRGB 8-bit out.
 * Same maths as forge.runtime.FastRuntime (the Python path stays the reference
 * and the fallback); tests compare the two frame by frame. */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>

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

/* 4-D table (theta, phi, view angle, view azimuth) x RGB, bilinear in each pair */
static inline void view_lookup(const float *T, const int *dims, float th, float ph, float al, float ps, float out[3]) {
    int nt = dims[0], nph = dims[1], na = dims[2], nps = dims[3];
    float v[4] = {th / 3.14159265359f * nt - 0.5f, ph / 6.28318530718f * nph - 0.5f,
                  al / 1.57079632679f * na - 0.5f, ps / 6.28318530718f * nps - 0.5f};
    int n[4] = {nt, nph, na, nps}, wrap[4] = {0, 1, 0, 1}, i0[4], i1[4];
    float f[4];
    for (int d = 0; d < 4; d++) {
        float x = v[d];
        if (wrap[d]) {
            float fl = floorf(x);
            int a = (int)fl;
            f[d] = x - fl;
            i0[d] = ((a % n[d]) + n[d]) % n[d];
            i1[d] = (i0[d] + 1) % n[d];
        } else {
            x = clampf(x, 0.0f, (float)(n[d] - 1));
            i0[d] = (int)x;
            i1[d] = i0[d] + 1 < n[d] ? i0[d] + 1 : n[d] - 1;
            f[d] = x - i0[d];
        }
    }
    out[0] = out[1] = out[2] = 0.0f;
    for (int c0 = 0; c0 < 2; c0++) for (int c1 = 0; c1 < 2; c1++) for (int c2 = 0; c2 < 2; c2++) for (int c3 = 0; c3 < 2; c3++) {
        float w = (c0 ? f[0] : 1 - f[0]) * (c1 ? f[1] : 1 - f[1]) * (c2 ? f[2] : 1 - f[2]) * (c3 ? f[3] : 1 - f[3]);
        long idx = ((((long)(c0 ? i1[0] : i0[0]) * nph + (c1 ? i1[1] : i0[1])) * na + (c2 ? i1[2] : i0[2])) * nps
                    + (c3 ? i1[3] : i0[3])) * 3;
        out[0] += w * T[idx]; out[1] += w * T[idx + 1]; out[2] += w * T[idx + 2];
    }
}

#define FORGE_FAR 1e30f   /* "no hit" distance: finite, so the file can be built with -ffast-math */

/* One row at a time, in structure-of-arrays passes, so the compiler can run
 * the ray set-up, the sphere and ground tests and the angle maths (acosf,
 * atan2f, through the vector maths library) on 8 pixels at once. Only the
 * bilinear lookup and the colour table stay one pixel at a time. */
void forge_render(int w, int h, const float *eye, const float *fwd, const float *right, const float *up,
                  float half, float aspect,
                  int ns, const float *centers, const float *radii, const float *salb,
                  const float *grids, const int *nt, const int *nphi, const long *goff,
                  int has_ground, float gy, float gcx, float gcz, float ghalf, int gn,
                  const float *ggrid, const float *galb, const float *sky,
                  const int *vdims, const float *views, const long *voff,
                  const uint8_t *lut, uint8_t *out, int threads) {
    if (threads < 1) threads = 1;
    const float e0 = eye[0], e1 = eye[1], e2 = eye[2];
    #pragma omp parallel num_threads(threads)
    {
        float *buf = (float *)malloc(sizeof(float) * 6 * (size_t)w);
        int *hit = (int *)malloc(sizeof(int) * (size_t)w);
        float *dx = buf, *dy = buf + w, *dz = buf + 2 * w, *tb = buf + 3 * w, *th = buf + 4 * w, *ph = buf + 5 * w;
        #pragma omp for schedule(dynamic, 4)
        for (int i = 0; i < h; i++) {
            const float v = (1.0f - (i + 0.5f) / h * 2.0f) * half;
            const float bx = fwd[0] + v * up[0], by = fwd[1] + v * up[1], bz = fwd[2] + v * up[2];
            const float us = half * aspect;
            #pragma omp simd
            for (int j = 0; j < w; j++) {
                float u = ((j + 0.5f) / w * 2.0f - 1.0f) * us;
                float x = bx + u * right[0], y = by + u * right[1], z = bz + u * right[2];
                float inv = 1.0f / sqrtf(x * x + y * y + z * z);
                dx[j] = x * inv; dy[j] = y * inv; dz[j] = z * inv;
                tb[j] = FORGE_FAR; hit[j] = -1;
            }
            for (int k = 0; k < ns; k++) {
                const float o0 = e0 - centers[3 * k], o1 = e1 - centers[3 * k + 1], o2 = e2 - centers[3 * k + 2];
                const float cq = o0 * o0 + o1 * o1 + o2 * o2 - radii[k] * radii[k];
                #pragma omp simd
                for (int j = 0; j < w; j++) {
                    float b = o0 * dx[j] + o1 * dy[j] + o2 * dz[j];
                    float disc = b * b - cq;
                    float sq = sqrtf(fmaxf(disc, 0.0f));
                    float t = -b - sq;
                    t = t <= 1e-6f ? -b + sq : t;   /* camera inside the sphere: the exit hit */
                    int ok = disc >= 0.0f && t > 1e-6f && t < tb[j];
                    tb[j] = ok ? t : tb[j];
                    hit[j] = ok ? k : hit[j];
                }
            }
            if (has_ground) {
                #pragma omp simd
                for (int j = 0; j < w; j++) {
                    float t = (gy - e1) / (dy[j] < 0.0f ? dy[j] : -1.0f);
                    int ok = dy[j] < 0.0f && t > 1e-6f && t < tb[j];
                    tb[j] = ok ? t : tb[j];
                    hit[j] = ok ? ns : hit[j];
                }
            }
            /* sphere normals to texture angles, 8 pixels at a time (misses get dummy angles) */
            #pragma omp simd
            for (int j = 0; j < w; j++) {
                int k = hit[j] >= 0 && hit[j] < ns ? hit[j] : 0;
                float ir = ns > 0 ? 1.0f / radii[k] : 0.0f;
                float cx = ns > 0 ? centers[3 * k] : 0.0f, cy = ns > 0 ? centers[3 * k + 1] : 0.0f,
                      cz = ns > 0 ? centers[3 * k + 2] : 0.0f;
                float t = tb[j] < FORGE_FAR ? tb[j] : 0.0f;
                float n0 = (e0 + t * dx[j] - cx) * ir, n1 = (e1 + t * dy[j] - cy) * ir, n2 = (e2 + t * dz[j] - cz) * ir;
                th[j] = acosf(clampf(n1, -1.0f, 1.0f));
                float p = atan2f(n2, n0);
                ph[j] = p < 0.0f ? p + 6.28318530718f : p;
            }
            uint8_t *row = out + (size_t)i * w * 3;
            for (int j = 0; j < w; j++) {
                float L[3] = {sky[0], sky[1], sky[2]};
                int k = hit[j];
                if (k >= 0 && k < ns && vdims[4 * k] > 0) {
                    /* metal or glossy: outgoing light from the view table, by surface point and view */
                    float st = sinf(th[j]), ct = cosf(th[j]), sp = sinf(ph[j]), cp = cosf(ph[j]);
                    float n[3] = {st * cp, ct, st * sp}, et[3] = {ct * cp, -st, ct * sp}, ep[3] = {-sp, 0.0f, cp};
                    float wo[3] = {-dx[j], -dy[j], -dz[j]};
                    float cz = clampf(wo[0] * n[0] + wo[1] * n[1] + wo[2] * n[2], 0.0f, 1.0f);
                    float al = acosf(cz);
                    float ps = atan2f(wo[0] * ep[0] + wo[1] * ep[1] + wo[2] * ep[2],
                                      wo[0] * et[0] + wo[1] * et[1] + wo[2] * et[2]);
                    if (ps < 0) ps += 6.28318530718f;
                    view_lookup(views + voff[k], vdims + 4 * k, th[j], ph[j], al, ps, L);
                } else if (k >= 0 && k < ns) {
                    float g[3];
                    bilinear(grids + goff[k], nt[k], nphi[k], th[j] / 3.14159265359f * nt[k],
                             ph[j] / 6.28318530718f * nphi[k], 1, g);
                    for (int c = 0; c < 3; c++) L[c] = salb[3 * k + c] * g[c];
                } else if (k == ns) {
                    float x = e0 + tb[j] * dx[j], z = e2 + tb[j] * dz[j];
                    float a = (x - gcx) / ghalf, cc = (z - gcz) / ghalf;
                    float g[3] = {sky[0], sky[1], sky[2]};
                    if (fabsf(a) <= 1 && fabsf(cc) <= 1) bilinear(ggrid, gn, gn, (a + 1) / 2 * gn, (cc + 1) / 2 * gn, 0, g);
                    for (int c = 0; c < 3; c++) L[c] = galb[c] * g[c];
                }
                uint8_t *o = row + j * 3;
                for (int c = 0; c < 3; c++) o[c] = lut[(int)(clampf(L[c], 0.0f, 1.0f) * 4095.0f)];
            }
        }
        free(buf);
        free(hit);
    }
}


/* sRGB 8-bit RGB to 8-bit YUV 4:2:0, BT.709, limited range, with exact
 * rounding; each chroma sample is the mean of its 2x2 pixels. Doing this here
 * saves the encoder its own colour conversion and halves the bytes piped to
 * it. w and h must be even. */
void forge_rgb_to_yuv420(int w, int h, const uint8_t *rgb, uint8_t *yuv, int threads) {
    if (threads < 1) threads = 1;
    uint8_t *Y = yuv, *U = yuv + (size_t)w * h, *V = U + (size_t)(w / 2) * (h / 2);
    const float kr = 0.2126f, kg = 0.7152f, kb = 0.0722f;
    #pragma omp parallel for schedule(static) num_threads(threads)
    for (int i = 0; i < h / 2; i++) {
        for (int r = 0; r < 2; r++) {
            const uint8_t *src = rgb + (size_t)(2 * i + r) * w * 3;
            uint8_t *dst = Y + (size_t)(2 * i + r) * w;
            #pragma omp simd
            for (int j = 0; j < w; j++) {
                float y = kr * src[3 * j] + kg * src[3 * j + 1] + kb * src[3 * j + 2];
                dst[j] = (uint8_t)(16.0f + y * (219.0f / 255.0f) + 0.5f);
            }
        }
        const uint8_t *a = rgb + (size_t)(2 * i) * w * 3, *b = a + (size_t)w * 3;
        uint8_t *u = U + (size_t)i * (w / 2), *v = V + (size_t)i * (w / 2);
        #pragma omp simd
        for (int j = 0; j < w / 2; j++) {
            float R = 0.25f * (a[6 * j] + a[6 * j + 3] + b[6 * j] + b[6 * j + 3]);
            float G = 0.25f * (a[6 * j + 1] + a[6 * j + 4] + b[6 * j + 1] + b[6 * j + 4]);
            float B = 0.25f * (a[6 * j + 2] + a[6 * j + 5] + b[6 * j + 2] + b[6 * j + 5]);
            float y = kr * R + kg * G + kb * B;
            u[j] = (uint8_t)(128.0f + (B - y) * (224.0f / 255.0f / 1.8556f) + 0.5f);
            v[j] = (uint8_t)(128.0f + (R - y) * (224.0f / 255.0f / 1.5748f) + 0.5f);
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
            float tbest = FORGE_FAR; int hit = -1;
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
