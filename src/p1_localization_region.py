import math
e = 1e-7
k = math.pi / 180
da = 1.0
def cr(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])
def seg(lo, hi):
    lo, hi = lo % 360.0, hi % 360.0
    return [(lo, hi)] if lo <= hi else [(lo, 360.0), (0.0, hi)]
def cap(p, q):
    r = []
    for x0, x1 in p:
        for y0, y1 in q:
            lo, hi = max(x0, y0), min(x1, y1)
            if lo <= hi:
                r.append((lo, hi))
    return r
def all_directions_intersect_empty(z):
    if not z:
        return True
    c = seg(z[0][2] - da, z[0][2] + da)
    for _, _, t in z[1:]:
        c = cap(c, seg(t - da, t + da))
        if not c:
            return True
    return len(c) == 0
def planes(z):
    h = []
    for x, y, t in z:
        u = (t - da) * k
        v = (t + da) * k
        su, cu = math.sin(u), math.cos(u)
        sv, cv = math.sin(v), math.cos(v)
        h.append((-su, cu, su * x - cu * y))
        h.append((sv, -cv, -sv * x + cv * y))
    return h
def hull(p):
    p = sorted(set(p))
    if len(p) <= 1:
        return p
    lo, hi = [], []
    for q in p:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], q) <= 0:
            lo.pop()
        lo.append(q)
    for q in reversed(p):
        while len(hi) >= 2 and cr(hi[-2], hi[-1], q) <= 0:
            hi.pop()
        hi.append(q)
    return lo[:-1] + hi[:-1]
def localization_region(z):
    if not all_directions_intersect_empty(z):
        print("  [警告] 方向区间交集非空，定位区域无界")
        return None
    h = planes(z)
    n = len(h)
    q = []
    for i in range(n):
        for j in range(i + 1, n):
            a1, b1, c1 = h[i]
            a2, b2, c2 = h[j]
            de = a1 * b2 - a2 * b1
            if abs(de) < e:
                continue
            x = (b1 * c2 - b2 * c1) / de
            y = (c1 * a2 - c2 * a1) / de
            if all(a * x + b * y + c >= -e * 10 for a, b, c in h):
                q.append((x, y))
    if not q:
        print("  [警告] 无可行交点，定位区域为空")
        return None
    p = hull(q)
    if len(p) < 3:
        print(f"  [警告] 凸包退化（{len(p)} 个点）")
        return p if p else None
    return p
def rotating_calipers(p):
    n = len(p)
    if n == 0:
        return 0.0, (0, 0), (0, 0)
    if n == 1:
        return 0.0, p[0], p[0]
    if n == 2:
        return dist(p[0], p[1]), p[0], p[1]
    if cr(p[0], p[1], p[2]) < 0:
        p = p[::-1]
    j, md, bi, bj = 1, 0.0, 0, 0
    for i in range(n):
        ni = (i + 1) % n
        while True:
            nj = (j + 1) % n
            if abs(cr(p[i], p[ni], p[nj])) > abs(cr(p[i], p[ni], p[j])):
                j = nj
            else:
                break
        for u, v in ((i, j), (ni, j)):
            d = dist(p[u], p[v])
            if d > md:
                md, bi, bj = d, u, v
    return md, p[bi], p[bj]
def check_coverage(p, d, a, b):
    cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    r = d / 2
    for v in p:
        if math.hypot(v[0] - cx, v[1] - cy) > r + e:
            return False, v
    return True, None
def solve_problem1(z):
    r = {
        "bounded": False, "vertices": None, "diameter": 0.0,
        "diameter_pair": None, "covers": False, "violating_point": None,
    }
    if not all_directions_intersect_empty(z):
        print("定位区域无界（方向区间有公共方向）")
        return r
    r["bounded"] = True
    p = localization_region(z)
    if p is None or len(p) < 3:
        print("定位区域退化或为空")
        return r
    d, a, b = rotating_calipers(p)
    r["vertices"] = p
    r["diameter"] = d
    r["diameter_pair"] = (a, b)
    r["covers"], r["violating_point"] = check_coverage(p, d, a, b)
    return r
def run_tests():
    t = [
        ("测试1: 有界", [(0, 0, 45), (1000, 0, 135)]),
        ("测试2: 无界（区间重叠）", [(0, 0, 45), (1000, 0, 46)]),
        ("测试3: 端点相切（无界）", [(0, 0, 45), (1000, 0, 47)]),
        ("测试4: 三检测点有界", [(0, 0, 30), (1200, 0, 150), (600, 1000, 270)]),
        ("测试5: 三检测点端点相切（无界）", [(0, 0, 10), (500, 0, 12), (500, 500, 12)]),
        ("测试6: 对称布局（预期不覆盖）",
         [(700, 0, 180), (-350, 606, 300), (-350, -606, 60)]),
    ]
    for name, z in t:
        r = solve_problem1(z)
        print(f"\n{name}")
        print(f"  有界: {r['bounded']}, 直径: {r['diameter']:.2f}, 覆盖: {r['covers']}")
        if r["vertices"]:
            for i, v in enumerate(r["vertices"]):
                print(f"    V{i}: ({v[0]:.2f}, {v[1]:.2f})")
    tri = [(0.0, 0.0), (100.0, 0.0), (50.0, 50.0 * math.sqrt(3))]
    d, a, b = rotating_calipers(tri)
    ok, vp = check_coverage(tri, d, a, b)
    print(f"\n测试7: 等边三角形 直径={d:.2f}（预期100），覆盖={ok}（预期False），越界点={vp}")
if __name__ == "__main__":
    run_tests()