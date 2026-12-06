import math
e = 1e-7
k = math.pi / 180
da = 1.0  # 示向度测量误差幅度 Δ=1°

# ========== 问题一复用：半平面交求定位区域 + 旋转卡壳求直径 ==========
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

def directions_intersect_empty(z):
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
        u, v = (t - da) * k, (t + da) * k
        su, cu = math.sin(u), math.cos(u)
        sv, cv = math.sin(v), math.cos(v)
        h.append((-su, cu, su * x - cu * y))
        h.append((sv, -cv, -sv * x + cv * y))
    return h

def cr(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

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
    if not directions_intersect_empty(z):
        return None
    h = planes(z)
    q = []
    for i in range(len(h)):
        for j in range(i + 1, len(h)):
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
        return None
    p = hull(q)
    return p if len(p) >= 3 else None

def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])

def diameter(p):
    n = len(p)
    if n <= 1:
        return 0.0
    if n == 2:
        return dist(p[0], p[1])
    if cr(p[0], p[1], p[2]) < 0:
        p = p[::-1]
    j, md = 1, 0.0
    for i in range(n):
        ni = (i + 1) % n
        while True:
            nj = (j + 1) % n
            if abs(cr(p[i], p[ni], p[nj])) > abs(cr(p[i], p[ni], p[j])):
                j = nj
            else:
                break
        md = max(md, dist(p[i], p[j]), dist(p[ni], p[j]))
    return md

# ========== 问题二：决策变量、可行域与内层定位区域最大求值 ==========
def theta2(d1, L, alpha):
    # S2 指向干扰源的真实方位角（atan2 自动处理象限，归一到 [0,360)）
    return math.degrees(math.atan2(-L * math.sin(alpha * k),
                                   d1 - L * math.cos(alpha * k))) % 360.0

def Lmax(alpha):
    # 可行域上界 L <= min(50cos + sqrt(10^6-2500 sin^2), 2000 cos)
    a = alpha * k
    return min(50 * math.cos(a) + math.sqrt(1e6 - 2500 * math.sin(a) ** 2),
               2000 * math.cos(a))

def worst_diameter(L, alpha, d1_nodes):
    # 内层 max：枚举源距 d1 与四种误差组合 (±1°, ±1°)，取定位区域直径的最大值
    S2 = (L * math.cos(alpha * k), L * math.sin(alpha * k))
    worst, src = -1.0, None
    for d1 in d1_nodes:
        t2 = theta2(d1, L, alpha)
        for s1 in (-da, da):
            for s2 in (-da, da):
                p = localization_region([(0.0, 0.0, 0.0 + s1),
                                         (S2[0], S2[1], t2 + s2)])
                if p is None:
                    continue
                D = diameter(p)
                if D > worst:
                    worst, src = D, (d1, s1, s2)
    return worst, src

# ========== 外层 min：极坐标网格（粗网格 + 两轮局部加密） ==========
def min_max_search():
    best = (float('inf'), None, None)
    d1c = [50 + i * (1500 - 50) / 14 for i in range(15)]   # 粗网格 n_d=15
    d1f = [50 + i * (1500 - 50) / 28 for i in range(29)]   # 加密 n_d=29
    for alpha in range(5, 85, 2):                           # 第一步：粗网格
        Lm = Lmax(alpha)
        L = 200.0
        while L <= Lm + e:
            w, src = worst_diameter(L, alpha, d1c)
            if w < best[0]:
                best = (w, (L, alpha), src)
            L += 10.0
    L0, a0 = best[1]
    for alpha in [a0 - 4 + i for i in range(9)]:           # 第二步：第一轮加密
        if alpha <= 0 or alpha >= 90:
            continue
        Lm = Lmax(alpha)
        L = max(200.0, L0 - 40)
        hi = min(Lm, L0 + 40)
        while L <= hi + e:
            w, src = worst_diameter(L, alpha, d1f)
            if w < best[0]:
                best = (w, (L, alpha), src)
            L += 5.0
    L0, a0 = best[1]
    for alpha in [a0 - 1 + i for i in range(3)]:           # 第三步：第二轮加密
        Lm = Lmax(alpha)
        L = max(200.0, L0 - 10)
        hi = min(Lm, L0 + 10)
        while L <= hi + e:
            w, src = worst_diameter(L, alpha, d1f)
            if w < best[0]:
                best = (w, (L, alpha), src)
            L += 2.0
    return best

# ========== 交叉验证：旋转卡壳 vs 顶点全枚举 ==========
def cross_check(L, alpha, d1, s1, s2):
    S2 = (L * math.cos(alpha * k), L * math.sin(alpha * k))
    t2 = theta2(d1, L, alpha)
    z = [(0.0, 0.0, 0.0 + s1), (S2[0], S2[1], t2 + s2)]
    p = localization_region(z)
    D1 = diameter(p)
    h = planes(z)
    v = []
    for i in range(len(h)):
        for j in range(i + 1, len(h)):
            a1, b1, c1 = h[i]
            a2, b2, c2 = h[j]
            de = a1 * b2 - a2 * b1
            if abs(de) < e:
                continue
            x = (b1 * c2 - b2 * c1) / de
            y = (c1 * a2 - c2 * a1) / de
            if all(a * x + b * y + c >= -e * 10 for a, b, c in h):
                v.append((x, y))
    D2 = max(dist(u, w) for u in v for w in v)
    return D1, D2

def verify_90():
    # 验证(3)：90° 交会处四种误差组合的定位直径（对应正文表 p2-90）
    L, alpha = 1040.0, 35.0
    d1 = L * math.cos(alpha * k)           # 90° 交会源距 ≈ 852 m
    S2 = (L * math.cos(alpha * k), L * math.sin(alpha * k))
    t2 = theta2(d1, L, alpha)
    Da = 2 * da * k * math.hypot(d1, L * math.sin(alpha * k))   # 解析直径 36.3 m
    print("\n90° 交会处四种误差组合的定位直径（解析值 %.1f m）：" % Da)
    for s1 in (-da, da):
        for s2 in (-da, da):
            p = localization_region([(0.0, 0.0, 0.0 + s1),
                                     (S2[0], S2[1], t2 + s2)])
            D = diameter(p) if p is not None else float('nan')
            phi = 90.0 + s2 - s1
            print("  (δ1,δ2)=(%+.0f°,%+.0f°)  交会角 %.0f°  精确直径 %.1f m  精确/解析 %.2f"
                  % (s1, s2, phi, D, D / Da))

def run():
    w, (L, alpha), src = min_max_search()
    print("网格最优 (L*, alpha*) = (%.1f m, %.0f°) ，定位区域最大直径 D* = %.1f m"
          % (L, alpha, w))
    print("定位区域最大时的来源 (d1, delta1, delta2) = (%.0f m, %+.0f°, %+.0f°)"
          % (src[0], src[1], src[2]))
    print("最优点坐标 S2* = (%.1f, %.1f) m"
          % (L * math.cos(alpha * k), L * math.sin(alpha * k)))
    d1f = [50 + i * (1500 - 50) / 28 for i in range(29)]
    wr, sr = worst_diameter(1040.0, 35.0, d1f)
    print("推荐点 (1040 m, 35°) 的定位区域最大直径 = %.1f m" % wr)
    print("其定位区域最大时的来源 (d1, delta1, delta2) = (%.0f, %+.0f, %+.0f)"
          % (sr[0], sr[1], sr[2]))
    D1, D2 = cross_check(1040.0, 35.0, sr[0], sr[1], sr[2])
    print("交叉验证：旋转卡壳 %.6f m vs 顶点全枚举 %.6f m，差 %.2e m"
          % (D1, D2, abs(D1 - D2)))
    verify_90()

if __name__ == "__main__":
    run()
