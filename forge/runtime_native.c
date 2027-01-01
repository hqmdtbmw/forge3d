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
