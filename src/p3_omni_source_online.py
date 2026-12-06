import argparse
import json
import math
import os
import socket
import sys
import time
import urllib.request
DEG = math.pi / 180.0
def _coverage_samples(step_deg=15, nr=12, R=1800.0):
    cells = [(0.0, 0.0)]
    for i in range(1, nr + 1):
        r = R * (i / float(nr)) ** 0.5
        for a in range(0, 360, step_deg):
            t = a * DEG
            cells.append((r * math.cos(t), r * math.sin(t)))
    return cells
COVERAGE_SAMPLES = _coverage_samples()
class Settings(object):
    ARENA_R = 1800.0
    REACH_MIN = 1000.0
    REACH_MAX = 1500.0
    CLEAR_RADIUS = 20.0
    NEAR_RADIUS = 5.0
    BEARING_ERR = 1.0
    POLY_SIDES = 72
    EPS_MARGIN = 0.01
    CERT_RADIUS = 19.95
    HALVE_LIMIT = 12
    DETOUR_RADIUS = 1200.0
    SRC_MIN = 10
    SRC_MAX = 16
    SITES = [(0.0, 0.0),
           (1200.0, 0.0), (600.0, 600.0 * math.sqrt(3)),
           (-600.0, 600.0 * math.sqrt(3)), (-1200.0, 0.0),
           (-600.0, -600.0 * math.sqrt(3)), (600.0, -600.0 * math.sqrt(3))]
    BAND_L_MIN = 985.0
    BAND_L_MAX = 1045.0
    BAND_A_MIN = 21.0
    BAND_A_MAX = 52.0
    BAND_L_STEP = 20.0
    BAND_A_STEP = 6.0
    D1_NODES = 11
    INNER_SIDES = 64
    DIAM_WEIGHT = 0.0
    TIE_REL = 0.0
    TIE_ABS = 0.5
    SHORTLIST = 8
    TIE_MODE = "dmax"
    ROUTE_TARGET = "mec"
    ANCHOR_RULE = "ported"
    ANCHOR_DIAM = 0.5
    ANCHOR_CENTRE = 0.5
    ANCHOR_SIDE = 40.0
    HALVE_RULE = "ours"
    TOUR_RULE = "tsp_w"
    TARGET_VALUE = 1.0
    DIST_SMOOTH = 300.0
    VALUE_DISCOUNT = 300.0
def _disc_polygon(c, r, sides):
    return [(c[0] + r * math.cos(2 * math.pi * (k + 0.5) / sides),
             c[1] + r * math.sin(2 * math.pi * (k + 0.5) / sides)) for k in range(sides)]
def _trim_halfplane(P, n, lim):
    if not P:
        return []
    Q = []
    prev = P[-1]
    gp = n[0] * prev[0] + n[1] * prev[1] - lim
    for here in P:
        gc = n[0] * here[0] + n[1] * here[1] - lim
        if (gp <= 0) != (gc <= 0):
            t = gp / (gp - gc) if gp != gc else 0.0
            Q.append((prev[0] + t * (here[0] - prev[0]), prev[1] + t * (here[1] - prev[1])))
        if gc <= 0:
            Q.append(here)
        prev, gp = here, gc
    out = []
    for p in Q:
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > 1e-12:
            out.append(p)
    if len(out) > 1 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) < 1e-12:
        out.pop()
    return out
def _trim_sector(P, p, heading, eps_deg):
    lo = (heading - eps_deg) * DEG
    hi = (heading + eps_deg) * DEG
    ul = (math.cos(lo), math.sin(lo))
    uu = (math.cos(hi), math.sin(hi))
    P = _trim_halfplane(P, (ul[1], -ul[0]), ul[1] * p[0] - ul[0] * p[1] + Settings.EPS_MARGIN)
    if len(P) >= 3:
        P = _trim_halfplane(P, (-uu[1], uu[0]), -uu[1] * p[0] + uu[0] * p[1] + Settings.EPS_MARGIN)
    return P
def uncertainty_region(sights, neg_pos=(), rho_min=Settings.REACH_MIN, rho_max=Settings.REACH_MAX):
    P = _disc_polygon((0.0, 0.0), Settings.ARENA_R + Settings.EPS_MARGIN, Settings.POLY_SIDES)
    nrm = [(math.cos(k * 2 * math.pi / Settings.POLY_SIDES),
            math.sin(k * 2 * math.pi / Settings.POLY_SIDES)) for k in range(Settings.POLY_SIDES)]
    for (px, py, heading) in sights:
        P = _trim_sector(P, (px, py), heading, Settings.BEARING_ERR)
        if len(P) < 3:
            return []
        if rho_max < float("inf"):
            for nn in nrm:
                P = _trim_halfplane(P, nn, nn[0] * px + nn[1] * py + rho_max + Settings.EPS_MARGIN)
            if len(P) < 3:
                return []
    for (nx, ny) in neg_pos:
        for (px, py, _b) in sights:
            delta = (nx - px, ny - py)
            sep = math.hypot(delta[0], delta[1])
            if sep <= 1e-7:
                continue
            nn = (delta[0] / sep, delta[1] / sep)
            P = _trim_halfplane(P, nn, nn[0] * px + nn[1] * py + sep / 2 + Settings.EPS_MARGIN)
            if len(P) < 3:
                return []
    return P
def polygon_diameter(verts):
    n = len(verts)
    winner, ai, bi = 0.0, 0, 0
    for i in range(n):
        for j in range(i + 1, n):
            d = math.hypot(verts[i][0] - verts[j][0], verts[i][1] - verts[j][1])
            if d > winner:
                winner, ai, bi = d, i, j
    return winner, (verts[ai] if n else None), (verts[bi] if n else None)
def _circle_from_three(a, b, c):
    d = 2 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
    if abs(d) < 1e-12:
        return None
    ux = ((a[0] ** 2 + a[1] ** 2) * (b[1] - c[1]) + (b[0] ** 2 + b[1] ** 2) * (c[1] - a[1]) +
          (c[0] ** 2 + c[1] ** 2) * (a[1] - b[1])) / d
    uy = ((a[0] ** 2 + a[1] ** 2) * (c[0] - b[0]) + (b[0] ** 2 + b[1] ** 2) * (a[0] - c[0]) +
          (c[0] ** 2 + c[1] ** 2) * (b[0] - a[0])) / d
    return (ux, uy), math.hypot(ux - a[0], uy - a[1])
def smallest_enclosing_circle(verts):
    n = len(verts)
    if n == 0:
        return (0.0, 0.0), 0.0
    if n == 1:
        return verts[0], 0.0
    best_c, best_r = verts[0], float("inf")
    def covers(c, r):
        return all(math.hypot(p[0] - c[0], p[1] - c[1]) <= r + 1e-9 for p in verts)
    for i in range(n):
        for j in range(i + 1, n):
            a, b = verts[i], verts[j]
            c = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            r = math.hypot(a[0] - b[0], a[1] - b[1]) / 2
            if r < best_r and covers(c, r):
                best_c, best_r = c, r
    for i in range(n):
        for j in range(i + 1, n):
            for k in range(j + 1, n):
                reading = _circle_from_three(verts[i], verts[j], verts[k])
                if reading is None:
                    continue
                c, r = reading
                if r < best_r and covers(c, r):
                    best_c, best_r = c, r
    return best_c, max(best_r, 0.0) + Settings.EPS_MARGIN
def diameter_circle_cover(verts):
    D, A, B = polygon_diameter(verts)
    if A is None:
        return True, 0.0
    M = ((A[0] + B[0]) / 2, (A[1] + B[1]) / 2)
    worst = max(math.hypot(v[0] - M[0], v[1] - M[1]) for v in verts)
    return worst <= D / 2 + 1e-9, (worst / (D / 2) if D > 0 else 1.0)
def reach_limit(alpha_deg):
    a = alpha_deg * DEG
    ca, sa = math.cos(a), math.sin(a)
    return min(50 * ca + math.sqrt(max(0.0, 1e6 - 2500 * sa * sa)), 2000 * ca)
def _bearing_basis(p, heading):
    e = (math.cos(heading * DEG), math.sin(heading * DEG))
    return e, (-e[1], e[0])
def _sited_point(p, heading, L, alpha_deg):
    u, v = _bearing_basis(p, heading)
    a = alpha_deg * DEG
    return (p[0] + L * (math.cos(a) * u[0] + math.sin(a) * v[0]),
            p[1] + L * (math.cos(a) * u[1] + math.sin(a) * v[1]))
def candidate_band(lead, p):
    out = []
    L = p.BAND_L_MIN
    while L <= p.BAND_L_MAX + 1e-9:
        a = p.BAND_A_MIN
        while a <= p.BAND_A_MAX + 1e-9:
            for s in (1.0, -1.0):
                if L <= reach_limit(s * a) + 1e-9:
                    out.append(_sited_point((lead[0], lead[1]), lead[2], L, s * a))
            a += p.BAND_A_STEP
        L += p.BAND_L_STEP
    return out
def worst_case_diameter(lead, x, p):
    nd = max(2, p.D1_NODES)
    u, _v = _bearing_basis((lead[0], lead[1]), lead[2])
    Dmax = 0.0
    for t in range(nd):
        srange = 50.0 + t * (1500.0 - 50.0) / (nd - 1)
        ghost = (lead[0] + srange * u[0], lead[1] + srange * u[1])
        b2 = math.degrees(math.atan2(ghost[1] - x[1], ghost[0] - x[0])) % 360.0
        for s1 in (-1, 1):
            for s2 in (-1, 1):
                P = _disc_polygon((0.0, 0.0), p.ARENA_R + p.EPS_MARGIN, p.INNER_SIDES)
                P = _trim_sector(P, (lead[0], lead[1]), lead[2] + s1 * p.BEARING_ERR,
                                 p.BEARING_ERR)
                if len(P) >= 3:
                    P = _trim_sector(P, (x[0], x[1]), b2 + s2 * p.BEARING_ERR, p.BEARING_ERR)
                if len(P) < 3:
                    continue
                D, _a, _b = polygon_diameter(P)
                if D > Dmax:
                    Dmax = D
    return Dmax
def diameter_estimate(lead, x, p):
    u, _v = _bearing_basis((lead[0], lead[1]), lead[2])
    worst = 0.0
    for srange in (50.0, 400.0, 800.0, 1100.0, 1500.0):
        ghost = (lead[0] + srange * u[0], lead[1] + srange * u[1])
        r1 = (ghost[0] - lead[0], ghost[1] - lead[1])
        r2 = (ghost[0] - x[0], ghost[1] - x[1])
        d1n = math.hypot(r1[0], r1[1])
        d2n = math.hypot(r2[0], r2[1])
        if d2n < 1e-9:
            continue
        sn = abs(r1[0] * r2[1] - r1[1] * r2[0]) / (d1n * d2n)
        worst = max(worst, 2 * (p.BEARING_ERR * DEG) * math.hypot(d1n, d2n) / max(sn, 0.02))
    return worst
def select_second_site(sights, here, region, centre, r_mec, rho_min, p):
    lead = sights[0]
    rlim = rho_min - 0.1
    pool = [here, centre]
    pool.extend(candidate_band(lead, p))
    sr = rlim - r_mec - p.EPS_MARGIN
    if sr > 0:
        delta = (here[0] - centre[0], here[1] - centre[1])
        dd = math.hypot(delta[0], delta[1])
        if dd > 0:
            pool.append((centre[0] + delta[0] * min(1.0, sr / dd), centre[1] + delta[1] * min(1.0, sr / dd)))
        for k in range(0, 360, 30):
            t = k * DEG
            pool.append((centre[0] + sr * math.cos(t), centre[1] + sr * math.sin(t)))
        for k in range(0, 360, 30):
            ray = (math.cos(k * DEG), math.sin(k * DEG))
            reach = rlim * 2
            for q in region:
                offset = (centre[0] - q[0], centre[1] - q[1])
                pr = offset[0] * ray[0] + offset[1] * ray[1]
                disc = pr * pr + rlim * rlim - offset[0] * offset[0] - offset[1] * offset[1]
                if disc < 0:
                    reach = 0.0
                    break
                reach = min(reach, -pr + math.sqrt(disc))
            reach = max(0.0, reach - p.EPS_MARGIN)
            pool.append((centre[0] + reach * ray[0], centre[1] + reach * ray[1]))
            pool.append((centre[0] + (reach / 2) * ray[0], centre[1] + (reach / 2) * ray[1]))
    options, cost = [], []
    for x in pool:
        if min(math.hypot(o[0] - x[0], o[1] - x[1]) for o in sights) < 20.0:
            continue
        if math.hypot(x[0], x[1]) > p.ARENA_R:
            continue
        far = max(math.hypot(q[0] - x[0], q[1] - x[1]) for q in region)
        onb = _within_band(x, lead, p)
        if far <= rlim or onb:
            options.append(x)
            cost.append(math.hypot(here[0] - x[0], here[1] - x[1])
                        + math.hypot(x[0] - centre[0], x[1] - centre[1]))
    if not options:
        return None
    lo = min(cost)
    tol = max(p.TIE_REL * lo, p.TIE_ABS)
    pool = [i for i in range(len(options)) if cost[i] <= lo + tol]
    if len(pool) > p.SHORTLIST:
        pool = sorted(pool, key=lambda i: cost[i])[:p.SHORTLIST]
    winner, q = None, None
    for i in pool:
        if p.TIE_MODE == "centre":
            key = (cost[i], 0.0, math.hypot(options[i][0] - centre[0], options[i][1] - centre[1]),
                   options[i][0], options[i][1])
        elif p.TIE_MODE == "coord":
            key = (cost[i], 0.0, 0.0, options[i][0], options[i][1])
        else:
            D = worst_case_diameter(lead, options[i], p)
            key = (cost[i] + p.DIAM_WEIGHT * D, D, cost[i], options[i][0], options[i][1])
        if winner is None or key < winner:
            winner, q = key, options[i]
    return q
def _within_band(x, lead, p):
    offset = (x[0] - lead[0], x[1] - lead[1])
    e, n = _bearing_basis((lead[0], lead[1]), lead[2])
    L = math.hypot(offset[0], offset[1])
    reach = abs(math.degrees(math.atan2(offset[0] * n[0] + offset[1] * n[1],
                                     offset[0] * e[0] + offset[1] * e[1])))
    return (p.BAND_A_MIN - 4 <= reach <= p.BAND_A_MAX + 4
            and p.BAND_L_MIN - 30 <= L <= p.BAND_L_MAX + 30
            and L <= reach_limit(reach) + 1.0)
def shrink_ratio(eps_deg):
    return math.sqrt(1.25 - math.cos(eps_deg * DEG))
def _optimal_tour(D, n):
    INF = float("inf")
    M = 1 << n
    C = [[INF] * n for _ in range(M)]
    PAR = [[-1] * n for _ in range(M)]
    for j in range(n):
        C[1 << j][j] = D[n][j]
    for mask in range(1, M):
        for last in range(n):
            if not (mask >> last) & 1:
                continue
            here = C[mask][last]
            if here == INF:
                continue
            rem = (M - 1) ^ mask
            for nxt in range(n):
                if not (rem >> nxt) & 1:
                    continue
                nm = mask | (1 << nxt)
                pool = here + D[last][nxt]
                if pool < C[nm][nxt] - 1e-9:
                    C[nm][nxt] = pool
                    PAR[nm][nxt] = last
    full = M - 1
    bc, last = INF, 0
    for j in range(n):
        c = C[full][j] + D[j][n + 1]
        if c < bc - 1e-9:
            bc, last = c, j
    route = [0] * n
    mask, k, here = full, n, last
    while here >= 0 and k >= 1:
        route[k - 1] = here + 1
        p = PAR[mask][here]
        mask -= 1 << here
        here = p
        k -= 1
    return route
def _tour_length(D, route, S, E):
    c = D[S][route[0] - 1]
    for i in range(len(route) - 1):
        c += D[route[i] - 1][route[i + 1] - 1]
    return c + D[route[-1] - 1][E]
def _two_opt(route, D, n):
    S, E = n, n + 1
    r = [x - 1 for x in route]
    for _ in range(60):
        bd, mv, bi, bj = -1e-9, 0, 0, 0
        for Li in range(1, n):
            before = S if Li == 1 else r[Li - 2]
            for R in range(Li + 1, n + 1):
                after = E if R == n else r[R]
                dl = (D[before][r[R - 1]] + D[r[Li - 1]][after]
                      - D[before][r[Li - 1]] - D[r[R - 1]][after])
                if dl < bd:
                    bd, mv, bi, bj = dl, 1, Li, R
        if mv == 0:
            break
        r[bi - 1:bj] = r[bi - 1:bj][::-1]
    return [x + 1 for x in r]
def plan_visits(start, labels, pts, bonus=None, lam=0.0):
    n = len(pts)
    if n == 0:
        return []
    if n == 1:
        return list(labels)
    if bonus is None:
        bonus = [0.0] * n
    node = list(pts) + [start, start]
    D = [[0.0] * (n + 2) for _ in range(n + 2)]
    for i in range(n + 2):
        for j in range(n + 2):
            if i >= n and j >= n:
                continue
            if i == n + 1 or j == n + 1:
                D[i][j] = 0.0
            else:
                D[i][j] = (math.hypot(node[i][0] - node[j][0], node[i][1] - node[j][1])
                           - (lam * bonus[j] if j < n else 0.0))
    if n <= 11:
        slot = _optimal_tour(D, n)
    else:
        order = sorted(range(1, n + 1), key=lambda j: D[n][j - 1])
        here = [order[0]]
        rest = [j for j in order if j != order[0]]
        while rest:
            k = min(rest, key=lambda j: D[here[-1] - 1][j - 1])
            here.append(k)
            rest.remove(k)
        slot = _two_opt(here, D, n)
    return [labels[i - 1] for i in slot]
class RadioChannel(object):
    __slots__ = ("sights", "neg", "cleared", "excluded", "sres", "clear_pos")
    def __init__(self):
        self.sights = []
        self.neg = []
        self.cleared = False
        self.excluded = False
        self.sres = [0] * 7
        self.clear_pos = None
class MissionPlanner(object):
    def __init__(self, link, params=None, verbose=False):
        self.link = link
        self.cfg = params or Settings()
        self.verbose = verbose
        self.radio_id = [RadioChannel() for _ in range(21)]
        self.sites_done = [False] * 7
        self.next_stop = None
        self.fault = ""
        self.leg_m = {}
        self.stage = "init"
        self.halve_steps = 0
        self.certified = 0
        self.second_sites = 0
        self.debug = False
        self.site_visits = 0
        self.skipped_sites = 0
        self.coverage_ruled_out = 0
        self.uncovered = [[True] * len(COVERAGE_SAMPLES) for _ in range(21)]
    def _log_leg(self, before):
        d = self.link.moves - before
        self.leg_m[self.stage] = self.leg_m.get(self.stage, 0.0) + d
    def _note_coverage(self, radio_id, spot):
        cv = self.uncovered[radio_id]
        lim = self.cfg.REACH_MIN
        for i, q in enumerate(COVERAGE_SAMPLES):
            if cv[i] and math.hypot(q[0] - spot[0], q[1] - spot[1]) <= lim:
                cv[i] = False
    def _fully_covered(self, radio_id):
        return not any(self.uncovered[radio_id])
    def _site_gain(self, slot, chans):
        px, py = self.cfg.SITES[slot]
        lim = self.cfg.REACH_MIN
        g = 0
        for radio_id in chans:
            cv = self.uncovered[radio_id]
            for i, q in enumerate(COVERAGE_SAMPLES):
                if cv[i] and math.hypot(q[0] - px, q[1] - py) <= lim:
                    g += 1
        return g
    def _next_target(self, labels, pts, undetected):
        here = self.link.pos
        gains = []
        for i in range(1, 7):
            gains.append(self._site_gain(i, undetected))
        gmax = max(gains) if gains else 0
        winner, bn = None, None
        for name, pt in zip(labels, pts):
            d = math.hypot(here[0] - pt[0], here[1] - pt[1])
            if name[0] == "C":
                util = self.cfg.TARGET_VALUE / (d + self.cfg.DIST_SMOOTH)
            else:
                slot = int(name[1:])
                g = self._site_gain(slot, undetected)
                util = (g / gmax if gmax > 0 else 0.0) / (d + self.cfg.DIST_SMOOTH)
            if winner is None or util > winner + 1e-15:
                winner, bn = util, name
        return bn
    def measure(self, radio_id, spot, station=None):
        if self.fault:
            return "", 0.0
        c = self.radio_id[radio_id]
        if c.cleared or c.excluded:
            self.fault = "channel %d already finished" % radio_id
            return "", 0.0
        mv0 = self.link.moves
        r = self.link.measure(spot[0], spot[1], radio_id)
        self._log_leg(mv0)
        if not r.get("accepted"):
            self.fault = "measure rejected"
            return "", 0.0
        reading = r.get("measure_result", "")
        heading = 0.0
        if station is not None:
            c.sres[station] = {"direction": 1, "near": 2}.get(reading, 3)
        if reading in ("direction", "near"):
            self.seen[radio_id] = True
        if reading == "no_signal" and not any(
                math.hypot(q[0] - spot[0], q[1] - spot[1]) < 1e-5 for q in c.neg):
            c.neg.append((spot[0], spot[1]))
        if reading == "no_signal":
            self._note_coverage(radio_id, spot)
        if reading == "direction":
            heading = r.get("svd_deg", 0.0)
            if not any(math.hypot(o[0] - spot[0], o[1] - spot[1]) < 1e-5 for o in c.sights):
                c.sights.append((spot[0], spot[1], heading))
        return reading, heading
    def clear(self, radio_id, spot):
        if self.fault:
            return False
        c = self.radio_id[radio_id]
        if c.cleared:
            self.fault = "channel %d already cleared" % radio_id
            return False
        if c.sights:
            P = uncertainty_region(c.sights, c.neg, self.cfg.REACH_MIN, self.cfg.REACH_MAX)
            if len(P) >= 3:
                waypoint = _pick_clear_site(P, (self.link.pos[0], self.link.pos[1]), spot, self.next_stop,
                                   self.cfg.CERT_RADIUS)
                if waypoint is not None:
                    spot = waypoint
        mv0 = self.link.moves
        r = self.link.clear(spot[0], spot[1], radio_id)
        self._log_leg(mv0)
        if not r.get("accepted"):
            self.fault = "clear rejected"
            return False
        ok = r.get("clear_result") == "success"
        if ok:
            c.cleared = True
            c.clear_pos = spot
            self.certified += 1
        else:
            self.fault = "clear failed inside a certified ball"
        return ok
    def ambiguity(self, radio_id):
        c = self.radio_id[radio_id]
        P = uncertainty_region(c.sights, c.neg, self.cfg.REACH_MIN, self.cfg.REACH_MAX)
        if len(P) < 3:
            return None, None, None
        centre, r_mec = smallest_enclosing_circle(P)
        return P, centre, r_mec
    def _target_anchor(self, radio_id):
        c = self.radio_id[radio_id]
        if not c.sights:
            return self.link.pos
        P, centre, r_mec = self.ambiguity(radio_id)
        if P is None:
            return (c.sights[-1][0], c.sights[-1][1])
        if len(c.sights) == 1 and self.cfg.ROUTE_TARGET == "centroid":
            A = wx = wy = 0.0
            for k in range(len(P)):
                a, b = P[k], P[(k + 1) % len(P)]
                crs = a[0] * b[1] - b[0] * a[1]
                A += crs
                wx += (a[0] + b[0]) * crs
                wy += (a[1] + b[1]) * crs
            if abs(A) > 1e-8:
                return (wx / (3 * A), wy / (3 * A))
        return centre
    def sweep_site(self, slot):
        self.stage = "scan"
        self.site_visits += 1
        order = [self.link.channel] + [k for k in range(1, 21) if k != self.link.channel]
        for radio_id in order:
            if self.fault:
                return
            c = self.radio_id[radio_id]
            if c.cleared or c.excluded or len(c.sights) >= 2:
                continue
            reading, _b = self.measure(radio_id, self.cfg.SITES[slot], slot)
            if self.fault:
                return
            if reading == "near":
                self.clear(radio_id, self.link.pos)
            self.refresh_ruled_out()
    def refresh_ruled_out(self):
        found = sum(1 for k in range(1, 21) if self.seen[k])
        for radio_id in range(1, 21):
            c = self.radio_id[radio_id]
            if c.cleared or c.excluded or self.seen[radio_id]:
                continue
            if found >= self.cfg.SRC_MAX:
                c.excluded = True
            elif all(v == 3 for v in c.sres):
                c.excluded = True
            elif self._fully_covered(radio_id):
                c.excluded = True
                self.coverage_ruled_out += 1
    def handle_target(self, radio_id):
        c = self.radio_id[radio_id]
        if not c.sights:
            self.fault = "target without bearing"
            return
        P, centre, r_mec = self.ambiguity(radio_id)
        if P is None:
            self.reacquire(radio_id)
            return
        here = self.link.pos
        if math.hypot(here[0] - centre[0], here[1] - centre[1]) + r_mec <= self.cfg.CERT_RADIUS:
            self.clear(radio_id, here)
            return
        if r_mec <= self.cfg.CERT_RADIUS:
            self.clear(radio_id, centre)
            return
        if len(c.sights) == 1:
            x = select_second_site(c.sights, here, P, centre, r_mec, self.cfg.REACH_MIN, self.cfg)
            if x is None:
                self.reacquire(radio_id)
                return
            self.second_sites += 1
            if self.debug:
                print("    radio_id%02d 2nd point: here(%.0f,%.0f) -> (%.0f,%.0f)  d=%.0f  "
                      "centre(%.0f,%.0f) r_mec=%.0f  |x-centre|=%.0f"
                      % (radio_id, here[0], here[1], x[0], x[1],
                         math.hypot(here[0] - x[0], here[1] - x[1]),
                         centre[0], centre[1], r_mec,
                         math.hypot(x[0] - centre[0], x[1] - centre[1])))
            self.stage = "second_pt"
            reading, _b = self.measure(radio_id, x)
            if self.fault:
                return
            if reading == "near":
                self.clear(radio_id, self.link.pos)
                return
            if reading == "no_signal":
                self.reacquire(radio_id)
                return
            P, centre, r_mec = self.ambiguity(radio_id)
            if P is None:
                self.reacquire(radio_id)
                return
        self.close_in(radio_id, P, centre, r_mec)
    def close_in(self, radio_id, P, centre, r_mec):
        here = self.link.pos
        if self.cfg.ANCHOR_RULE == "ours":
            stand = _anchor_from_enclosing_circle(P, centre, r_mec, here, self.cfg, self.radio_id[radio_id].sights[-1])
        else:
            stand = _choose_anchor(P, centre, r_mec, here, self.cfg)
        bnd = max(math.hypot(q[0] - stand[0], q[1] - stand[1]) for q in P) + self.cfg.EPS_MARGIN
        self.stage = "anchor"
        reading, heading = self.measure(radio_id, stand)
        if self.fault:
            return
        if reading == "near":
            self.clear(radio_id, self.link.pos)
            return
        if reading == "direction":
            if self.attempt_clear(radio_id):
                return
            self.step_in(radio_id, stand, heading, bnd)
        else:
            self.reacquire(radio_id)
    def attempt_clear(self, radio_id):
        P, centre, r_mec = self.ambiguity(radio_id)
        if P is None:
            return False
        here = self.link.pos
        if math.hypot(here[0] - centre[0], here[1] - centre[1]) + r_mec <= self.cfg.CERT_RADIUS:
            return self.clear(radio_id, here)
        if r_mec <= self.cfg.CERT_RADIUS:
            return self.clear(radio_id, centre)
        return False
    def step_in(self, radio_id, spot, heading, extent):
        self.stage = "halve"
        for step in range(self.cfg.HALVE_LIMIT + 1):
            if self.fault:
                return
            P, centre, _cr = self.ambiguity(radio_id)
            if P is not None:
                gb = max(math.hypot(q[0] - spot[0], q[1] - spot[1]) for q in P) + self.cfg.EPS_MARGIN
                if gb < extent:
                    extent = gb
            if extent <= self.cfg.CERT_RADIUS:
                self.clear(radio_id, spot)
                return
            if step == self.cfg.HALVE_LIMIT:
                self.fault = "halving budget exhausted"
                return
            if self.cfg.HALVE_RULE == "ours" and centre is not None:
                dv = (centre[0] - spot[0], centre[1] - spot[1])
                dl = math.hypot(dv[0], dv[1])
                step_len = min(extent / 2, dl)
                if dl > 1e-9:
                    waypoint = (spot[0] + step_len * dv[0] / dl, spot[1] + step_len * dv[1] / dl)
                else:
                    waypoint = spot
            else:
                waypoint = (spot[0] + (extent / 2) * math.cos(heading * DEG),
                       spot[1] + (extent / 2) * math.sin(heading * DEG))
            nb = shrink_ratio(self.cfg.BEARING_ERR) * extent + self.cfg.EPS_MARGIN
            if nb <= self.cfg.CERT_RADIUS:
                self.clear(radio_id, waypoint)
                return
            self.halve_steps += 1
            reading, brg2 = self.measure(radio_id, waypoint)
            if self.fault:
                return
            if reading == "near":
                self.clear(radio_id, self.link.pos)
                return
            if reading != "direction":
                self.reacquire(radio_id)
                return
            if self.attempt_clear(radio_id):
                return
            spot, heading, extent = waypoint, brg2, nb
    def reacquire(self, radio_id):
        self.stage = "recover"
        c = self.radio_id[radio_id]
        if not c.sights:
            self.fault = "nothing to recover from"
            return
        anchor = (c.sights[-1][0], c.sights[-1][1])
        reading, heading = self.measure(radio_id, anchor)
        if self.fault:
            return
        if reading == "near":
            self.clear(radio_id, self.link.pos)
        elif reading == "direction":
            self.step_in(radio_id, anchor, heading, self.cfg.REACH_MAX)
        else:
            self.fault = "recovery observation returned no signal"
    def en_route_sensing(self):
        self.stage = "opportunistic"
        here = self.link.pos
        order = [self.link.channel] + [k for k in range(1, 21) if k != self.link.channel]
        for radio_id in order:
            if self.fault:
                return
            c = self.radio_id[radio_id]
            if c.cleared or c.excluded or len(c.sights) != 1:
                continue
            if any(math.hypot(o[0] - here[0], o[1] - here[1]) < 150 for o in c.sights):
                continue
            if any(math.hypot(q[0] - here[0], q[1] - here[1]) <= 1e-5 for q in c.neg):
                continue
            ctr = self._target_anchor(radio_id)
            if math.hypot(here[0] - ctr[0], here[1] - ctr[1]) >= self.cfg.DETOUR_RADIUS:
                continue
            reading, _b = self.measure(radio_id, here)
            if self.fault:
                return
            if reading == "near":
                self.clear(radio_id, here)
            self.refresh_ruled_out()
    def execute(self):
        self.seen = [False] * 21
        self.sweep_site(0)
        self.sites_done[0] = True
        guard = 0
        while not self.fault:
            guard += 1
            if guard > 400:
                self.fault = "main loop overflow"
                break
            self.refresh_ruled_out()
            if not any(not self.radio_id[c].cleared and not self.radio_id[c].excluded
                       and not self.seen[c] for c in range(1, 21)):
                self.sites_done = [True] * 7
            labels, pts = [], []
            undetected = [radio_id for radio_id in range(1, 21)
                          if not self.seen[radio_id] and not self.radio_id[radio_id].cleared
                          and not self.radio_id[radio_id].excluded]
            for i in range(1, 7):
                if not self.sites_done[i] and self._site_gain(i, undetected) > 0:
                    labels.append("S%d" % i)
                    pts.append(self.cfg.SITES[i])
                elif not self.sites_done[i]:
                    self.sites_done[i] = True
                    self.skipped_sites += 1
            for radio_id in range(1, 21):
                if self.seen[radio_id] and not self.radio_id[radio_id].cleared:
                    labels.append("C%d" % radio_id)
                    pts.append(self._target_anchor(radio_id))
            if not labels:
                break
            if self.cfg.TOUR_RULE == "ours":
                sel = self._next_target(labels, pts, undetected)
                self.next_stop = None
            else:
                bonus, lam = None, 0.0
                if self.cfg.TOUR_RULE == "tsp_w":
                    bonus = []
                    gmax = max([self._site_gain(i, undetected) for i in range(1, 7)] + [0])
                    for name in labels:
                        if name[0] == "C":
                            bonus.append(self.cfg.TARGET_VALUE)
                        else:
                            g = self._site_gain(int(name[1:]), undetected)
                            bonus.append(g / gmax if gmax > 0 else 0.0)
                    lam = self.cfg.VALUE_DISCOUNT
                route = plan_visits(self.link.pos, labels, pts, bonus, lam)
                self.next_stop = pts[labels.index(route[1])] if len(route) > 1 else None
                sel = route[0]
            if sel[0] == "S":
                slot = int(sel[1:])
                self.sweep_site(slot)
                self.sites_done[slot] = True
            else:
                self.handle_target(int(sel[1:]))
                if not self.fault:
                    self.en_route_sensing()
        return self
    def report(self):
        cleared = sum(1 for radio_id in range(1, 21) if self.radio_id[radio_id].cleared)
        found = sum(1 for radio_id in range(1, 21) if self.seen[radio_id])
        missing = sum(1 for radio_id in range(1, 21)
                      if not self.radio_id[radio_id].cleared and not self.radio_id[radio_id].excluded)
        return dict(cleared=cleared, found=found, missing=missing,
                    halve=self.halve_steps, certified=self.certified, second=self.second_sites,
                    station=self.site_visits, skip=self.skipped_sites,
                    cover=self.coverage_ruled_out,
                    complete=(missing == 0 and self.cfg.SRC_MIN <= cleared <= self.cfg.SRC_MAX),
                    err=self.fault)
def _projected_walk(P, anchor, extent, hyp, err, here, p):
    T = math.hypot(here[0] - anchor[0], here[1] - anchor[1])
    for _ in range(12):
        T += 25.0
        d = (hyp[0] - anchor[0], hyp[1] - anchor[1])
        if math.hypot(d[0], d[1]) <= 5:
            return T + 25.0
        heading = (math.degrees(math.atan2(d[1], d[0])) + err) % 360.0
        Q = _trim_sector(list(P), anchor, heading, p.BEARING_ERR)
        if len(Q) < 3:
            return T + 2 * extent + 100.0
        centre, r_mec = smallest_enclosing_circle(Q)
        if math.hypot(anchor[0] - centre[0], anchor[1] - centre[1]) + r_mec <= p.CERT_RADIUS:
            return T + 25.0
        if r_mec <= p.CERT_RADIUS:
            return T + math.hypot(anchor[0] - centre[0], anchor[1] - centre[1]) + 25.0
        nb = shrink_ratio(p.BEARING_ERR) * extent + p.EPS_MARGIN
        waypoint = (anchor[0] + (extent / 2) * math.cos(heading * DEG),
               anchor[1] + (extent / 2) * math.sin(heading * DEG))
        T += math.hypot(anchor[0] - waypoint[0], anchor[1] - waypoint[1])
        if nb <= p.CERT_RADIUS:
            return T + 25.0
        anchor, extent = waypoint, nb
    return T + 2 * extent + 100.0
def _choose_anchor(P, centre, r_mec, here, p):
    bnd = max(math.hypot(q[0] - centre[0], q[1] - centre[1]) for q in P) + p.EPS_MARGIN
    stand = centre
    if len(P) < 2 or r_mec < 35:
        return stand
    dm, Lp, Rp = 0.0, P[0], P[0]
    for i in range(len(P)):
        for j in range(i + 1, len(P)):
            d = math.hypot(P[i][0] - P[j][0], P[i][1] - P[j][1])
            if d > dm:
                dm, Lp, Rp = d, P[i], P[j]
    if dm < 1e-5:
        return stand
    along = ((Rp[0] - Lp[0]) / dm, (Rp[1] - Lp[1]) / dm)
    acr = (-along[1], along[0])
    prj = [q[0] * acr[0] + q[1] * acr[1] for q in P]
    w = max(prj) - min(prj)
    if dm < 3 * max(w, 1e-5):
        return stand
    hyp = [(Lp[0] + t * (Rp[0] - Lp[0]), Lp[1] + t * (Rp[1] - Lp[1]))
           for t in (0.05, 0.2, 0.35, 0.5, 0.65, 0.8, 0.95)]
    pool = [centre]
    for delta in (20, 40, 80):
        pool.append((centre[0] + delta * acr[0], centre[1] + delta * acr[1]))
        pool.append((centre[0] - delta * acr[0], centre[1] - delta * acr[1]))
    tw = 1.0 if (here[0] - centre[0]) * along[0] + (here[1] - centre[1]) * along[1] >= 0 else -1.0
    ec = (centre[0] + tw * r_mec * 0.5 * along[0], centre[1] + tw * r_mec * 0.5 * along[1])
    for delta in (20, 40, 80):
        pool.append((ec[0] + delta * acr[0], ec[1] + delta * acr[1]))
        pool.append((ec[0] - delta * acr[0], ec[1] - delta * acr[1]))
    winner, stand = None, centre
    for x in pool:
        b = max(math.hypot(q[0] - x[0], q[1] - x[1]) for q in P) + p.EPS_MARGIN
        if b >= p.REACH_MIN - 0.1:
            continue
        out = [_projected_walk(P, x, b, h, e, here, p)
               for h in hyp for e in (-0.99, 0.0, 0.99)]
        key = (0.8 * sum(out) / len(out) + 0.2 * max(out),
               math.hypot(here[0] - x[0], here[1] - x[1]), x[0], x[1])
        if winner is None or key < winner:
            winner, stand = key, x
    return stand
def _anchor_from_enclosing_circle(P, centre, r_mec, here, p, last_obs):
    d = (centre[0] - here[0], centre[1] - here[1])
    L = math.hypot(d[0], d[1])
    if L < 1e-9:
        return centre
    u = (d[0] / L, d[1] / L)
    n = (-u[1], u[0])
    points = []
    for t in (0.2, 0.4, 0.6, 0.8, 1.0):
        base = (here[0] + t * L * u[0], here[1] + t * L * u[1])
        points.append(base)
        for delta in (p.ANCHOR_SIDE, -p.ANCHOR_SIDE):
            points.append((base[0] + delta * n[0], base[1] + delta * n[1]))
    winner, stand = None, centre
    for x in points:
        if max(math.hypot(q[0] - x[0], q[1] - x[1]) for q in P) > p.REACH_MIN - 0.1:
            continue
        D = 0.0
        for srange in (50.0, 400.0, 800.0, 1100.0, 1500.0):
            ghost = (last_obs[0] + srange * math.cos(last_obs[2] * DEG),
                 last_obs[1] + srange * math.sin(last_obs[2] * DEG))
            r1 = (ghost[0] - last_obs[0], ghost[1] - last_obs[1])
            r2 = (ghost[0] - x[0], ghost[1] - x[1])
            d1n = math.hypot(r1[0], r1[1])
            d2n = math.hypot(r2[0], r2[1])
            if d2n < 1e-9:
                continue
            sn = abs(r1[0] * r2[1] - r1[1] * r2[0]) / (d1n * d2n)
            D = max(D, 2 * (p.BEARING_ERR * DEG) * math.hypot(d1n, d2n) / max(sn, 0.02))
        score = (math.hypot(here[0] - x[0], here[1] - x[1])
                 + p.ANCHOR_DIAM * D
                 + math.hypot(x[0] - centre[0], x[1] - centre[1]) * p.ANCHOR_CENTRE)
        if winner is None or score < winner:
            winner, stand = score, x
    return stand
def _pick_clear_site(P, here, fb, fol, R):
    if max(math.hypot(q[0] - here[0], q[1] - here[1]) for q in P) <= R:
        return here
    cands = [fb]
    if fol:
        cands.append(fol)
    centre, r_mec = smallest_enclosing_circle(P)
    cands.append(centre)
    rad = R - 1e-4
    for q in P:
        for dd in (here, fol):
            if not dd:
                continue
            delta = (dd[0] - q[0], dd[1] - q[1])
            l = math.hypot(delta[0], delta[1])
            if l > 1e-9:
                cands.append((q[0] + delta[0] * (rad / l), q[1] + delta[1] * (rad / l)))
    for a in range(0, 360, 15):
        t = a * DEG
        reach = 2 * rad
        ok = True
        for q in P:
            offset = (centre[0] - q[0], centre[1] - q[1])
            pr = offset[0] * math.cos(t) + offset[1] * math.sin(t)
            disc = pr * pr + rad * rad - offset[0] * offset[0] - offset[1] * offset[1]
            if disc < 0:
                ok = False
                break
            reach = min(reach, -pr + math.sqrt(disc))
        if ok and reach > 0:
            cands.append((centre[0] + max(0.0, reach - 1e-5) * math.cos(t),
                          centre[1] + max(0.0, reach - 1e-5) * math.sin(t)))
    winner, pick = None, None
    for x in cands:
        if max(math.hypot(q[0] - x[0], q[1] - x[1]) for q in P) > R:
            continue
        inn = math.hypot(here[0] - x[0], here[1] - x[1])
        out = math.hypot(x[0] - fol[0], x[1] - fol[1]) if fol else 0.0
        key = (inn + out, inn, x[0], x[1])
        if winner is None or key < winner:
            winner, pick = key, x
    return pick
class SimLink(object):
    def __init__(self, host="http://127.0.0.1:2026", robot_id="", tag="p3"):
        self.host = host.rstrip("/")
        self.robot = robot_id
        self.tag = tag
        self.seq = 0
        self.pos = (0.0, 0.0)
        self.channel = 1
        self.vt = 0.0
        self.moves = 0.0
        self.n_measure = 0
        self.n_clear = 0
    def _post(self, path, fields):
        self.seq += 1
        payload = {"arena_id": "default", "robot_id": self.robot,
                   "request_id": "%s-%d" % (self.tag, self.seq)}
        payload.update(fields)
        req = urllib.request.Request(
            self.host + path, data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as rsp:
            return json.loads(rsp.read().decode("utf-8"))
    def _travel(self, x, y):
        self.moves += math.hypot(x - self.pos[0], y - self.pos[1])
        self.pos = (x, y)
    def enter(self):
        r = self._post("/enter", {})
        self.vt = r.get("virtual_time_s", 0.0)
        return r
    def exit(self):
        return self._post("/exit", {})
    def measure(self, x, y, radio_id):
        self._travel(x, y)
        self.channel = radio_id
        self.n_measure += 1
        r = self._post("/measure", {"position": {"x": x, "y": y}, "channel": radio_id})
        self.vt = r.get("virtual_time_s", self.vt)
        return r
    def clear(self, x, y, radio_id):
        self._travel(x, y)
        self.n_clear += 1
        r = self._post("/clear", {"position": {"x": x, "y": y}, "channel": radio_id})
        self.vt = r.get("virtual_time_s", self.vt)
        return r
def probe_endpoint(port=2026, timeout=3.0):
    try:
        s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
    except Exception:
        return False
    try:
        s.sendall(b"GET /enter HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
        s.settimeout(timeout)
        return s.recv(64).startswith(b"HTTP/")
    except Exception:
        return False
    finally:
        try:
            s.close()
        except Exception:
            pass
C_ARENA   = "#222222"
C_DISH_FC = "#d9ece7"
C_DISH_EC = "#9fc7bd"
C_SITE    = "#1d3557"
C_MEAS_E  = "#3a0ca3"
C_CLEAR   = "#d00000"
C_CLEAR_F = "#f7c6c7"
C_CERT    = "#0f766e"
C_START   = "#ff9e00"
C_SRC     = "#6c757d"
TRACK_CMAP = ["#240046", "#7b2cbf", "#e63946", "#ffb703"]
class PathRecorder(object):
    def __init__(self, link):
        object.__setattr__(self, "_link", link)
        object.__setattr__(self, "track", [])
    def __getattr__(self, name):
        return getattr(object.__getattribute__(self, "_link"), name)
    def __setattr__(self, name, value):
        if name in ("_link", "track"):
            object.__setattr__(self, name, value)
        else:
            setattr(object.__getattribute__(self, "_link"), name, value)
    def measure(self, x, y, radio_id):
        r = self._link.measure(x, y, radio_id)
        self.track.append((x, y, "measure", radio_id,
                           getattr(self._link, "vt", 0.0)))
        return r
    def clear(self, x, y, radio_id):
        r = self._link.clear(x, y, radio_id)
        self.track.append((x, y, "clear", radio_id,
                           getattr(self._link, "vt", 0.0)))
        return r
def _true_sources(link):
    out = []
    raw = getattr(link, "sources", None)
    if isinstance(raw, dict):
        items = raw.items()
    elif isinstance(raw, (list, tuple)):
        items = enumerate(raw)
    else:
        return out
    for ch, v in items:
        pos = v.get("pos") if isinstance(v, dict) else v
        try:
            out.append((ch, float(pos[0]), float(pos[1])))
        except Exception:
            continue
    return out
def _make_cmap(colors):
    from matplotlib.colors import LinearSegmentedColormap
    return LinearSegmentedColormap.from_list("track_time", colors)
def plot_clearing_path(rec, planner, img_path, n_found=0):
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    from matplotlib.lines import Line2D
    plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei"]
    plt.rcParams["axes.unicode_minus"] = False
    track = rec.track
    vt_end = track[-1][4] if track else 0.0
    n_clear = sum(1 for t in track if t[2] == "clear")
    per_src = vt_end / n_clear if n_clear else 0.0
    real_srcs = _true_sources(rec._link)
    fig, ax = plt.subplots(figsize=(11.0, 9.8))
    ax.set_aspect("equal")
    arena = plt.Circle((0, 0), Settings.ARENA_R, fill=False,
                       ec="#5b6770", lw=1.6, ls="-", zorder=2)
    ax.add_patch(arena)
    for k, (sx, sy) in enumerate(Settings.SITES):
        if k == 0:
            fc0, ec0 = "#fde3c8", "#d99a5b"
        else:
            fc0, ec0 = "#e7ddf3", "#9b7fc4"
        dish = plt.Circle((sx, sy), Settings.REACH_MIN, fc=fc0,
                          ec=ec0, lw=0.9, alpha=0.5, zorder=1)
        ax.add_patch(dish)
        dish.set_clip_path(arena)
    for ch, sx, sy in real_srcs:
        ax.plot(sx, sy, marker="v", color="#8a8f98", ms=7, zorder=4)
        ax.annotate(str(ch), (sx, sy), textcoords="offset points",
                    xytext=(4, -2), fontsize=8, color="#8a8f98")
    pts = [(0.0, 0.0, 0.0)]
    for x, y, _act, _ch, vt in track:
        qx, qy, _ = pts[-1]
        if abs(x - qx) > 1e-9 or abs(y - qy) > 1e-9:
            pts.append((x, y, vt))
    PX = np.array([p[0] for p in pts])
    PY = np.array([p[1] for p in pts])
    PT = np.array([p[2] for p in pts])
    if len(pts) >= 2:
        segs = [((PX[i], PY[i]), (PX[i + 1], PY[i + 1]))
                for i in range(len(pts) - 1)]
        lc = LineCollection(segs, cmap=_make_cmap(TRACK_CMAP),
                            array=PT[1:], lw=2.2, zorder=3)
        ax.add_collection(lc)
    mpts = [(t[0], t[1]) for t in track if t[2] == "measure"]
    if mpts:
        ax.scatter([q[0] for q in mpts], [q[1] for q in mpts],
                   marker="+", s=55, color="#5a189a",
                   linewidths=1.1, zorder=5)
    for ch in range(1, 21):
        c = planner.radio_id[ch]
        if c.cleared or not c.sights:
            continue
        P, centre, r_mec = planner.ambiguity(ch)
        if P is not None and centre is not None:
            ax.add_patch(plt.Circle(centre, max(r_mec, 1.0), fill=False,
                                    ls=(0, (2, 3)), ec="#2a6f5d",
                                    lw=1.2, zorder=4))
    for x, y, act, ch, _vt in track:
        if act != "clear":
            continue
        ax.add_patch(plt.Circle((x, y), Settings.CLEAR_RADIUS, fc="#f9d3d3",
                                ec="#c94545", lw=0.8, alpha=0.5, zorder=4))
        ax.plot(x, y, marker="D", color="#c1121f", ms=11, zorder=6)
        ax.annotate(str(ch), (x, y), textcoords="offset points",
                    xytext=(7, 5), fontsize=10, color="#8c1212")
    for i, (sx, sy) in enumerate(Settings.SITES):
        ax.plot(sx, sy, marker="s", ms=10, mfc="white",
                mec="#1d3557", mew=1.7, zorder=6)
        if i > 0:
            ax.annotate("S%d" % i, (sx, sy), textcoords="offset points",
                        xytext=(7, 6), fontsize=9.5, color="#1d3557")
    ax.plot(0, 0, marker="o", ms=13, mfc="white", mec="#111111",
            mew=2.0, zorder=7)
    ax.annotate("起点", (0, 0), textcoords="offset points",
                xytext=(10, 4), fontsize=11, color="#111111")
    ax.plot([1150, 1650], [1845, 1845],
            color="#444444", lw=4, solid_capstyle="butt", zorder=7)
    ax.text(1400, 1895, "500 m", ha="center", fontsize=10.5,
            color="#444444")
    ax.set_xlim(-2000, 2000)
    ax.set_ylim(-2000, 2000)
    ax.set_xticks(range(-1800, 1801, 1200))
    ax.set_yticks(range(-1800, 1801, 1200))
    ax.set_xlabel("x / m", fontsize=12)
    ax.set_ylabel("y / m", fontsize=12)
    ax.grid(True, ls=":", lw=0.7, alpha=0.35)
    ax.set_axisbelow(True)
    ax.set_title("问题三正式测试轨迹与源清除分布图",
                 fontsize=15, pad=10, loc="left")
    ax.set_title("平均清除用时 %.1f s/源" % per_src,
                 fontsize=12, color="#444444", pad=12, loc="right")
    legend_items = [
        Line2D([0], [0], color="#5b6770", lw=1.6, ls="-",
               label="场地边界（$R_0$=1800 m）"),
        Line2D([0], [0], marker="o", color="#d99a5b", mfc="#fde3c8",
               mec="#d99a5b", ms=13, lw=1.0, alpha=0.85,
               label="中心站接收盘（$p_{\\min}$=1000 m）"),
        Line2D([0], [0], marker="o", color="#9b7fc4", mfc="#e7ddf3",
               mec="#9b7fc4", ms=13, lw=1.0, alpha=0.85,
               label="环站接收盘（$p_{\\min}$=1000 m）"),
        Line2D([0], [0], marker="s", color="none", mfc="white",
               mec="#1d3557", mew=1.7, ms=10, label="基础检测站"),
        Line2D([0], [0], color="#a8306f", lw=2.4,
               label="行走轨迹（时间 紫$\\rightarrow$红$\\rightarrow$橙）"),
        Line2D([0], [0], marker="+", color="#5a189a", ms=11,
               mew=1.3, lw=0, label="测向点"),
        Line2D([0], [0], marker="D", color="none", mfc="#c1121f",
               mec="#c1121f", ms=10, label="清除点（含 20 m 清除范围）"),
        Line2D([0], [0], color="#2a6f5d", lw=1.4, ls=(0, (2, 3)),
               label="未清除频道不确定区域"),
        Line2D([0], [0], marker="o", color="none", mfc="white",
               mec="#111111", mew=2.0, ms=11, label="起点"),
    ]
    if real_srcs:
        legend_items.append(
            Line2D([0], [0], marker="v", color="none", mfc="#8a8f98",
                   mec="#8a8f98", ms=8, label="真实源位置（离线仿真）"))
    ax.legend(handles=legend_items, loc="upper center",
              bbox_to_anchor=(0.5, -0.055), ncol=3, fontsize=10,
              frameon=False, columnspacing=1.4, handletextpad=0.5)
    fig.tight_layout()
    fig.savefig(img_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return per_src
def save_run_outputs(rec, planner, out_dir, tag, mode_name="在线对战"):
    os.makedirs(out_dir, exist_ok=True)
    link = rec._link
    rpt = planner.report()
    vt_end = getattr(link, "vt", 0.0)
    n_clear = rpt.get("cleared", 0)
    per_src = vt_end / n_clear if n_clear else 0.0
    n_excluded = sum(1 for c in planner.radio_id if c.excluded)
    txt_path = os.path.join(out_dir, "result_%s.txt" % tag)
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("问题三机器狗求解结果（%s，%s）\n" % (tag, mode_name))
        f.write("故障信息：%r\n" % planner.fault)
        f.write("清除频道：%d 个   排除频道：%d 个\n" % (n_clear, n_excluded))
        f.write("虚拟时间：%.1f s\n" % vt_end)
        f.write("平均用时：%.1f s/源\n" % per_src)
        f.write("总里程：%.0f m\n" % getattr(link, "moves", 0.0))
        f.write("测量次数：%d\n" % getattr(link, "n_measure", 0))
        f.write("清除次数：%d\n" % getattr(link, "n_clear", 0))
        f.write("汇总：%r\n" % (rpt,))
        f.write("行程分解：\n")
        for k, v in sorted(planner.leg_m.items(), key=lambda kv: -kv[1]):
            f.write("   %-14s %8.0f m\n" % (k, v))
    img_path = os.path.join(out_dir, "path_%s.jpg" % tag)
    plot_clearing_path(rec, planner, img_path, n_found=rpt.get("found", 0))
    print("平均用时 %.1f s/源（清除 %d 个，虚拟时间 %.1f s）"
          % (per_src, n_clear, vt_end))
    print("结果文本已保存：%s" % txt_path)
    print("清扫路径图已保存：%s" % img_path)
    return txt_path, img_path
def save_batch_outputs(rows, recs, out_dir, tag):
    import statistics
    os.makedirs(out_dir, exist_ok=True)
    txt_path = os.path.join(out_dir, "result_%s.txt" % tag)
    vt = [r["virtual_time_s"] for r in rows]
    per_src_all = [r["virtual_time_s"] / max(r["cleared"], 1) for r in rows]
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("问题三求解器离线批量结果（%d 局，%s）\n" % (len(rows), tag))
        for r in rows:
            f.write("seed=%d  n=%2d  清除=%2d  排除=%2d  漏源=%2d  虚拟时间=%7.1f s"
                    "  平均用时=%6.1f s/源  里程=%6.0f m  测量=%3d %s\n"
                    % (r["seed"], r["total_sources"], r["cleared"],
                       r.get("excluded", 0), r["missed"],
                       r["virtual_time_s"],
                       r["virtual_time_s"] / max(r["cleared"], 1),
                       r["travel_m"], r["measures"], r.get("err") or ""))
        f.write("\n平均虚拟时间 %.1f s   中位数 %.1f s   标准差 %.1f s\n"
                % (statistics.mean(vt), statistics.median(vt),
                   statistics.pstdev(vt)))
        f.write("平均用时 %.1f s/源（各局用时平均）   最优局 %.1f s/源   "
                "最差局 %.1f s/源\n"
                % (statistics.mean(per_src_all), min(per_src_all),
                   max(per_src_all)))
        f.write("平均漏源 %.2f   有漏源 %d/%d\n"
                % (statistics.mean([r["missed"] for r in rows]),
                   sum(1 for r in rows if r["missed"] > 0), len(rows)))
        f.write("平均里程 %.0f m   平均测量 %.1f 次\n"
                % (statistics.mean([r["travel_m"] for r in rows]),
                   statistics.mean([r["measures"] for r in rows])))
    for r, rec in zip(rows, recs):
        img_path = os.path.join(out_dir, "path_seed%d.jpg" % r["seed"])
        plot_clearing_path(rec, rec._planner, img_path,
                           n_found=r.get("found", 0))
    print("平均用时 %.1f s/源（最优 %.1f，最差 %.1f）"
          % (statistics.mean(per_src_all), min(per_src_all),
             max(per_src_all)))
    print("批量结果文本已保存：%s" % txt_path)
    print("各局清扫路径图已保存至目录：%s（path_seed*.jpg）" % out_dir)
    return txt_path
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--robot-id", default="")
    ap.add_argument("--host", default="http://127.0.0.1:2026")
    ap.add_argument("--wait-min", type=float, default=20.0)
    ap.add_argument("--no-wait", action="store_true")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--start", type=int, default=2000)
    ap.add_argument("--q2-weight", type=float, default=0.0)
    ap.add_argument("--q2-eps", type=float, default=0.0)
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--tie", default="dmax")
    ap.add_argument("--route-node", default="centroid")
    ap.add_argument("--anchor", default="ported")
    ap.add_argument("--anchor-dw", type=float, default=None)
    ap.add_argument("--anchor-tocc", type=float, default=None)
    ap.add_argument("--halve", default="ours")
    ap.add_argument("--route", default="tsp_w")
    ap.add_argument("--w-target", type=float, default=None)
    ap.add_argument("--d0", type=float, default=None)
    ap.add_argument("--lam", type=float, default=None)
    args = ap.parse_args()
    p = Settings()
    p.DIAM_WEIGHT = args.q2_weight
    p.TIE_REL = args.q2_eps
    p.TIE_MODE = args.tie
    p.ROUTE_TARGET = args.route_node
    p.ANCHOR_RULE = args.anchor
    if args.anchor_dw is not None:
        p.ANCHOR_DIAM = args.anchor_dw
    if args.anchor_tocc is not None:
        p.ANCHOR_CENTRE = args.anchor_tocc
    p.HALVE_RULE = args.halve
    p.TOUR_RULE = args.route
    if args.w_target is not None:
        p.TARGET_VALUE = args.w_target
    if args.d0 is not None:
        p.DIST_SMOOTH = args.d0
    if args.lam is not None:
        p.VALUE_DISCOUNT = args.lam
    if args.offline:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        import mocksim
        import contextlib
        import io as _io
        import statistics
        rows = []
        recs = []
        for seed in range(args.start, args.start + args.seeds):
            link = PathRecorder(mocksim.MockSim(seed=seed))
            link.enter()
            buf = _io.StringIO()
            with contextlib.redirect_stdout(buf):
                st = MissionPlanner(link, p)
                st.debug = args.debug
                S = st.execute()
            object.__setattr__(link, "_planner", S)
            if args.debug:
                print(buf.getvalue())
            link.exit()
            r = link.result()
            r.update(S.report())
            r["seed"] = seed
            r["excluded"] = sum(1 for c in S.radio_id if c.excluded)
            r["trace"] = dict(S.leg_m)
            rows.append(r)
            recs.append(link)
            print("seed %d: n=%2d clr=%2d miss=%2d vt=%7.1f travel=%6.0f meas=%3d %s"
                  % (seed, r["total_sources"], r["cleared"], r["missed"],
                     r["virtual_time_s"], r["travel_m"], r["measures"], r["err"] or ""))
        vt = [r["virtual_time_s"] for r in rows]
        print("\n=== 问题三求解器（离线 %d 局）===" % len(rows))
        print("  平均虚拟时间 %.1f s   中位数 %.1f s   标准差 %.1f s"
              % (statistics.mean(vt), statistics.median(vt), statistics.pstdev(vt)))
        print("  平均漏源 %.2f   有漏源 %d/%d"
              % (statistics.mean([r["missed"] for r in rows]),
                 sum(1 for r in rows if r["missed"] > 0), len(rows)))
        print("  平均里程 %.0f m   平均检测 %.1f 次   平均每源 %.1f s"
              % (statistics.mean([r["travel_m"] for r in rows]),
                 statistics.mean([r["measures"] for r in rows]),
                 statistics.mean([r["virtual_time_s"] / max(r["cleared"], 1) for r in rows])))
        tb = {}
        for r in rows:
            for k, v in r["trace"].items():
                tb[k] = tb.get(k, 0.0) + v / len(rows)
        print("  行程分解：" + "  ".join("%s %.0f m" % (k, v)
                                        for k, v in sorted(tb.items(), key=lambda kv: -kv[1])))
        print("  平均第二检测点数 %.1f 次/局，平均减半 %.1f 次/局"
              % (statistics.mean([r["second"] for r in rows]),
                 statistics.mean([r["halve"] for r in rows])))
        print("MEAN %.1f  SD %.1f  MISS %.2f  TRAVEL %.0f  MEAS %.1f  PERSRC %.1f"
              % (statistics.mean(vt), statistics.pstdev(vt),
                 statistics.mean([r["missed"] for r in rows]),
                 statistics.mean([r["travel_m"] for r in rows]),
                 statistics.mean([r["measures"] for r in rows]),
                 statistics.mean([r["virtual_time_s"] / max(r["cleared"], 1) for r in rows])))
        print("STATION %.2f visits/game, SKIPPED %.2f" %
              (statistics.mean([r["station"] for r in rows]),
               statistics.mean([r["skip"] for r in rows])))
        print("COVER_EXCL %.2f/game" % statistics.mean([r["cover"] for r in rows]))
        out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "q3_output")
        save_batch_outputs(rows, recs, out_dir,
                           "offline_seed%d_%d" % (args.start, args.start + args.seeds - 1))
        return
    rid = args.robot_id.strip()
    if not rid:
        rid = input("请输入队号：").strip()
        while not rid:
            rid = input("队号不能为空，请重新输入：").strip()
    if not args.no_wait:
        t0 = time.time()
        while time.time() - t0 < args.wait_min * 60:
            if probe_endpoint():
                print("接口已开放，开始", flush=True)
                break
            time.sleep(2)
        else:
            print("等待超时")
            return
    link = PathRecorder(SimLink(host=args.host, robot_id=rid))
    link.enter()
    S = MissionPlanner(link, p).execute()
    try:
        link.exit()
    except Exception as ex:
        print("exit 失败:", ex)
    print("err=%r" % S.fault)
    print("虚拟时间 %.1f s  里程 %.0f m  检测 %d  清除 %d"
          % (link.vt, link.moves, link.n_measure, link.n_clear))
    print(S.report())
    for k, v in sorted(S.leg_m.items(), key=lambda kv: -kv[1]):
        print("   %-14s %8.0f m" % (k, v))
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "q3_output")
    save_run_outputs(link, S, out_dir, time.strftime("%Y%m%d_%H%M%S"))
if __name__ == "__main__":
    main()
