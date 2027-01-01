// FORGE native analytic CSG ray kernel, C ABI v1. No external dependencies.
// Inputs are typed, topologically ordered nodes; outputs are per-ray boundaries.
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <new>
#include <vector>

#if defined(_WIN32)
#define FORGE_EXPORT __declspec(dllexport)
#else
#define FORGE_EXPORT __attribute__((visibility("default")))
#endif

extern "C" {
struct ForgeNode {
    int32_t kind, left, right, reserved;
    double p[6]; // center xyz, then radius/height or full box xyz sizes
};
FORGE_EXPORT int forge_query_abi() { return 1; }
}

namespace {
constexpr size_t MAX_NODES = 4096;
constexpr size_t MAX_POTENTIAL_EVENTS = 1000000;
constexpr double INF = std::numeric_limits<double>::infinity();

struct Vec { double x[3]; };
struct Edge { double t; Vec n; };
using Events = std::vector<Edge>;

bool finite_number(double x) { return std::isfinite(x) && std::abs(x) <= 1e50; }
bool finite_vec(const Vec &v) { return finite_number(v.x[0]) && finite_number(v.x[1]) && finite_number(v.x[2]); }
double norm(const Vec &v) { return std::hypot(v.x[0], v.x[1], v.x[2]); }
Vec zero() { return Vec{{0, 0, 0}}; }
Vec neg(Vec v) { for (double &x : v.x) x = -x; return v; }
Edge infinite_low() { return Edge{-INF, zero()}; }
Edge infinite_high() { return Edge{INF, zero()}; }

struct Interval {
    bool valid;
    Edge lo, hi;
};
Interval empty() { return Interval{false, infinite_low(), infinite_high()}; }
Interval whole() { return Interval{true, infinite_low(), infinite_high()}; }
Interval slab(double x, double d, double half, int axis) {
    if (d == 0) return std::abs(x) <= half ? whole() : empty();
    Vec lo = zero(), hi = zero();
    lo.x[axis] = -1; hi.x[axis] = 1;
    Edge a{(-half - x) / d, lo}, b{(half - x) / d, hi};
    if (d < 0) std::swap(a, b);
    return Interval{true, a, b};
}
Interval round_interval(const Vec &x, const Vec &d, double r, bool cylinder) {
    Vec radial = x, dir = d;
    if (cylinder) { radial.x[1] = 0; dir.x[1] = 0; }
    double speed = norm(dir);
    if (speed == 0) return norm(radial) <= r ? whole() : empty();
    Vec u = zero(), near = zero();
    double along = 0;
    for (int j = 0; j < 3; ++j) { u.x[j] = dir.x[j] / speed; along -= radial.x[j] * u.x[j]; }
    for (int j = 0; j < 3; ++j) near.x[j] = radial.x[j] + along * u.x[j];
    double distance = norm(near);
    if (distance >= r) return empty(); // tangent intervals have zero volume
    double span = std::sqrt((r - distance) * (r + distance));
    Vec a = zero(), b = zero();
    for (int j = 0; j < 3; ++j) {
        a.x[j] = (near.x[j] - span * u.x[j]) / r;
        b.x[j] = (near.x[j] + span * u.x[j]) / r;
    }
    return Interval{true, Edge{(along - span) / speed, a}, Edge{(along + span) / speed, b}};
}
Interval clip(Interval a, const Interval &b) {
    if (!a.valid || !b.valid) return empty();
    if (b.lo.t > a.lo.t) a.lo = b.lo;
    if (b.hi.t < a.hi.t) a.hi = b.hi;
    if (a.lo.t >= a.hi.t) return empty();
    return a;
}
void append_interval(Events &out, const Interval &v) {
    if (v.valid && std::isfinite(v.lo.t) && std::isfinite(v.hi.t)) {
        out.push_back(v.lo); out.push_back(v.hi);
    }
}
bool occupied(int kind, bool a, bool b) {
    return kind == 4 ? (a || b) : kind == 5 ? (a && b) : (a && !b);
}
void combine(int kind, const Events &a, const Events &b, Events &out) {
    size_t i = 0, j = 0;
    bool in_a = false, in_b = false, was = false;
    while (i < a.size() || j < b.size()) {
        double t = std::min(i < a.size() ? a[i].t : INF, j < b.size() ? b[j].t : INF);
        Edge edge{t, zero()};
        bool side_b = false;
        // Apply coincident crossings together; stable order matches CRR v1.
        while (i < a.size() && a[i].t == t) { edge = a[i++]; in_a = !in_a; side_b = false; }
        while (j < b.size() && b[j].t == t) { edge = b[j++]; in_b = !in_b; side_b = true; }
        bool now = occupied(kind, in_a, in_b);
        if (was != now) {
            if (kind == 6 && side_b) edge.n = neg(edge.n);
            out.push_back(edge);
            was = now;
        }
    }
}
void primitive(const ForgeNode &node, const Vec &o, const Vec &d, Events &out) {
    Vec x = zero();
    for (int j = 0; j < 3; ++j) x.x[j] = o.x[j] - node.p[j];
    if (node.kind == 1) { append_interval(out, round_interval(x, d, node.p[3], false)); return; }
    if (node.kind == 3) {
        // Match the CRR cap-before-radial tie ordering.
        append_interval(out, clip(slab(x.x[1], d.x[1], node.p[4] / 2, 1),
                                  round_interval(x, d, node.p[3], true)));
        return;
    }
    Interval b = whole();
    for (int j = 0; j < 3; ++j) b = clip(b, slab(x.x[j], d.x[j], node.p[3+j] / 2, j));
    append_interval(out, b);
}
int validate_nodes(const ForgeNode *nodes, size_t n, size_t root) {
    if (!nodes || n == 0 || n > MAX_NODES || root >= n) return -1;
    std::vector<size_t> potential(n);
    size_t total = 0;
    for (size_t i = 0; i < n; ++i) {
        const auto &v = nodes[i];
        if (v.kind < 1 || v.kind > 6 || v.reserved != 0) return -1;
        int count = v.kind == 1 ? 4 : v.kind == 2 ? 6 : v.kind == 3 ? 5 : 0;
        for (int j = 0; j < count; ++j) if (!finite_number(v.p[j])) return -1;
        if ((v.kind == 1 && v.p[3] < 1e-50) ||
            (v.kind == 2 && (v.p[3] < 1e-50 || v.p[4] < 1e-50 || v.p[5] < 1e-50)) ||
            (v.kind == 3 && (v.p[3] < 1e-50 || v.p[4] < 1e-50))) return -1;
        if (v.kind <= 3) potential[i] = 2;
        else {
            if (v.left < 0 || v.right < 0 || size_t(v.left) >= i || size_t(v.right) >= i) return -1;
            potential[i] = potential[v.left] + potential[v.right];
            if (potential[i] > 2 * MAX_NODES) return -2;
        }
        total += potential[i];
        if (total > MAX_POTENTIAL_EVENTS) return -2;
    }
    return 0;
}
}

extern "C" FORGE_EXPORT int forge_query_batch(
    const ForgeNode *nodes, size_t node_count, size_t root,
    const double *origins, const double *directions, size_t ray_count,
    double minimum, int mode, double *out_t, double *out_normals) {
    // mode 0: first t > minimum; mode 1: closest boundary to t=0.
    // Return 0 on success, -1 invalid input, -2 resource budget, -3 allocation.
    if (!origins || !directions || !out_t || !out_normals || !finite_number(minimum)
        || (mode != 0 && mode != 1)) return -1;
    try {
        int valid = validate_nodes(nodes, node_count, root);
        if (valid) return valid;
        std::vector<Events> work(node_count);
        for (size_t ray = 0; ray < ray_count; ++ray) {
            Vec o{{origins[3*ray], origins[3*ray+1], origins[3*ray+2]}};
            Vec d{{directions[3*ray], directions[3*ray+1], directions[3*ray+2]}};
            if (!finite_vec(o) || !finite_vec(d) || norm(d) < 1e-50) return -1;
            for (size_t i = 0; i < node_count; ++i) {
                auto &events = work[i]; events.clear();
                if (nodes[i].kind <= 3) primitive(nodes[i], o, d, events);
                else combine(nodes[i].kind, work[nodes[i].left], work[nodes[i].right], events);
            }
            double t = INF; Vec normal = zero();
            for (const Edge &edge : work[root]) {
                if (!std::isfinite(edge.t)) return -1;
                bool better = mode == 0 ? (edge.t > minimum && edge.t < t) :
                              (!std::isfinite(t) || std::abs(edge.t) < std::abs(t));
                if (better) { t = edge.t; normal = edge.n; }
            }
            out_t[ray] = t;
            for (int j = 0; j < 3; ++j) out_normals[3*ray+j] = normal.x[j];
        }
        return 0;
    } catch (const std::bad_alloc &) { return -3; }
      catch (...) { return -3; }
}
