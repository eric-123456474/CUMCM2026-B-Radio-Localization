import argparse
import json
import math
import os
import random
import socket
import sys
import time
import urllib.error
import urllib.request
import numpy as np
class Settings(object):
    def __init__(self):
        H = 600.0 * math.sqrt(3.0)
        self.R0 = 1800.0
        self.RHO_MIN = 1000.0
        self.RHO_MAX = 1500.0
        self.CLEAR_R = 20.0
        self.NEAR_R = 5.0
        self.eps = 1.01
        self.sides = 64
        self.pad = 0.01
        self.Rclr = 19.95
        self.fwd = 750.0
        self.side = 400.0
        self.maxHalve = 20
        self.R_BLIND = 55.0
        self.blindStep = 34.0
        self.blindMax = 16
        self.oppR = 1200.0
        self.MIN_SRC = 10
        self.MAX_SRC = 16
        self.innerR = 1000.0
        self.innerN = 7
        self.outerR = 1900.0
        self.outerN = 13
        self.gridStep = 30
        self.fineStep = 10
        self.rFine = 1700.0
        self.maxBack = 3
        self.backStep = [100.0, 200.0, 300.0]
        self.maxTry = 4
        self.maxRelaunch = 2
        self.STA = [(0.0, 0.0), (1200.0, 0.0), (600.0, H), (-600.0, H), (-1200.0, 0.0), (-600.0, -H), (600.0, -H)]
        self.saveFig = True
        self.figDir = "figs"
        self.logDir = "runs_q4"
        self.waitS = 300
        self.netRetries = 3
        self.backoff = 0.5
        self.timeout = 10
        self.reserveReal = 15.0
        self.reserveVirt = 1.0
        self.verbose = True
        self.early_exclude = True
        self.memo = True
def contraction_factor(eps_deg):
    return math.sqrt(1.25 - math.cos(math.radians(eps_deg)))
def cover_set(prm):
    P = [tuple(p) for p in prm.STA]
    names = ["S%d" % i for i in range(7)]
    for k in range(prm.innerN):
        a = math.radians(k * 360.0 / prm.innerN)
        P.append((prm.innerR * math.cos(a), prm.innerR * math.sin(a)))
        names.append("I%d" % (k + 1))
    for k in range(prm.outerN):
        a = math.radians(k * 360.0 / prm.outerN)
        P.append((prm.outerR * math.cos(a), prm.outerR * math.sin(a)))
        names.append("O%d" % (k + 1))
    return {"P": P, "name": names, "n": len(P)}
def _sample_grid(prm):
    xs = np.arange(-prm.R0, prm.R0 + 1e-9, prm.gridStep)
    X, Y = np.meshgrid(xs, xs)
    sel = (X ** 2 + Y ** 2) <= prm.R0 ** 2
    G = np.column_stack([X[sel], Y[sel]])
    xf = np.arange(-prm.R0, prm.R0 + 1e-9, prm.fineStep)
    Xf, Yf = np.meshgrid(xf, xf)
    rr = Xf ** 2 + Yf ** 2
    sel2 = (rr <= prm.R0 ** 2) & (rr >= prm.rFine ** 2)
    G = np.vstack([G, np.column_stack([Xf[sel2], Yf[sel2]])])
    return G
def gap_test(G, V, rlim):
    V = np.asarray(V, dtype=float)
    if len(V) < 2:
        return len(G), 180.0
    dx = V[:, 0][None, :] - G[:, 0][:, None]
    dy = V[:, 1][None, :] - G[:, 1][:, None]
    d = np.hypot(dx, dy)
    within = d <= rlim
    cnt = within.sum(axis=1)
    ang = np.mod(np.degrees(np.arctan2(dy, dx)) + 360.0, 360.0)
    ang_sorted = np.sort(np.where(within, ang, np.nan), axis=1)
    max_gap = np.zeros(len(G))
    enough = cnt >= 2
    for c in range(2, V.shape[0] + 1):
        rows = (cnt == c)
        if not rows.any():
            continue
        b = ang_sorted[rows, :c]
        dg = np.diff(b, axis=1)
        wrap = 360.0 - b[:, -1] + b[:, 0]
        max_gap[rows] = np.maximum(dg.max(axis=1), wrap)
    max_gap[~enough] = 180.0
    n_fail = int((~enough).sum() + (max_gap > 180.0 + 1e-9).sum())
    return n_fail, float(max_gap.max()) if len(G) else 0.0
def cover_check(cov, prm, G=None):
    if G is None:
        G = _sample_grid(prm)
    n_fail, max_gap = gap_test(G, np.asarray(cov["P"]), prm.RHO_MIN)
    return {"n": len(G), "maxGap": max_gap, "nFail": n_fail, "G": G}
def _shorten(t, n):
    t = " ".join(str(t).split())
    return t if len(t) <= n else t[:n] + " ..."
class NetError(Exception):
    pass
class NetClient(object):
    def __init__(self, team_id, base_url, prm, tag=None):
        self.teamId = str(team_id)
        self.baseUrl = str(base_url).rstrip("/")
        self.prm = prm
        self.tag = tag or (time.strftime("%H%M%S") + str(random.randint(0, 998)))
        self.seq = 0
        self.entered = False
        self.exited = False
        self.uncertain = False
        self.virtualMax = None
        self.remainingReal = None
        self.tEnter = None
        self.requests = 0
        self.retries = 0
        self.err = ""
        self.pos = (0.0, 0.0)
        self.ch = 1
        self.vt = 0.0
        self.moved = 0.0
        self.nMeas = 0
        self.nSw = 0
        self.nClrOK = 0
        self.nClrFail = 0
        self.log = {"x": [0.0], "y": [0.0], "t": [0.0], "ev": [0]}
        self.net = []
    def _http_post(self, path, payload):
        url = self.baseUrl + path
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.prm.timeout) as rsp:
                body = rsp.read().decode("utf-8")
                return rsp.status, json.loads(body), False
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            try:
                return e.code, json.loads(body), False
            except Exception:
                return e.code, body, False
        except Exception as e:
            return -1, str(e), True
    def _http_probe(self):
        req = urllib.request.Request(self.baseUrl + "/enter", method="GET")
        try:
            urllib.request.urlopen(req, timeout=self.prm.timeout)
            return 200, ""
        except urllib.error.HTTPError as e:
            return e.code, ""
        except Exception as e:
            return -1, str(e)
    def wait_open(self):
        t0 = time.time()
        code = -1
        while time.time() - t0 < self.prm.waitS:
            code, err = self._http_probe()
            if code in (405, 400, 200):
                print("  interface opened (GET /enter -> %d)." % code)
                return
            if self.prm.verbose:
                if err:
                    print("  [%5.0f s] interface closed (%s)" % (time.time() - t0, _shorten(err, 60)))
                else:
                    print("  [%5.0f s] HTTP %d, waiting..." % (time.time() - t0, code))
            time.sleep(2)
        raise NetError("wait %d s timeout" % self.prm.waitS)
    def _send(self, path, fields, cost_guess):
        if self.err:
            return {}
        if self.uncertain:
            self.err = "previous result uncertain"
            return {}
        if self.exited:
            self.err = "already exited"
            return {}
        if path not in ("/enter", "/exit"):
            if self.virtualMax is not None and self.vt + cost_guess >= self.virtualMax - self.prm.reserveVirt:
                self.err = "virtual budget insufficient"
                return {}
            if self.tEnter is not None and time.time() - self.tEnter >= self.remainingReal - self.prm.reserveReal:
                self.err = "real time reserved reached"
                return {}
        self.seq += 1
        rid = "%s-%d" % (self.tag, self.seq)
        payload = {"arena_id": "default", "robot_id": self.teamId, "request_id": rid}
        payload.update(fields)
        r = {}
        for attempt in range(1, self.prm.netRetries + 1):
            self.requests += 1
            self.net.append({"kind": "request", "path": path, "request_id": rid, "attempt": attempt, "payload": payload})
            code, body, tr_err = self._http_post(path, payload)
            if tr_err:
                self.retries += 1
                self.net.append({"kind": "transport_error", "path": path, "request_id": rid, "attempt": attempt, "error": body})
                if attempt < self.prm.netRetries:
                    time.sleep(self.prm.backoff * attempt)
                    continue
                self.uncertain = True
                self.err = "transport failed %d times" % self.prm.netRetries
                return {}
            self.net.append({"kind": "response", "path": path, "request_id": rid, "attempt": attempt, "http_status": code, "body": body})
            if isinstance(body, dict) and body.get("accepted") is True:
                v = body.get("virtual_time_s", self.vt)
                if v is not None and v + 1e-6 < self.vt:
                    self.err = "virtual clock backwards"
                    return {}
                self.vt = float(v)
                return body
            if code in (429, 500) and attempt < self.prm.netRetries:
                time.sleep(self.prm.backoff * attempt)
                continue
            if code == 200:
                self.err = "%s not executed: HTTP 200, accepted=false" % path
            elif code == 409:
                self.err = "same request_id different action (HTTP 409): %s" % rid
            elif code in (413, 415):
                self.err = "HTTP %d: payload too large or unsupported Content-Type" % code
            elif code in (429, 500):
                self.err = "HTTP %d retries exhausted" % code
            else:
                self.err = "%s not executed: HTTP %d" % (path, code)
            return {}
        return {}
    def enter(self):
        r = self._send("/enter", {}, 0.0)
        self.entered = True
        self.tEnter = time.time()
        self.remainingReal = float(r.get("remaining_real_duration_s", 1200))
        self.virtualMax = float(r.get("max_virtual_duration_s", 360000))
        self.vt = float(r.get("virtual_time_s", 0.0))
        self.pos = (0.0, 0.0)
        self.ch = 1
        self._log_push((0.0, 0.0), 0)
        print("  [/enter] accepted=true remaining_real=%.0f s max_virtual=%.0f s" % (self.remainingReal, self.virtualMax))
        return r
    def exit(self):
        r = self._send("/exit", {}, 0.0)
        self.exited = True
        self._log_push(self.pos, 4)
        print("  [/exit] exit_reason=%s vt=%.1f s moved=%.0f m meas=%d" % (r.get("exit_reason", ""), self.vt, self.moved, self.nMeas))
        return r
    def _log_push(self, p, ev):
        self.log["x"].append(p[0])
        self.log["y"].append(p[1])
        self.log["t"].append(self.vt)
        self.log["ev"].append(ev)
    def measure(self, p, ch):
        if self.err:
            return "", 0.0
        cost = math.hypot(p[0] - self.pos[0], p[1] - self.pos[1]) / 5.0 + 5.0 + (0 if ch == self.ch else 1)
        r = self._send("/measure", {"position": {"x": p[0], "y": p[1]}, "channel": int(ch)}, cost)
        if self.err:
            return "", 0.0
        res = r.get("measure_result", "")
        if res not in ("direction", "near", "no_signal"):
            self.err = "unknown measure_result: %s" % res
            return "", 0.0
        brg = 0.0
        if res == "direction":
            brg = float(r.get("svd_deg", float("nan")))
            if not (0.0 <= brg < 360.0):
                self.err = "svd_deg out of [0,360)"
                return "", 0.0
        self.moved += math.hypot(p[0] - self.pos[0], p[1] - self.pos[1])
        if ch != self.ch:
            self.nSw += 1
        self.pos = (p[0], p[1])
        self.ch = ch
        self.nMeas += 1
        self._log_push(p, 1)
        if self.prm.verbose:
            if res == "direction":
                print("  [%7.1f s] /measure (%7.1f,%7.1f) ch%2d -> direction %6.2f" % (self.vt, p[0], p[1], ch, brg))
            else:
                print("  [%7.1f s] /measure (%7.1f,%7.1f) ch%2d -> %s" % (self.vt, p[0], p[1], ch, res))
        return res, brg
    def clear(self, p, ch):
        if self.err:
            return False
        cost = math.hypot(p[0] - self.pos[0], p[1] - self.pos[1]) / 5.0 + 5.0
        r = self._send("/clear", {"position": {"x": p[0], "y": p[1]}, "channel": int(ch)}, cost)
        if self.err:
            return False
        rs = r.get("clear_result", "")
        if rs not in ("success", "no_target_in_range"):
            self.err = "unknown clear_result: %s" % rs
            return False
        ok = rs == "success"
        self.moved += math.hypot(p[0] - self.pos[0], p[1] - self.pos[1])
        self.pos = (p[0], p[1])
        if ok:
            self.nClrOK += 1
        else:
            self.nClrFail += 1
        self._log_push(p, 2 if ok else 3)
        if self.prm.verbose:
            print("  [%7.1f s] /clear  (%7.1f,%7.1f) ch%2d -> %s" % (self.vt, p[0], p[1], ch, rs))
        return ok
    def dump_log(self):
        d = self.prm.logDir
        os.makedirs(d, exist_ok=True)
        fp = os.path.join(d, "q4_online_%s.jsonl" % self.tag)
        with open(fp, "wb") as f:
            f.write("\n".join(json.dumps(e, ensure_ascii=False) for e in self.net).encode("utf-8"))
        print("  instruction log: %s" % fp)
        return fp
def outer_poly(c, r, sides):
    vr = r / math.cos(math.pi / sides)
    a = (np.arange(1, sides + 1) - 0.5) * 2.0 * math.pi / sides
    return np.column_stack([c[0] + vr * np.cos(a), c[1] + vr * np.sin(a)])
def clip_hp(P, n, lim):
    if P is None or len(P) == 0:
        return np.zeros((0, 2))
    Q = []
    m = len(P)
    prev = P[m - 1]
    gp = n[0] * prev[0] + n[1] * prev[1] - lim
    for i in range(m):
        cur = P[i]
        gc = n[0] * cur[0] + n[1] * cur[1] - lim
        if (gp <= 0) != (gc <= 0):
            den = gp - gc
            if den != 0:
                Q.append(prev + (gp / den) * (cur - prev))
        if gc <= 0:
            Q.append(cur)
        prev = cur
        gp = gc
    if not Q:
        return np.zeros((0, 2))
    Q = np.asarray(Q, dtype=float)
    keep = np.ones(len(Q), dtype=bool)
    keep[1:] = np.linalg.norm(np.diff(Q, axis=0), axis=1) > 1e-9
    Q = Q[keep]
    if len(Q) > 1 and np.linalg.norm(Q[0] - Q[-1]) < 1e-9:
        Q = Q[:-1]
    return Q
def cut_sector(P, p, brg, eps_deg, pad):
    lo = math.radians(brg - eps_deg)
    hi = math.radians(brg + eps_deg)
    ul = np.array([math.cos(lo), math.sin(lo)])
    uu = np.array([math.cos(hi), math.sin(hi)])
    P = clip_hp(P, np.array([ul[1], -ul[0]]), ul[1] * p[0] - ul[0] * p[1] + pad)
    if len(P) >= 3:
        P = clip_hp(P, np.array([-uu[1], uu[0]]), -uu[1] * p[0] + uu[0] * p[1] + pad)
    return P
def localize_q4(obs, prm):
    sides = prm.sides
    P = outer_poly((0.0, 0.0), prm.R0 + prm.pad, sides)
    nrm = np.column_stack([np.cos(np.arange(sides) * 2.0 * math.pi / sides), np.sin(np.arange(sides) * 2.0 * math.pi / sides)])
    for ob in obs:
        p = np.array([ob[0], ob[1]], dtype=float)
        P = cut_sector(P, p, ob[2], prm.eps, prm.pad)
        if len(P) < 3:
            return np.zeros((0, 2))
        for k in range(sides):
            n = nrm[k]
            P = clip_hp(P, n, n[0] * p[0] + n[1] * p[1] + prm.RHO_MAX + prm.pad)
        if len(P) < 3:
            return np.zeros((0, 2))
    return P
def _ang_dist(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)
def bearing_arc(P, p):
    b = np.mod(np.degrees(np.arctan2(P[:, 1] - p[1], P[:, 0] - p[0])) + 360.0, 360.0)
    ref = math.degrees(math.atan2(float(np.sin(np.radians(b)).mean()), float(np.cos(np.radians(b)).mean())))
    d = (b - ref + 180.0) % 360.0 - 180.0
    return ref, float(d.max() - d.min()) / 2.0
def neg_cutters(obs, ns, P, prm, max_arc=25.0, dstep=0.25):
    if len(P) < 3 or not ns:
        return []
    N = int(round(360.0 / dstep))
    grid = np.arange(N) * dstep
    feas = np.ones(N, dtype=bool)
    cert_ns = []
    for q in ns:
        qa = np.asarray(q, dtype=float)
        dmax = float(np.linalg.norm(P - qa, axis=1).max())
        if dmax > prm.RHO_MIN - 0.1:
            continue
        cert_ns.append((qa, dmax))
    if not cert_ns:
        return []
    for ob in obs:
        c, h = bearing_arc(P, (ob[0], ob[1]))
        d = np.abs((grid - c + 180.0) % 360.0 - 180.0)
        feas &= d <= h + 90.0 + dstep
    for qa, _ in cert_ns:
        c, h = bearing_arc(P, qa)
        if h >= 89.0:
            continue
        d = np.abs((grid - c + 180.0) % 360.0 - 180.0)
        feas &= d >= 90.0 - h - dstep
    if not feas.any() or feas.all():
        return []
    fid = np.flatnonzero(feas)
    gaps = np.flatnonzero(np.diff(fid) > 1)
    cyclic = (fid[-1] - fid[0] == N - 1) and feas[0] and feas[-1]
    ncomp = len(gaps) + (0 if cyclic else 1)
    if ncomp != 1:
        return []
    width = int(feas.sum()) * dstep
    if width > max_arc:
        return []
    cells = grid[feas]
    ref = math.degrees(math.atan2(float(np.sin(np.radians(cells)).mean()), float(np.cos(np.radians(cells)).mean())))
    dd = (cells - ref + 180.0) % 360.0 - 180.0
    half = float(np.abs(dd).max()) + dstep
    cuts = []
    for qa, dmax in cert_ns:
        m = dmax * math.sin(math.radians(half)) + prm.pad
        for edge_ang in (ref - half, ref + half):
            u = np.array([math.cos(math.radians(edge_ang)), math.sin(math.radians(edge_ang))])
            cuts.append((u, float(u @ qa) + m))
    return cuts
def apply_cutters(P, cuts):
    for n, lim in cuts:
        if len(P) < 3:
            break
        P = clip_hp(P, n, lim)
    return P
def diam_circle(p, q):
    c = (p + q) / 2.0
    return c, np.linalg.norm(p - c)
def circum2(a, b, cc):
    u = b - a
    v = cc - a
    det2 = 2.0 * (u[0] * v[1] - u[1] * v[0])
    if abs(det2) <= 1e-13 * max(1.0, np.linalg.norm(u) * np.linalg.norm(v)):
        return None, float("nan")
    u2 = u @ u
    v2 = v @ v
    cen = a + np.array([(v[1] * u2 - u[1] * v2) / det2, (u[0] * v2 - v[0] * u2) / det2])
    rad = max(np.linalg.norm(cen - a), np.linalg.norm(cen - b), np.linalg.norm(cen - cc))
    return cen, rad
def two_boundary(pts, p, q):
    c, r = diam_circle(p, q)
    pq = q - p
    bL = bR = None
    rL = rR = float("inf")
    sL = float("inf")
    sR = -float("inf")
    for x in pts:
        if np.linalg.norm(x - c) <= r:
            continue
        cc, rr = circum2(p, q, x)
        if cc is None or math.isnan(rr):
            continue
        sc = pq[0] * (cc[1] - p[1]) - pq[1] * (cc[0] - p[0])
        sd = pq[0] * (x[1] - p[1]) - pq[1] * (x[0] - p[0])
        if sd > 0 and (bL is None or sc > sL):
            bL, rL, sL = cc, rr, sc
        elif sd < 0 and (bR is None or sc < sR):
            bR, rR, sR = cc, rr, sc
    if bL is None and bR is None:
        return c, r
    if bL is None:
        return bR, rR
    if bR is None:
        return bL, rL
    return (bL, rL) if rL <= rR else (bR, rR)
def mec_circle(P, pad):
    P = np.asarray(P, dtype=float)
    n = len(P)
    c = P[0].copy()
    r = 0.0
    for i in range(1, n):
        p = P[i]
        if np.linalg.norm(p - c) <= r:
            continue
        c = p.copy()
        r = 0.0
        for j in range(0, i):
            q = P[j]
            if np.linalg.norm(q - c) <= r:
                continue
            if r == 0:
                c, r = diam_circle(p, q)
            else:
                c, r = two_boundary(P[:j], p, q)
    r = float(np.max(np.linalg.norm(P - c, axis=1))) + pad
    return c, r
def half_step(pos, brg, bound, prm):
    tgt = pos + (bound / 2.0) * np.array([math.cos(math.radians(brg)), math.sin(math.radians(brg))])
    nb = contraction_factor(prm.eps) * bound + prm.pad
    return tgt, nb
def second_pt_cand(obs1, prm):
    u = np.array([math.cos(math.radians(obs1[2])), math.sin(math.radians(obs1[2]))])
    v = np.array([-u[1], u[0]])
    cen = np.array([obs1[0], obs1[1]]) + prm.fwd * u
    return cen + prm.side * v, cen - prm.side * v
def pred_travel(P, anchor, bound, hyp, err, cur, prm):
    T = np.linalg.norm(cur - anchor)
    for _ in range(12):
        T += 25.0
        dl = hyp - anchor
        if np.linalg.norm(dl) <= 5:
            return T + 25.0
        brg = math.degrees(math.atan2(dl[1], dl[0])) + err
        brg %= 360.0
        P = cut_sector(P, anchor, brg, prm.eps, prm.pad)
        if len(P) < 3:
            return T + 2.0 * bound + 100.0
        c, r = mec_circle(P, prm.pad)
        if np.linalg.norm(anchor - c) + r <= prm.Rclr:
            return T + 25.0
        if r <= prm.Rclr:
            return T + np.linalg.norm(anchor - c) + 25.0
        tgt, nb = half_step(anchor, brg, bound, prm)
        T += np.linalg.norm(anchor - tgt)
        if nb <= prm.Rclr:
            return T + 25.0
        anchor, bound = tgt, nb
    return T + 2.0 * bound + 100.0
def refine_anchor(P, cc, cr, cur, prm):
    pad = prm.pad
    bnd = float(np.max(np.linalg.norm(P - cc, axis=1))) + pad
    anc = cc.copy()
    if len(P) < 2 or cr < 35:
        return anc, bnd
    L = R = P[0]
    dm = 0.0
    for i in range(len(P)):
        for j in range(i + 1, len(P)):
            dd = np.linalg.norm(P[i] - P[j])
            if dd > dm:
                dm, L, R = dd, P[i], P[j]
    if dm < 1e-5:
        return anc, bnd
    along = (R - L) / dm
    acr = np.array([-along[1], along[0]])
    w = float((P @ acr).max() - (P @ acr).min())
    if dm < 3.0 * max(w, 1e-5):
        return anc, bnd
    hyp = L + np.linspace(0.05, 0.95, 7)[:, None] * (R - L)
    cand = [cc]
    for off in (20.0, 40.0, 80.0):
        cand.append(cc + off * acr)
        cand.append(cc - off * acr)
    tw = 1.0 if (cur - cc) @ along < 0 else -1.0
    ec = cc + tw * cr * 0.5 * along
    for off in (20.0, 40.0, 80.0):
        cand.append(ec + off * acr)
        cand.append(ec - off * acr)
    bl = (float("inf"),) * 4
    for x in cand:
        b = float(np.max(np.linalg.norm(P - x, axis=1))) + pad
        if b >= prm.RHO_MIN - 0.1:
            continue
        out = []
        for h in hyp:
            for e in (-0.99, 0.0, 0.99):
                out.append(pred_travel(P.copy(), x.copy(), b, h, e, cur, prm))
        out = np.asarray(out)
        key = (0.8 * out.mean() + 0.2 * out.max(), float(np.linalg.norm(cur - x)), float(x[0]), float(x[1]))
        if key < bl:
            bl, anc, bnd = key, x, b
    return anc, bnd
def adaptive_second_point(obs, cur, prm):
    P = localize_q4(obs, prm)
    first = obs[0]
    u = np.array([math.cos(math.radians(first[2])), math.sin(math.radians(first[2]))])
    rlim = prm.RHO_MIN - 0.1
    min_base = 20.0
    old_a, old_b = second_pt_cand(first, prm)
    oldc = np.vstack([old_a, old_b])
    safe = []
    for i in range(len(oldc)):
        d_obs = np.linalg.norm(np.asarray([(o[0], o[1]) for o in obs]) - oldc[i], axis=1)
        if (d_obs >= min_base).all() and np.linalg.norm(P - oldc[i], axis=1).max() <= rlim:
            safe.append(oldc[i])
    cand = [np.asarray(cur, dtype=float)]
    cc, cr = mec_circle(P, prm.pad)
    cand.append(cc)
    sr = rlim - cr - prm.pad
    off = np.asarray(cur) - cc
    dd = np.linalg.norm(off)
    if sr > 0:
        if dd > 0:
            cand.append(cc + off * min(1.0, sr / dd))
        for i in range(24):
            a = math.radians(i * 15.0)
            cand.append(cc + sr * np.array([math.cos(a), math.sin(a)]))
        angs = [math.radians(a) for a in range(0, 360, 15)]
        if dd > 0:
            angs.append(math.atan2(off[1], off[0]))
        for a in angs:
            ray = np.array([math.cos(a), math.sin(a)])
            al = rlim * 2.0
            for pv in P:
                rel = cc - pv
                pr = rel @ ray
                disc = pr ** 2 + rlim ** 2 - rel @ rel
                if disc < 0:
                    al = 0.0
                    break
                al = min(al, -pr + math.sqrt(disc))
            al = max(0.0, al - prm.pad)
            cand.append(cc + al * ray)
            cand.append(cc + (al / 2.0) * ray)
    proj = P @ u
    nv = P[np.argmin(proj)]
    fv = P[np.argmax(proj)]
    hyp = np.vstack([cc, cc + 0.55 * (nv - cc), cc + 0.55 * (fv - cc)])
    er = math.radians(prm.eps)
    sn, csn = math.sin(er), math.cos(er)
    best = float("inf")
    q = None
    pts_obs = np.asarray([(o[0], o[1]) for o in obs])
    for x in cand:
        if not np.isfinite(x).all():
            continue
        if (np.linalg.norm(pts_obs - x, axis=1) < min_base).any():
            continue
        if np.linalg.norm(P - x, axis=1).max() > rlim:
            continue
        rr = np.zeros(len(hyp))
        for h in range(len(hyp)):
            r1 = hyp[h] - np.array([first[0], first[1]])
            r2 = hyp[h] - x
            d1 = np.linalg.norm(r1)
            d2 = np.linalg.norm(r2)
            if d2 <= 5:
                rr[h] = 0.0
                continue
            den = d1 * d2
            csint = 0.0
            if den > 1e-9:
                csint = abs(r1[0] * r2[1] - r1[1] * r2[0]) / den
            rr[h] = min(cr, sn * (d1 + d2) / max(csint, 0.02))
        shape = 1.2 * rr.mean() + 0.3 * rr.max()
        rel = x - np.array([first[0], first[1]])
        tr = abs(u[0] * rel[1] - u[1] * rel[0])
        lo = abs(u @ rel)
        base = 1.2 * max(0.0, 120.0 - max(0.0, tr * csn - lo * sn))
        tot = np.linalg.norm(np.asarray(cur) - x) + np.linalg.norm(x - cc) + shape + base
        if tot < best:
            best, q = tot, x
    if q is None:
        if safe:
            k = int(np.argmin([np.linalg.norm(s - np.asarray(cur)) for s in safe]))
            q = safe[k]
        else:
            raise NetError("no valid second detection point")
    return q
def choose_clear_point(P, cc, cur, fb, fol, R):
    q = np.asarray(fb, dtype=float)
    if len(P) < 3:
        return q
    if np.linalg.norm(P - q, axis=1).max() > R:
        pass
    else:
        return q
    if np.linalg.norm(P - cur, axis=1).max() <= R:
        return np.asarray(cur, dtype=float)
    rad = R - 1e-4
    cand = [q, cc]
    if fol is not None and len(fol):
        fol = np.asarray(fol, dtype=float)
        cand.append(fol)
        disp = fol - cur
        Lg = np.linalg.norm(disp)
        if Lg > 1e-9:
            ray = disp / Lg
            lo, hi, ok = 0.0, Lg, True
            for pv in P:
                rel = cur - pv
                pr = rel @ ray
                disc = pr ** 2 + rad ** 2 - rel @ rel
                if disc < 0:
                    ok = False
                    break
                rt = math.sqrt(disc)
                lo = max(lo, -pr - rt)
                hi = min(hi, -pr + rt)
            if ok and lo <= hi:
                x = cur + ((lo + min(hi, lo + 1e-4)) / 2.0) * ray
                if np.linalg.norm(P - x, axis=1).max() <= R:
                    return x
    for pv in P:
        for dd in (cur, fol):
            if dd is None or not len(dd):
                continue
            off = np.asarray(dd) - pv
            l = np.linalg.norm(off)
            if l > 1e-9:
                cand.append(pv + off * (rad / l))
    for i in range(len(P) - 1):
        for j in range(i + 1, len(P)):
            off = P[j] - P[i]
            sep = np.linalg.norm(off)
            if sep <= 1e-9 or sep > 2 * rad:
                continue
            mid = (P[i] + P[j]) / 2.0
            acr = np.array([-off[1], off[0]]) / sep
            hw = math.sqrt(max(0.0, rad ** 2 - sep ** 2 / 4.0))
            cand.append(mid + hw * acr)
            cand.append(mid - hw * acr)
    angs = [math.radians(a) for a in range(0, 360, 15)]
    angs.append(math.atan2(cur[1] - cc[1], cur[0] - cc[0]))
    if fol is not None and len(fol):
        angs.append(math.atan2(fol[1] - cc[1], fol[0] - cc[0]))
    for a in angs:
        ray = np.array([math.cos(a), math.sin(a)])
        al = 2.0 * rad
        for pv in P:
            rel = cc - pv
            pr = rel @ ray
            disc = pr ** 2 + rad ** 2 - rel @ rel
            if disc < 0:
                al = -1.0
                break
            al = min(al, -pr + math.sqrt(disc))
        if al > 0:
            cand.append(cc + max(0.0, al - 1e-5) * ray)
    bl = (float("inf"),) * 4
    for x in cand:
        if np.linalg.norm(P - x, axis=1).max() > R:
            continue
        din = np.linalg.norm(cur - x)
        dout = np.linalg.norm(x - fol) if (fol is not None and len(fol)) else 0.0
        key = (din + dout, din, float(x[0]), float(x[1]))
        if key < bl:
            bl, q = key, x
    return q
def _path_cost(D, route, S, E):
    c = D[S][route[0]]
    for i in range(len(route) - 1):
        c += D[route[i]][route[i + 1]]
    return c + D[route[-1]][E]
def _exact_route(D, n):
    S, E = n, n + 1
    full = (1 << n) - 1
    C = [[float("inf")] * n for _ in range(1 << n)]
    PAR = [[0] * n for _ in range(1 << n)]
    for j in range(n):
        C[1 << j][j] = D[S][j]
    for mask in range(1, full + 1):
        for last in range(n):
            cur = C[mask][last]
            if not (mask & (1 << last)) or math.isinf(cur):
                continue
            rem = full ^ mask
            for nxt in range(n):
                if not (rem & (1 << nxt)):
                    continue
                nm = mask | (1 << nxt)
                cand = cur + D[last][nxt]
                if cand < C[nm][nxt] - 1e-9:
                    C[nm][nxt] = cand
                    PAR[nm][nxt] = last + 1
    bc, last = float("inf"), 0
    for j in range(n):
        c = C[full][j] + D[j][E]
        if c < bc - 1e-9:
            bc, last = c, j
    route = [0] * n
    mask, k, cur = full, n - 1, last + 1
    while cur > 0 and k >= 0:
        route[k] = cur - 1
        p = PAR[mask][cur - 1]
        mask -= 1 << (cur - 1)
        cur, k = p, k - 1
    return route
def _improve_route(route, D, n, n_rounds):
    S, E = n, n + 1
    for _ in range(n_rounds):
        bd, mv, bi, bj = -1e-9, 0, 0, 0
        for i in range(n - 1):
            before = route[i - 1] if i > 0 else S
            for j in range(i + 1, n):
                after = route[j + 1] if j + 1 < n else E
                dl = D[before][route[j]] + D[route[i]][after] - D[before][route[i]] - D[route[j]][after]
                if dl < bd:
                    bd, mv, bi, bj = dl, 1, i, j
        for sr in range(n):
            node = route[sr]
            before = route[sr - 1] if sr > 0 else S
            after = route[sr + 1] if sr + 1 < n else E
            rem_save = D[before][after] - D[before][node] - D[node][after]
            red = route[:sr] + route[sr + 1:]
            for dst in range(n):
                if dst == sr:
                    continue
                b2 = red[dst - 1] if dst > 0 else S
                a2 = red[dst] if dst <= n - 2 else E
                dl = rem_save + D[b2][node] + D[node][a2] - D[b2][a2]
                if dl < bd:
                    bd, mv, bi, bj = dl, 2, sr, dst
        if mv == 0:
            break
        if mv == 1:
            route[bi:bj + 1] = route[bi:bj + 1][::-1]
        else:
            node = route[bi]
            red = route[:bi] + route[bi + 1:]
            route = red[:bj] + [node] + red[bj:]
    return route
def _heuristic_route(D, n, n_starts, n_rounds):
    S, E = n, n + 1
    firsts = sorted(range(n), key=lambda j: D[S][j])[:min(n_starts, n)]
    bestR, bestC = None, float("inf")
    for first in firsts:
        rest = [j for j in range(n) if j != first]
        route = [first]
        while rest:
            k = min(range(len(rest)), key=lambda i: D[route[-1]][rest[i]])
            route.append(rest.pop(k))
        r2 = _improve_route(list(route), D, n, n_rounds)
        for cand in (route, r2):
            c0 = _path_cost(D, cand, S, E)
            if c0 < bestC - 1e-9:
                bestR, bestC = list(cand), c0
    return bestR
def open_route(start, names, pts):
    n = len(pts)
    if n == 0:
        return []
    if n == 1:
        return list(names)
    node = np.vstack([np.asarray(pts, dtype=float), np.asarray(start, dtype=float), np.asarray(start, dtype=float)])
    D = [[0.0] * (n + 2) for _ in range(n + 2)]
    for i in range(n + 2):
        for j in range(n + 2):
            if i >= n and j >= n:
                continue
            if i == n + 1 or j == n + 1:
                D[i][j] = 0.0
            else:
                D[i][j] = float(np.linalg.norm(node[i] - node[j]))
    idx = _exact_route(D, n) if n <= 11 else _heuristic_route(D, n, 4, 25)
    return [names[i] for i in idx]
class State(object):
    def __init__(self, cl, prm, cov, cs):
        self.CL = cl
        self.prm = prm
        self.COV = cov
        self.CS = cs
        self.OBS = [[] for _ in range(21)]
        self.NS = [[] for _ in range(21)]
        self.EXCL = ["" for _ in range(21)]
        self.DISC = [False] * 21
        self.CLR = [False] * 21
        self.TYP = [0] * 21
        self.VM = [[0] * cov["n"] for _ in range(21)]
        self.Vdone = [False] * cov["n"]
        self.tries = [0] * 21
        self.CLRPOS = [(float("nan"), float("nan"))] * 21
        self.CLRT = [float("nan")] * 21
        self.THETA = [(float("nan"), float("nan"))] * 21
        self.follow = None
        self.err = ""
        self.n_halve = 0
        self.cert = 0
        self.nBack = 0
        self.backOver = 0
        self.relaunch = 0
        self.phase = "enter"
        self.memo = {}
        self._certCache = {}
        self._negCache = [None] * 21
        self._blindTried = [[] for _ in range(21)]
        self.chk = {"complete": False, "cleared": 0, "found": 0, "missing": 0, "reason": "not_started"}
    def found(self):
        return sum(1 for x in self.DISC if x)
    def type_stat(self):
        nd = sum(1 for c in range(1, 21) if self.TYP[c] == 1)
        nu = sum(1 for c in range(1, 21) if self.TYP[c] == 0 and self.CLR[c])
        return nd, nu
    def measure(self, ch, pos, k=None):
        res, brg = "", 0.0
        if self.err:
            return res, brg
        if self.CLR[ch] or self.EXCL[ch]:
            self.err = "cannot measure finished or excluded channel"
            return res, brg
        pos = (float(pos[0]), float(pos[1]))
        key = None
        if self.prm.memo:
            key = (ch, round(pos[0], 9), round(pos[1], 9))
            hit = self.memo.get(key)
            if hit is not None:
                res, brg = hit
                self.CL.moved += math.hypot(pos[0] - self.CL.pos[0], pos[1] - self.CL.pos[1])
                self.CL.pos = pos
                if hasattr(self.CL, "_log_push"):
                    self.CL._log_push(pos, 1)
            else:
                res, brg = self.CL.measure(pos, ch)
                if not self.CL.err:
                    self.memo[key] = (res, brg)
        else:
            res, brg = self.CL.measure(pos, ch)
        if self.CL.err:
            self.err = self.CL.err
            return res, brg
        if k is not None:
            self.VM[ch][k] = {"direction": 1, "near": 2, "no_signal": 3}[res]
        if res in ("direction", "near"):
            self.DISC[ch] = True
        if res == "no_signal" and not any(math.hypot(q[0] - pos[0], q[1] - pos[1]) < 1e-5 for q in self.NS[ch]):
            self.NS[ch].append(pos)
        if res == "direction" and not any(math.hypot(o[0] - pos[0], o[1] - pos[1]) < 1e-5 for o in self.OBS[ch]):
            self.OBS[ch].append((pos[0], pos[1], brg))
        if self.found() > self.prm.MAX_SRC:
            self.err = "found channels exceed upper limit 16"
        return res, brg
    def scan_point(self, k):
        order = [self.CL.ch] + [c for c in range(1, 21) if c != self.CL.ch]
        for ch in order:
            if self.err:
                return
            if self.CLR[ch] or self.EXCL[ch] or len(self.OBS[ch]) >= 2:
                continue
            if self.VM[ch][k] != 0:
                continue
            res, _ = self.measure(ch, self.COV["P"][k], k)
            if self.err:
                return
            if res == "near":
                self.clear_near(ch)
            self.update_exclusions()
        self.Vdone[k] = True
    def _cover_certified_empty(self, ch):
        idx = [k for k in range(self.COV["n"]) if self.VM[ch][k] == 3]
        n3 = len(idx)
        cached = self._certCache.get(ch)
        if cached is not None and cached[0] == n3:
            return cached[1]
        ok = False
        if n3 >= 2:
            V = np.asarray([self.COV["P"][k] for k in idx])
            n_fail, _ = gap_test(self.CS["G"], V, self.prm.RHO_MIN)
            ok = n_fail == 0
        self._certCache[ch] = (n3, ok)
        return ok
    def update_exclusions(self):
        f = self.found()
        for ch in range(1, 21):
            if self.DISC[ch] or self.CLR[ch] or self.EXCL[ch]:
                continue
            if f == self.prm.MAX_SRC:
                self.EXCL[ch] = "16_distinct_sources_already_discovered"
            elif all(v == 3 for v in self.VM[ch]):
                self.EXCL[ch] = "all_cover_set_points_no_signal"
            elif self.prm.early_exclude and self._cover_certified_empty(ch):
                self.EXCL[ch] = "directional_cover_certified_empty"
    def clear(self, ch, pos):
        ok = False
        if self.err:
            return ok
        if self.CLR[ch]:
            self.err = "cannot clear already cleared channel"
            return ok
        pos = np.asarray(pos, dtype=float)
        if self.OBS[ch]:
            try:
                P = self.P_lo(ch)
                c, _ = mec_circle(P, self.prm.pad)
                adj = choose_clear_point(P, c, np.asarray(self.CL.pos), pos, self.follow, self.prm.Rclr)
                if np.linalg.norm(adj - pos) > 1e-5:
                    pos = adj
            except Exception:
                pass
        ok = self.CL.clear((float(pos[0]), float(pos[1])), ch)
        if self.CL.err:
            self.err = self.CL.err
            return ok
        if ok:
            self.DISC[ch] = True
            self.CLR[ch] = True
            self.EXCL[ch] = ""
            self.CLRPOS[ch] = (float(pos[0]), float(pos[1]))
            self.CLRT[ch] = self.CL.vt
            self.cert += 1
            self.type_judge(ch)
        return ok
    def clear_near(self, ch):
        ok = self.clear(ch, self.CL.pos)
        if not ok and not self.err:
            self.err = "clear failed after near"
    def P_lo(self, ch):
        P = localize_q4(self.OBS[ch], self.prm)
        if len(P) < 3 or not self.NS[ch]:
            return P
        key = (len(self.OBS[ch]), len(self.NS[ch]))
        cc = self._negCache[ch]
        if cc is None or cc[0] != key:
            try:
                cuts = neg_cutters(self.OBS[ch], self.NS[ch], P, self.prm)
            except Exception:
                cuts = []
            cc = (key, cuts)
            self._negCache[ch] = cc
        if not cc[1]:
            return P
        try:
            Q = apply_cutters(P.copy() if hasattr(P, "copy") else P, cc[1])
            if len(Q) >= 3:
                return Q
        except Exception:
            pass
        return P
    def type_judge(self, ch):
        self.TYP[ch] = 0
        self.THETA[ch] = (float("nan"), float("nan"))
        if not self.NS[ch] or not self.OBS[ch]:
            return
        try:
            P = localize_q4(self.OBS[ch], self.prm)
        except Exception:
            return
        if len(P) < 3:
            return
        rlim = self.prm.RHO_MIN - 0.1
        hit = False
        bmn, bmx = float("inf"), -float("inf")
        for q in self.NS[ch]:
            if np.linalg.norm(P - np.asarray(q), axis=1).max() > rlim:
                continue
            hit = True
            b = np.mod(np.degrees(np.arctan2(P[:, 1] - q[1], P[:, 0] - q[0])) + 360.0, 360.0)
            bmn = min(bmn, float(b.min()))
            bmx = max(bmx, float(b.max()))
        if hit:
            self.TYP[ch] = 1
            self.THETA[ch] = ((bmx + 90.0) % 360.0, (bmn + 270.0) % 360.0)
    def try_refined_clear(self, ch):
        if self.err:
            return False
        try:
            P = self.P_lo(ch)
            if len(P) < 3:
                return False
            c, r = mec_circle(P, self.prm.pad)
            cur = np.asarray(self.CL.pos)
            if np.linalg.norm(cur - c) + r <= self.prm.Rclr:
                tgt = cur
            elif r <= self.prm.Rclr:
                tgt = c
            else:
                return False
        except Exception:
            return False
        return self.clear(ch, tgt)
    def blind_clear_search(self, ch, P, c, cr):
        if self.err or cr > self.prm.R_BLIND or len(P) < 3:
            return False
        s = self.prm.blindStep
        need = cr + s / math.sqrt(3.0)
        nring = int(math.ceil(need / s)) + 1
        c = np.asarray(c, dtype=float)
        pts = []
        for j in range(-nring, nring + 1):
            oy = s * math.sqrt(3.0) / 2.0 * j
            for i in range(-nring, nring + 1):
                ox = s * (i + (0.5 if (j & 1) else 0.0))
                q = c + np.array([ox, oy])
                if np.linalg.norm(q) <= self.prm.R0 + s and np.linalg.norm(q - c) <= need:
                    pts.append(q)
        pts.sort(key=lambda q: float(np.linalg.norm(q - np.asarray(self.CL.pos))))
        tried = self._blindTried[ch]
        used = 0
        for q in pts:
            if any(np.linalg.norm(q - q0) < 5.0 for q0 in tried):
                continue
            tried.append(q)
            used += 1
            if used > self.prm.blindMax:
                break
            if self.clear(ch, q):
                return True
            if self.err:
                return False
        return False
    def _relink(self, ch, pos, brg):
        v = np.array([-math.sin(math.radians(brg)), math.cos(math.radians(brg))])
        self.relaunch += 1
        sgn = 2 * (self.relaunch % 2) - 1
        cands = [np.asarray(pos) + 300.0 * v * sgn, np.asarray(pos) - 300.0 * v * sgn]
        if self.OBS[ch]:
            o0 = self.OBS[ch][-1]
            cands.append(np.array([o0[0], o0[1]], dtype=float))
        for cand in cands:
            res, brg2 = self.measure(ch, cand)
            if self.err:
                return None
            if res == "near":
                self.clear_near(ch)
                return None
            if res == "direction":
                return cand, brg2, self.prm.RHO_MAX
        self.err = "cannot reacquire direction after clear failure"
        return None
    def halve(self, ch, pos, brg, bound):
        pos = np.asarray(pos, dtype=float)
        for step in range(self.prm.maxHalve + 1):
            if self.err:
                return True
            gb = np.inf
            try:
                P = self.P_lo(ch)
                if len(P) >= 3:
                    gb = float(np.max(np.linalg.norm(P - pos, axis=1))) + self.prm.pad
            except Exception:
                pass
            if gb < bound:
                bound = gb
            if len(P) >= 3:
                try:
                    bc, br = mec_circle(P, self.prm.pad)
                    if br <= self.prm.R_BLIND:
                        if self.blind_clear_search(ch, P, bc, br):
                            return True
                        if self.err:
                            return True
                except Exception:
                    pass
            if gb <= self.prm.Rclr:
                if self.clear(ch, pos):
                    return True
                if self.err:
                    return True
                if self.relaunch >= self.prm.maxRelaunch + 2:
                    return False
                self.nBack += 1
                got = self._relink(ch, pos, brg)
                if self.err or got is None:
                    return True
                pos, brg, bound = got
                continue
            if step == self.prm.maxHalve:
                return False
            t = bound / 2.0
            tgt = pos + t * np.array([math.cos(math.radians(brg)), math.sin(math.radians(brg))])
            self.n_halve += 1
            res, brg2 = self.measure(ch, tgt)
            if self.err:
                return True
            if res == "near":
                self.clear_near(ch)
                return True
            if res == "direction":
                if self.try_refined_clear(ch):
                    return True
                pos, brg = tgt, brg2
                bound = contraction_factor(self.prm.eps) * bound + self.prm.pad
                continue
            self.backOver += 1
            self.type_judge(ch)
            bound = min(bound, 1.05 * t + self.prm.pad)
    def back_off(self, ch, pos, brg):
        self.nBack += 1
        u = np.array([math.cos(math.radians(brg)), math.sin(math.radians(brg))])
        v = np.array([-u[1], u[0]])
        dlt = self.prm.backStep[min(self.nBack, len(self.prm.backStep)) - 1]
        cand = [np.asarray(pos) + dlt * v, np.asarray(pos) - dlt * v]
        k = 0 if np.linalg.norm(np.asarray(self.CL.pos) - cand[0]) < np.linalg.norm(np.asarray(self.CL.pos) - cand[1]) else 1
        return self.measure(ch, cand[k])
    def resolve(self, ch):
        if self.CLR[ch]:
            return
        if len(self.OBS[ch]) < 2:
            self.err = "branch requires at least two bearings"
            return
        try:
            P = self.P_lo(ch)
            c, cr = mec_circle(P, self.prm.pad)
        except Exception:
            self.recover(ch)
            return
        cur = np.asarray(self.CL.pos)
        if np.linalg.norm(cur - c) + cr <= self.prm.Rclr:
            if not self.clear(ch, cur) and not self.err:
                self.recover(ch)
            return
        if cr <= self.prm.Rclr:
            if not self.clear(ch, c) and not self.err:
                self.recover(ch)
            return
        if cr <= self.prm.R_BLIND:
            if self.blind_clear_search(ch, P, c, cr):
                return
            if self.err:
                return
        if cr < self.prm.RHO_MIN - self.prm.pad:
            anc, bnd = refine_anchor(P, c, cr, cur, self.prm)
        else:
            o1 = self.OBS[ch][0]
            anc = np.array([o1[0], o1[1]]) + (self.prm.RHO_MAX / 2.0) * np.array([math.cos(math.radians(o1[2])), math.sin(math.radians(o1[2]))])
            bnd = contraction_factor(self.prm.eps) * self.prm.RHO_MAX + self.prm.pad
        res, brg = self.measure(ch, anc)
        if self.err:
            return
        if res == "near":
            self.clear_near(ch)
        elif res == "direction":
            if not self.try_refined_clear(ch) and not self.err:
                if not self.halve(ch, anc, brg, bnd) and not self.err:
                    self.recover(ch)
        else:
            self.recover(ch)
    def recover(self, ch):
        o = self.OBS[ch]
        if not o:
            self.err = "no trusted bearing to recover"
            return
        anchor = np.array([o[-1][0], o[-1][1]])
        res, brg = self.measure(ch, anchor)
        if self.err:
            return
        if res == "near":
            self.clear_near(ch)
            return
        if res == "direction":
            if self.try_refined_clear(ch) or self.err:
                return
            if self.halve(ch, anchor, brg, self.prm.RHO_MAX) or self.err:
                return
        res, brg = self.back_off(ch, anchor, o[-1][2])
        if self.err:
            return
        if res == "near":
            self.clear_near(ch)
        elif res == "direction":
            self.halve(ch, self.CL.pos, brg, self.prm.RHO_MAX)
    def resolve_target(self, ch):
        if self.err:
            return
        self.tries[ch] += 1
        if self.tries[ch] > self.prm.maxTry:
            self.err = "channel %d failed %d times" % (ch, self.prm.maxTry)
            return
        if len(self.OBS[ch]) == 1:
            if self.try_refined_clear(ch):
                return
        if len(self.OBS[ch]) >= 2:
            self.resolve(ch)
            return
        if not self.OBS[ch]:
            self.err = "target has no bearing"
            return
        try:
            sec = adaptive_second_point(self.OBS[ch], self.CL.pos, self.prm)
        except Exception:
            self.recover(ch)
            return
        res, _ = self.measure(ch, sec)
        if self.err:
            return
        if res == "near":
            self.clear_near(ch)
        elif res == "direction":
            self.resolve(ch)
        else:
            self.recover(ch)
    def opportunistic(self):
        cur = np.asarray(self.CL.pos)
        order = [self.CL.ch] + [c for c in range(1, 21) if c != self.CL.ch]
        for ch in order:
            if self.err:
                return
            if self.CLR[ch] or not self.OBS[ch] or len(self.OBS[ch]) >= 2:
                continue
            o = self.OBS[ch]
            if any(math.hypot(oo[0] - cur[0], oo[1] - cur[1]) < 150 for oo in o):
                continue
            if any(math.hypot(q[0] - cur[0], q[1] - cur[1]) <= 1e-5 for q in self.NS[ch]):
                continue
            try:
                P = localize_q4(o, self.prm)
                c, _ = mec_circle(P, self.prm.pad)
            except Exception:
                continue
            if np.linalg.norm(cur - c) >= self.prm.oppR:
                continue
            res, _ = self.measure(ch, cur)
            if self.err:
                return
            if res == "near":
                self.clear_near(ch)
            self.update_exclusions()
    def cand_center(self, ch):
        o = self.OBS[ch]
        if not o:
            return np.asarray(self.CL.pos)
        try:
            P = localize_q4(o, self.prm)
            c, _ = mec_circle(P, self.prm.pad)
            if len(o) == 1:
                A = wx = wy = 0.0
                m = len(P)
                for k in range(m):
                    a, b = P[k], P[(k + 1) % m]
                    cr = a[0] * b[1] - b[0] * a[1]
                    A += cr
                    wx += (a[0] + b[0]) * cr
                    wy += (a[1] + b[1]) * cr
                if abs(A) > 1e-8:
                    return np.array([wx / (3 * A), wy / (3 * A)])
                return c
            return c
        except Exception:
            return np.array([o[-1][0], o[-1][1]])
    def completion(self):
        found = self.found()
        cleared = sum(self.CLR)
        miss = 0
        for ch in range(1, 21):
            if self.CLR[ch] or self.EXCL[ch]:
                continue
            if found == self.prm.MAX_SRC and not self.DISC[ch]:
                continue
            if not self.DISC[ch] and all(v == 3 for v in self.VM[ch]):
                continue
            miss += 1
        cnt_ok = self.prm.MIN_SRC <= cleared <= self.prm.MAX_SRC
        complete = miss == 0 and cnt_ok
        if miss > 0:
            reason = "unfinished_channels"
        elif not cnt_ok:
            reason = "source_count_inconsistent"
        elif cleared == self.prm.MAX_SRC:
            reason = "16_sources_cleared"
        else:
            reason = "all_cleared_or_certified_empty"
        self.chk = {"complete": complete, "found": found, "cleared": cleared, "missing": miss, "reason": reason}
    def run(self):
        self.scan_point(0)
        self.Vdone[0] = True
        guard = 0
        while True:
            if self.err:
                break
            guard += 1
            if guard > 600:
                self.err = "main loop over 600 rounds"
                break
            self.update_exclusions()
            need = [False] * self.COV["n"]
            for ch in range(1, 21):
                if self.CLR[ch] or self.EXCL[ch] or self.DISC[ch]:
                    continue
                need = [need[k] or (self.VM[ch][k] == 0) for k in range(self.COV["n"])]
            names, pts = [], []
            for k in range(self.COV["n"]):
                if need[k]:
                    names.append(self.COV["name"][k])
                    pts.append(self.COV["P"][k])
            for ch in range(1, 21):
                if self.DISC[ch] and not self.CLR[ch]:
                    names.append("C%d" % ch)
                    pts.append(self.cand_center(ch))
            if not names:
                break
            order = open_route(self.CL.pos, names, pts)
            self.follow = pts[names.index(order[1])] if len(order) > 1 else None
            sel = order[0]
            k = self.COV["name"].index(sel) if sel in self.COV["name"] else None
            if k is not None:
                self.scan_point(k)
            else:
                self.resolve_target(int(sel[1:]))
                if not self.err:
                    self.opportunistic()
        self.phase = "completion_verification"
        self.update_exclusions()
        self.completion()
        return self
def _loc_error(x, y):
    gx = int(math.floor(x / 10.0))
    gy = int(math.floor(y / 10.0))
    h = (gx * 73856093) ^ (gy * 19349663)
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return (h / 0xFFFFFFFF) * 2.0 - 1.0
class MockLink(object):
    def __init__(self, seed=2000, n_src=None, dir_ratio=0.5):
        rnd = random.Random(seed)
        n = n_src or rnd.randint(10, 16)
        chans = rnd.sample(range(1, 21), n)
        self.sources = {}
        for ch in chans:
            r = 1800.0 * math.sqrt(rnd.random())
            a = rnd.uniform(0, 2 * math.pi)
            src = {"x": r * math.cos(a), "y": r * math.sin(a), "R": rnd.uniform(1000.0, 1500.0), "theta": None}
            if rnd.random() < dir_ratio:
                src["theta"] = rnd.uniform(0, 360.0)
            self.sources[ch] = src
        self.prm = Settings()
        self.tag = "mock%d" % seed
        self.reset()
        self.requests = 0
        self.retries = 0
        self.err = ""
        self.exited = False
        self.uncertain = False
    def reset(self):
        self.entered = False
        self.pos = (0.0, 0.0)
        self.ch = 1
        self.vt = 0.0
        self.moved = 0.0
        self.nMeas = 0
        self.nSw = 0
        self.nClrOK = 0
        self.nClrFail = 0
        self.remainingReal = 1200.0
        self.virtualMax = 360000.0
        self.log = {"x": [0.0], "y": [0.0], "t": [0.0], "ev": [0]}
    def _log_push(self, p, ev):
        self.log["x"].append(p[0])
        self.log["y"].append(p[1])
        self.log["t"].append(self.vt)
        self.log["ev"].append(ev)
    def enter(self):
        self.reset()
        self.entered = True
        self.tEnter = time.time()
        return {"accepted": True, "virtual_time_s": 0.0, "remaining_real_duration_s": 1200, "max_virtual_duration_s": 360000}
    def exit(self):
        self.entered = False
        self.exited = True
        return {"accepted": True, "virtual_time_s": self.vt, "exit_reason": "user_exit"}
    def _in_sector(self, np_, src):
        if src["theta"] is None:
            return True
        b = math.degrees(math.atan2(src["y"] - np_[1], src["x"] - np_[0])) % 360
        d = abs((b - src["theta"] + 180) % 360 - 180)
        return d <= 90.0 + 1e-9
    def measure(self, p, ch):
        self.requests += 1
        np_ = (float(p[0]), float(p[1]))
        move_t = math.hypot(np_[0] - self.pos[0], np_[1] - self.pos[1]) / 5.0
        sw = 0 if ch == self.ch else 1
        self.vt += move_t + sw + 5.0
        self.moved += math.hypot(np_[0] - self.pos[0], np_[1] - self.pos[1])
        self.pos = np_
        self.ch = ch
        self.nMeas += 1
        src = self.sources.get(ch)
        d = math.hypot(np_[0] - src["x"], np_[1] - src["y"]) if src else 1e18
        if src is not None and d <= 5.0 and self._in_sector(np_, src):
            res, brg = "near", 0.0
        elif src is not None and d <= src["R"] and self._in_sector(np_, src):
            ang = math.degrees(math.atan2(src["y"] - np_[1], src["x"] - np_[0])) % 360
            brg = (ang + _loc_error(np_[0], np_[1])) % 360
            res = "direction"
        else:
            res, brg = "no_signal", 0.0
        self._log_push(np_, 1)
        return res, brg
    def clear(self, p, ch):
        self.requests += 1
        np_ = (float(p[0]), float(p[1]))
        move_t = math.hypot(np_[0] - self.pos[0], np_[1] - self.pos[1]) / 5.0
        self.vt += move_t
        self.moved += math.hypot(np_[0] - self.pos[0], np_[1] - self.pos[1])
        self.pos = np_
        src = self.sources.get(ch)
        d = math.hypot(np_[0] - src["x"], np_[1] - src["y"]) if src else 1e18
        if src is not None and d <= 20.0:
            self.vt += 5.0
            del self.sources[ch]
            self.nClrOK += 1
            ok = True
        else:
            self.vt += 3.0
            self.nClrFail += 1
            ok = False
        self._log_push(np_, 2 if ok else 3)
        return ok
    def dump_log(self):
        return ""
def plot_q4(state, img_path, title_tag="online"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, Wedge, Polygon
    from matplotlib.collections import LineCollection
    prm, cl, cov = state.prm, state.CL, state.COV
    plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei"]
    plt.rcParams["axes.unicode_minus"] = False
    fig, ax = plt.subplots(figsize=(11.2, 8.6))
    ax.set_aspect("equal")
    ax.set_facecolor("#fcfcfe")
    th = np.linspace(0, 2 * np.pi, 361)
    ax.plot(prm.R0 * np.cos(th), prm.R0 * np.sin(th), ls="--", color="#2e364d", lw=1.3)
    arena = Circle((0, 0), prm.R0, fill=False, ec="none")
    ax.add_patch(arena)
    for sx, sy in prm.STA:
        d = Circle((sx, sy), prm.RHO_MIN, fc="#5d99eb", ec="none", alpha=0.07, zorder=1)
        ax.add_patch(d)
        d.set_clip_path(arena)
    CP = np.asarray(cov["P"])
    ax.plot(CP[:, 0], CP[:, 1], marker="s", ms=4.5, ls="none", mfc="none", mec="#8c93ad", mew=0.8, zorder=2)
    STA = np.asarray(prm.STA)
    ax.plot(STA[:, 0], STA[:, 1], marker="^", ms=10, ls="none", mfc="white", mec="#73788c", mew=1.5, zorder=4)
    xs, ys, ts = cl.log["x"], cl.log["y"], cl.log["t"]
    if len(xs) > 1:
        pts = np.column_stack([xs, ys])
        segs = np.column_stack([pts[:-1], pts[1:]]).reshape(-1, 2, 2)
        lc = LineCollection(segs, cmap="plasma", lw=2.0, zorder=3, alpha=0.85)
        lc.set_array(np.asarray(ts[1:]))
        ax.add_collection(lc)
        ev = np.asarray(cl.log["ev"])
        xx, yy = np.asarray(xs), np.asarray(ys)
        ax.plot(xx[ev == 1], yy[ev == 1], marker="o", ms=4, ls="none", mfc="white", mec="#336bdb", zorder=4)
        ax.plot(xx[ev == 2], yy[ev == 2], marker="p", ms=11, ls="none", mfc="#21a05c", mec="#136b3d", zorder=5)
        ax.plot(xx[ev == 3], yy[ev == 3], marker="x", ms=8, ls="none", color="#d4333c", mew=1.4, zorder=5)
    n_sec = 0
    for ch in range(1, 21):
        if not state.OBS[ch]:
            continue
        try:
            P = localize_q4(state.OBS[ch], prm)
            cc, cr = mec_circle(P, prm.pad)
        except Exception:
            continue
        if state.CLR[ch] and not any(math.isnan(v) for v in state.CLRPOS[ch]):
            p = np.asarray(state.CLRPOS[ch])
        elif len(P) >= 3:
            p = cc
        else:
            continue
        is_dir = state.TYP[ch] == 1 and not any(math.isnan(v) for v in state.THETA[ch])
        rr = 0.18 * prm.R0
        if is_dir:
            lo, lo2 = state.THETA[ch]
            width = (lo2 - lo) % 360.0
            if width <= 0 or width > 180:
                width = 180.0
            if 1 < width < 359.5:
                ax.add_patch(Wedge((p[0], p[1]), rr, lo, lo + width, fc="#d9731a", ec="#a8520c", lw=1.0, alpha=0.22 + 0.3 * int(state.CLR[ch]), zorder=4))
                am = math.radians(lo + width / 2.0)
                ax.plot([p[0], p[0] + rr * math.cos(am)], [p[1], p[1] + rr * math.sin(am)], color="#a8520c", lw=1.1, zorder=4)
                n_sec += 1
            ax.plot(p[0], p[1], marker="o", ms=10, ls="none", mfc=("#d9731a" if state.CLR[ch] else "white"), mec="#d9731a", mew=1.5, zorder=6)
            ax.text(p[0] + 26, p[1] - 26, "ch%d dir" % ch, fontsize=8.5, color="#a8520c", weight="bold", zorder=6)
        else:
            ax.plot(p[0], p[1], marker="o", ms=11, ls="none", mfc=("#338dd9" if state.CLR[ch] else "white"), mec="#338dd9", mew=1.5, zorder=6)
        if state.CLR[ch]:
            ax.add_patch(Circle((p[0], p[1]), 20, fc="none", ec="#21a05c", lw=1.3, alpha=0.6, zorder=5))
            if len(P) >= 3:
                tt = np.linspace(0, 2 * np.pi, 181)
                ax.plot(cc[0] + cr * np.cos(tt), cc[1] + cr * np.sin(tt), ls="--", color="#8c5bd9", lw=1.3, zorder=5)
        else:
            ax.plot(p[0], p[1], marker="x", ms=9, ls="none", color="#d4333c", mew=1.6, zorder=6)
    ax.plot(0, 0, marker="o", ms=12, ls="none", mfc="#ffed8c", mec="#282a33", mew=2.0, zorder=7)
    ax.text(70, 70, "start O", fontsize=10.5, weight="bold", color="#40434f")
    LL = prm.R0 + 300
    ax.set_xlim(-LL, LL)
    ax.set_ylim(-LL, LL)
    ax.set_xticks(range(-1800, 1801, 600))
    ax.set_yticks(range(-1800, 1801, 600))
    ax.grid(True, alpha=0.12)
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    n_clr = state.chk["cleared"]
    n_excl = sum(1 for e in state.EXCL if e)
    ax.set_title("Q4 %s | cleared %d excluded %d | vt %.0f s, %.1f s/src | dir sectors %d" % (title_tag, n_clr, n_excl, cl.vt, cl.vt / max(n_clr, 1), n_sec), fontsize=12, weight="bold", color="#22242e")
    fig.tight_layout()
    fig.savefig(img_path, dpi=170)
    plt.close(fig)
    return img_path
def save_result(state, out_dir, tag, mode_name="online", plot=True):
    os.makedirs(out_dir, exist_ok=True)
    cl = state.CL
    nd, nu = state.type_stat()
    txt = os.path.join(out_dir, "result_%s.txt" % tag)
    lines = [
        "Q4 result (%s, %s)" % (tag, mode_name),
        "fault: %r" % state.err,
        "cleared: %d excluded: %d" % (state.chk["cleared"], sum(1 for e in state.EXCL if e)),
        "virtual time: %.1f s" % cl.vt,
        "avg time: %.1f s/src" % (cl.vt / max(state.chk["cleared"], 1)),
        "total mileage: %.0f m" % cl.moved,
        "measurements: %d" % cl.nMeas,
        "clears: %d" % cl.nClrOK,
        "certified dir: %d no evidence: %d" % (nd, nu),
        "requests: %d (retries %d)" % (cl.requests, cl.retries),
        "summary: %r" % {"cleared": state.chk["cleared"], "found": state.chk["found"], "missing": state.chk["missing"], "halve": state.n_halve, "certified": state.cert, "backOver": state.backOver, "relaunch": state.relaunch, "nBack": state.nBack, "complete": state.chk["complete"], "err": state.err},
    ]
    with open(txt, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    img = os.path.join(out_dir, "path_%s.jpg" % tag)
    if plot:
        try:
            plot_q4(state, img, "drill" if "drill" in mode_name else "online")
        except Exception as e:
            print("  plot failed (does not affect result): %s" % e)
    return txt, img
def run_one(link, prm, cov, cs):
    st = State(link, prm, cov, cs)
    st.run()
    return st
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--robot-id", default="***")
    ap.add_argument("--host", default="http://127.0.0.1:2026")
    ap.add_argument("--wait-min", type=float, default=5.0)
    ap.add_argument("--no-wait", action="store_true")
    ap.add_argument("--no-memo", action="store_true")
    ap.add_argument("--no-early-exclude", action="store_true")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--start", type=int, default=2000)
    ap.add_argument("--dir-ratio", type=float, default=0.5)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    prm = Settings()
    prm.waitS = int(args.wait_min * 60)
    prm.memo = not args.no_memo
    prm.early_exclude = not args.no_early_exclude
    prm.verbose = not args.quiet
    cov = cover_set(prm)
    cs = cover_check(cov, prm)
    if args.offline:
        import statistics
        rows = []
        for seed in range(args.start, args.start + args.seeds):
            link = MockLink(seed=seed, dir_ratio=args.dir_ratio)
            n_true = len(link.sources)
            n_dir = sum(1 for s in link.sources.values() if s["theta"] is not None)
            st = run_one(link, prm, cov, cs)
            try:
                link.exit()
            except Exception:
                pass
            r = {"seed": seed, "n_true": n_true, "n_dir_true": n_dir, "cleared": st.chk["cleared"], "missing": st.chk["missing"], "vt": link.vt, "moved": link.moved, "meas": link.nMeas, "req": link.requests, "cert_dir": st.type_stat()[0], "complete": st.chk["complete"], "err": st.err}
            rows.append(r)
            print("seed %d: true=%2d(dir%2d) clr=%2d miss=%2d vt=%8.1f mileage=%6.0f meas=%3d req=%3d cert_dir=%2d %s" % (seed, n_true, n_dir, r["cleared"], r["missing"], link.vt, link.moved, link.nMeas, link.requests, r["cert_dir"], st.err or ""))
        vt = [r["vt"] for r in rows]
        miss = sum(r["missing"] for r in rows)
        print("\n=== Q4 solver (offline %d games, dir ratio %.0f%%) ===" % (len(rows), args.dir_ratio * 100))
        print("  mean vt %.1f s median %.1f s std %.1f s" % (statistics.mean(vt), statistics.median(vt), statistics.pstdev(vt)))
        print("  mean per src %.1f s mean mileage %.0f m mean req %.1f" % (statistics.mean(r["vt"] / max(r["cleared"], 1) for r in rows), statistics.mean(r["moved"] for r in rows), statistics.mean(r["req"] for r in rows)))
        print("  total unfinished %d, unfinished games %d/%d, complete %d/%d" % (miss, sum(1 for r in rows if not r["complete"]), len(rows), sum(1 for r in rows if r["complete"]), len(rows)))
        return
    print("\n==== Q4 online (mixed omni + directional) ====")
    print("  team %s" % args.robot_id)
    print("  host %s" % args.host)
    print("  R0=%.0f m; rho in [%.0f,%.0f] m; dir coverage = dir +/-90 deg (incl)" % (prm.R0, prm.RHO_MIN, prm.RHO_MAX))
    print("  cert threshold %.2f m; clear radius %.0f m; bearing err +/-%.2f deg; kappa=%.5f; max steps %d" % (prm.Rclr, prm.CLEAR_R, prm.eps, contraction_factor(prm.eps), prm.maxHalve))
    print("  coverage set V: %d points (7 stations + inner %d r=%.0f + outer %d r=%.0f)" % (cov["n"], prm.innerN, prm.innerR, prm.outerN, prm.outerR))
    print("  coverage check: %d samples, max gap %.1f deg (<180), failed samples %d" % (cs["n"], cs["maxGap"], cs["nFail"]))
    print("  please start Q4 drill test in simulator first, wait 5s countdown.")
    cl = NetClient(args.robot_id, args.host, prm, tag=time.strftime("%H%M%S") + str(random.randint(0, 998)))
    if not args.no_wait:
        cl.wait_open()
    t0 = time.time()
    cl.enter()
    st = run_one(cl, prm, cov, cs)
    el = time.time() - t0
    if not cl.exited and not cl.uncertain:
        try:
            cl.exit()
        except Exception as e:
            print("  /exit failed: %s" % e)
    elif cl.uncertain:
        print("  uncertain requests exist; do not send new actions; please abort manually.")
    nd, nu = st.type_stat()
    print("\nResult: cleared %d; avg time %.1f s/src; runtime %.1f s (vt %.1f s)" % (st.chk["cleared"], cl.vt / max(st.chk["cleared"], 1), el, cl.vt))
    print("  aux: found %d excluded %d coverage %d/%d | mileage %.0f m meas %d freq-switch %d cert-clear %d halve %d backOver %d relaunch %d nBack %d" % (st.chk["found"], sum(1 for e in st.EXCL if e), sum(st.Vdone), len(st.Vdone), cl.moved, cl.nMeas, cl.nSw, st.cert, st.n_halve, st.backOver, st.relaunch, st.nBack))
    print("  type judge (cert): dir %d, no evidence %d" % (nd, nu))
    print("  requests %d (retries %d), remaining real time ~ %.0f s" % (cl.requests, cl.retries, max(0, cl.remainingReal - (time.time() - cl.tEnter))))
    if st.err:
        print("  strategy aborted: %s" % st.err)
    if st.chk["complete"]:
        print("  completeness check passed (%s)" % st.chk["reason"])
    else:
        print("  completeness check failed (%s): missing %d channels" % (st.chk["reason"], st.chk["missing"]))
    print("  please record case code from simulator.")
    cl.dump_log()
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "q4_output")
    save_result(st, out_dir, time.strftime("%Y%m%d_%H%M%S"))
if __name__ == "__main__":
    main()    