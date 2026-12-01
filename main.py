#!/usr/bin/env python3
"""Vibration trend classification and onset estimation.

Reads one JSON line {"timestamps": [...], "values": [...]} from a .in file
in MAKEFUN_INPUT_DIR (default /input) and writes one JSON line
{"label": ..., "onset_time": ...} to the .out file with the same stem in
MAKEFUN_OUTPUT_DIR (default /output). Python 3.13, standard library only.

Method (log-amplitude domain, robust medians throughout):
  * floor readings (inactive periods) are far below the active level and
    are removed for the active-set rules; a gradual ramp is rescued by a
    chain-restore so a genuine rise is never eaten as floor;
  * rules A/B/C of the brief are applied literally on the active set;
  * the trend is a running median of log values; changes are judged from
    early vs late level, peak vs end (spike), transition width and a
    two-model (step vs ramp) SSE comparison; onset is the fitted
    breakpoint (step/ramp) or the start of the elevated run (spike).
"""
import json
import math
import os
from bisect import bisect_left
from statistics import median

THR_MIN = 0.06      # minimum clear departure, dex (log10 ratio ~1.15)
FLOOR_FRAC = 0.2    # floor reading < this x global median
CHAIN_FRAC = 3.0    # chain-restore adjacency ratio
GLITCH_DEX = 0.35   # isolated deviation that marks a glitch


def med(a):
    return median(a) if a else 0.0


def run_median(y, w=7):
    h = w // 2
    n = len(y)
    return [med(y[max(0, i - h):min(n, i + h + 1)]) for i in range(n)]


def slide_stats(y, w=15, q=0.5):
    """Trailing-window q-quantile series, one linear pass.

    A high quantile (q=0.85) tracks the dominant (upper) operating level
    when a series alternates between two levels; the median alone would
    sit on whichever level happens to be the local majority. Trailing
    (not centred) so that on a rising ramp the level never sits above
    the current reading.
    """
    from bisect import insort
    sw = []
    out = []
    for i, v in enumerate(y):
        insort(sw, v)
        if i >= w:
            sw.pop(bisect_left(sw, y[i - w]))
        out.append(sw[int(q * (len(sw) - 1))])
    return out


def prefix(a):
    p = [0.0]
    for x in a:
        p.append(p[-1] + x)
    return p


def sse_const(ps, ps2, i, j):
    n = j - i
    if n <= 0:
        return 0.0
    s = ps[j] - ps[i]
    return max(0.0, (ps2[j] - ps2[i]) - s * s / n)


def sse_lin(pt, pt2, ps, pts, ps2, i, j):
    n = j - i
    if n < 2:
        return sse_const(ps, ps2, i, j)
    st = pt[j] - pt[i]
    stt = pt2[j] - pt2[i]
    sy = ps[j] - ps[i]
    sty = pts[j] - pts[i]
    den = n * stt - st * st
    if den <= 1e-12:
        return sse_const(ps, ps2, i, j)
    b = (n * sty - st * sy) / den
    a = (sy - b * st) / n
    return max(0.0, (ps2[j] - ps2[i]) - a * sy - b * sty)


def lin_slope(pt, pt2, ps, pts, i, j):
    """Slope of the least-squares line over [i, j), or 0.0."""
    n = j - i
    if n < 2:
        return 0.0
    st = pt[j] - pt[i]
    stt = pt2[j] - pt2[i]
    sy = ps[j] - ps[i]
    sty = pts[j] - pts[i]
    den = n * stt - st * st
    if den <= 1e-12:
        return 0.0
    return (n * sty - st * sy) / den


def flag_glitches(y):
    """Isolated reading far from both neighbouring levels (sides agree)."""
    gl = [False] * len(y)
    for i in range(len(y)):
        lo = y[max(0, i - 3):i]
        hi = y[i + 1:i + 4]
        if len(lo) >= 2 and len(hi) >= 2:
            ml, mh = med(lo), med(hi)
            if abs(ml - mh) < 0.15 and abs(y[i] - ml) > GLITCH_DEX \
                    and abs(y[i] - mh) > GLITCH_DEX:
                gl[i] = True
    return gl


def classify(t, v):
    n = len(t)
    if n < 4:
        return "insufficient_data", None
    g = med(v)
    active = [v[i] >= FLOOR_FRAC * g for i in range(n)]
    # Chain-restore: a removed reading that is within CHAIN_FRAC of an
    # adjacent active reading is part of a gradual ramp, not floor.
    for _ in range(20):
        changed = False
        for i in range(n):
            if active[i]:
                continue
            for j in (i - 1, i + 1):
                if 0 <= j < n and active[j] and v[i] * CHAIN_FRAC >= v[j] \
                        and v[i] > 0:
                    active[i] = True
                    changed = True
                    break
        if not changed:
            break
    ta = [t[i] for i in range(n) if active[i]]
    va = [v[i] for i in range(n) if active[i]]
    # Majority-floor rescue: when the active values split into two
    # clusters separated by >1 dex, the upper cluster is small, and the
    # lower cluster's readings interleave in time with it (scattered
    # active readings among floor, not a step up), the lower cluster is
    # floor and rule A applies to the upper cluster alone.
    if len(va) >= 15:
        lg = sorted(math.log10(max(x, 1e-9)) for x in va)
        gi = max(range(len(lg) - 1), key=lambda i: lg[i + 1] - lg[i])
        if lg[gi + 1] - lg[gi] > 1.0:
            cut = 10 ** ((lg[gi] + lg[gi + 1]) / 2.0)
            hi_i = [i for i in range(len(va)) if va[i] >= cut]
            lo_i = [i for i in range(len(va)) if va[i] < cut]
            if len(hi_i) < 15 and len(lo_i) >= 15 and lo_i \
                    and hi_i and ta[lo_i[-1]] > ta[hi_i[0]] + 7.0:
                return "insufficient_data", None
    # Rule A: fewer than 15 active readings.
    if len(ta) < 15:
        return "insufficient_data", None
    # Rule B: active span under 14 days.
    if ta[-1] - ta[0] < 14.0:
        return "insufficient_data", None

    y = [math.log10(max(x, 1e-9)) for x in va]
    gl = flag_glitches(y)
    ci = [i for i in range(len(y)) if not gl[i]]
    tc = [ta[i] for i in ci]
    yc = [y[i] for i in ci]
    s = run_median(yc)
    # Two operating levels: drop readings far below the upper level when
    # that level is locally stable. The upper level is a trailing 85th
    # percentile, so on a rising ramp it never sits above the current
    # reading; the stability guard additionally protects the recovery
    # readings right after a spike, when the trailing level still holds
    # the spike.
    hi = slide_stats(yc, 21, 0.85)
    n = len(yc)
    low = [yc[i] < hi[i] - 0.30 and
           abs(hi[min(i + 5, n - 1)] - hi[max(i - 5, 0)]) < 0.25
           for i in range(n)]
    keep = [i for i in range(n) if not low[i]]
    if len(keep) >= 15:
        tc = [tc[i] for i in keep]
        yc = [yc[i] for i in keep]
        s = run_median(yc)
    # Long-window smooth for level estimates: a 15-wide median sits on the
    # dominant operating level and ignores brief transients. Centred
    # (the trailing series shifted by half a window) so the first
    # windows are not poisoned by a low band at the very start.
    _m15 = slide_stats(yc, 15, 0.5)
    s15 = [_m15[min(i + 7, len(yc) - 1)] for i in range(len(yc))]
    span = tc[-1] - tc[0]
    base = med([s15[i] for i in range(len(s)) if tc[i] <= tc[0] + 0.2 * span])
    end = med([s15[i] for i in range(len(s)) if tc[i] >= tc[-1] - 0.2 * span])
    # Noise from same-level successive differences (immune to level jumps
    # between operating levels, which would inflate a residual MAD).
    diffs = [abs(yc[i + 1] - yc[i]) for i in range(len(yc) - 1)
             if abs(yc[i + 1] - yc[i]) < 0.2]
    noise = (1.4826 * med(diffs) / math.sqrt(2.0)) if diffs else 0.0
    thr = max(THR_MIN, 1.2 * noise)
    d = end - base
    # Peak from a short-window median: a sparse spike (few readings) is
    # diluted by a 7-wide median and would be missed entirely.
    peak = max(run_median(yc, 3))

    def confirmed(onset_idx):
        """Confirmation: >=6 pre readings spanning >=10d, >=7 at/after
        onset spanning >=14d (on the cleaned active set)."""
        pre = [tc[i] for i in range(onset_idx)]
        post = [tc[i] for i in range(onset_idx, len(tc))]
        return len(pre) >= 6 and len(post) >= 7 \
            and pre[-1] - pre[0] >= 10.0 and post[-1] - post[0] >= 14.0

    def onset_mid(k):
        if k <= 0:
            return tc[0]
        if k >= len(tc):
            return tc[-1]
        return (tc[k - 1] + tc[k]) / 2.0

    # --- spike: big peak, clear fall from the peak, end near base -------
    # The fall from the peak must be substantial (a step's brief
    # overshoot plus a restart transient can look like a small spike).
    if peak - base >= thr and (peak - end) >= max(0.13, 0.4 * (peak - base)) \
            and (end - base) < 0.75 * (peak - base):
        lvl = base + 0.5 * (peak - base)
        # elevated run on raw values, tolerating up to 2 dipped readings
        a = None
        for i in range(len(yc)):
            if yc[i] > lvl and any(j < len(yc) and yc[j] > lvl
                                   for j in (i + 1, i + 2)):
                a = i
                break
        if a is not None:
            b, dips, cnt = a, 0, 0
            for i in range(a, len(yc)):
                if yc[i] > lvl:
                    b, cnt, dips = i, cnt + 1, 0
                else:
                    dips += 1
                    if dips > 2:
                        break
            span_ab = tc[b] - tc[a]
            if cnt >= 4 and span_ab >= 2.0 and (cnt >= 6 or span_ab >= 3.0) \
                    and confirmed(a):
                # A restart transient decays from the start; a spike
                # holds its elevation. Reject a fast-decaying short run.
                el = [yc[i] for i in range(a, b + 1) if yc[i] > lvl]
                ok = True
                if len(el) >= 4 and span_ab < 4.0:
                    h = len(el) // 2
                    if med(el[:h]) - med(el[h:]) > 0.07:
                        ok = False
                if ok:
                    return "spike_recovery", onset_mid(a)

    # --- sustained change: step vs rise ---------------------------------
    if d >= thr:
        # Breakpoint fits in LINEAR space: a genuine rise is linear in
        # value, so in log space it looks concave and a log-linear fit
        # starts too early. (dev-1: log fit gave 31.0, true onset 42.1.)
        sl = [10.0 ** x for x in s]
        ps, ps2 = prefix(sl), prefix([x * x for x in sl])
        pt, pt2 = prefix(tc), prefix([x * x for x in tc])
        pts = prefix([tc[i] * sl[i] for i in range(len(sl))])
        cands = []
        for k in range(1, len(s)):
            pre = tc[:k]
            post = tc[k:]
            if len(pre) >= 6 and len(post) >= 7 \
                    and pre[-1] - pre[0] >= 10.0 \
                    and post[-1] - post[0] >= 14.0:
                cands.append(k)
        if cands:
            stride = max(1, len(cands) // 200)
            grid = cands[::stride]
            best_step = min(grid, key=lambda k: sse_const(ps, ps2, 0, k)
                            + sse_const(ps, ps2, k, len(s)))
            sse_s = sse_const(ps, ps2, 0, best_step) \
                + sse_const(ps, ps2, best_step, len(s))
            best_ramp = min(grid, key=lambda k: sse_const(ps, ps2, 0, k)
                            + sse_lin(pt, pt2, ps, pts, ps2, k, len(s)))
            sse_r = sse_const(ps, ps2, 0, best_ramp) \
                + sse_lin(pt, pt2, ps, pts, ps2, best_ramp, len(s))
            # Transition width and crossings, searched only around the
            # fitted breakpoint, so a brief early transient (which also
            # crosses the low threshold) cannot stretch the width and
            # masquerade as a slow rise.
            b0 = tc[best_step]
            lo10, lo20, hi80 = base + 0.1 * d, base + 0.2 * d, base + 0.8 * d
            win = (b0 - 0.25 * span, b0 + 0.25 * span)

            def cross(level, start):
                for i in range(start, len(s)):
                    if not (win[0] <= tc[i] <= win[1]):
                        continue
                    if s[i] >= level and all(
                            s[j] >= level
                            for j in range(i, min(len(s), i + 2))):
                        return i
                return None

            i10 = cross(lo10, 0)
            i20 = cross(lo20, 0)
            i80 = cross(hi80, i20) if i20 is not None else None
            width = (tc[i80] - tc[i20]) if (i20 is not None
                                             and i80 is not None) else span
            # End slope measured only AFTER the transition (past the 80%
            # crossing), so the step itself cannot look like a rise.
            t_end = tc[i80] if i80 is not None else tc[-1] - 0.15 * span
            t_end = max(t_end, tc[-1] - 0.15 * span)
            q = [i for i in range(len(s)) if tc[i] >= t_end]
            if len(q) >= 3:
                mq = len(q)
                mt = sum(tc[i] for i in q) / mq
                ms = sum(s[i] for i in q) / mq
                den = sum((tc[i] - mt) ** 2 for i in q)
                slope = sum((tc[i] - mt) * (s[i] - ms) for i in q) / den \
                    if den > 0 else 0.0
                end_rise = slope * (tc[q[-1]] - tc[q[0]])
            else:
                end_rise = 0.0
            # The ramp model's edge over the step model on a clean step
            # is only the median smear over the transition (ratio ~1.5),
            # while a real rise beats it by much more.
            is_rise = sse_s > 2.0 * sse_r or width > 0.35 * span \
                or end_rise > max(0.35 * d, 0.06)
            k = best_ramp if is_rise else best_step
            # Local kink refinement in LOG space (homoscedastic noise):
            # the global fit is biased by slow pre-onset drift, so
            # re-fit on a short window around the approximate onset.
            # Score by type: a step maximises the level change (SSE
            # reduction of the split), a rise maximises the slope change
            # (post-slope minus pre-slope) -- a reduction score would
            # drift late along a rise, where the values vary most.
            # Windows: pure index windows for a step (so a gap at the
            # onset cannot starve the pre-window), time-capped windows
            # for a rise (slope needs a real time base).
            qs, qs2 = prefix(s), prefix([x * x for x in s])
            qts = prefix([tc[i] * s[i] for i in range(len(s))])
            b0 = tc[k]
            best_k, best_sc = k, None
            for i in range(bisect_left(tc, b0 - 0.25 * span),
                           bisect_left(tc, b0 + 0.25 * span)):
                if is_rise:
                    p0 = max(i - 12, bisect_left(tc, tc[i] - 18.0))
                    p1 = min(i + 14, bisect_left(tc, tc[i] + 18.0))
                else:
                    p0 = max(0, i - 8)
                    p1 = min(len(s), i + 10)
                if i - p0 < 3 or p1 - i < 4:
                    continue
                if is_rise:
                    sc = lin_slope(pt, pt2, qs, qts, i, p1) \
                        - lin_slope(pt, pt2, qs, qts, p0, i)
                else:
                    sse_two = sse_const(qs, qs2, p0, i) \
                        + sse_const(qs, qs2, i, p1)
                    sc = (sse_const(qs, qs2, p0, p1) - sse_two) / (p1 - p0)
                if best_sc is None or sc > best_sc:
                    best_k, best_sc = i, sc
            if confirmed(best_k):
                k = best_k
            # Guard (steps only): the level just before the onset must
            # still be the baseline. Otherwise an early unconfirmed step
            # has been absorbed into the pre-segment and the change is
            # not confirmed at this onset. Index-based, so a gap at the
            # onset does not hide the pre-step readings.
            if not is_rise:
                pre_w = [s[i] for i in range(max(0, k - 6), k)]
                if len(pre_w) >= 3 and med(pre_w) - base > 0.5 * d:
                    k = None
            if k is not None and confirmed(k):
                onset = onset_mid(k)
                if not is_rise:
                    # Mid-ramp test: if the level was already rising
                    # through the 12 days before the kink, the kink sits
                    # mid-ramp, not at its start. Then extrapolate the
                    # local ramp line back to the baseline level.
                    pre_i = [i for i in range(len(s))
                             if tc[k] - 12.0 <= tc[i] < tc[k]]
                    if len(pre_i) < 4:
                        pre_i = list(range(max(0, k - 8), k))
                    if len(pre_i) >= 4:
                        h = len(pre_i) // 2
                        if med([s[i] for i in pre_i[h:]]) \
                                - med([s[i] for i in pre_i[:h]]) > 0.05:
                            w = [i for i in range(len(s))
                                 if tc[k] - 6.0 <= tc[i] <= tc[k] + 6.0]
                            if len(w) >= 4:
                                m = lin_slope(pt, pt2, qs, qts,
                                              w[0], w[-1] + 1)
                                if m > 0:
                                    t_star = tc[k] + (base - s[k]) / m
                                    if tc[0] <= t_star < tc[k]:
                                        onset = t_star
                return ("sustained_rise" if is_rise else "step_stable",
                        onset)

    # --- rule C: clear departure only at the very end, 2-5 readings ----
    if _rule_c(ta, y, gl, base, thr, tc, s, span):
        return "insufficient_data", None
    return "no_change", None


def _rule_c(ta, y, gl, base, thr, tc, s, span):
    # elevated tail on raw active values, skipping glitches
    j = len(ta) - 1
    cnt = 0
    first_tail = None
    while j >= 0:
        if gl[j]:
            j -= 1
            continue
        if y[j] > base + thr:
            cnt += 1
            first_tail = j
            j -= 1
        else:
            break
    if not (2 <= cnt <= 5) or first_tail is None or first_tail == 0:
        return False
    # not a return to an earlier high regime: compare with the highest
    # sustained level held in the first 70% of the series
    early = [s[i] for i in range(len(s)) if tc[i] <= tc[0] + 0.7 * span]
    emax = max((med(early[i:i + 10]) for i in range(0, len(early), 10)),
               default=base)
    tail_lvl = med([y[i] for i in range(first_tail, len(y))
                    if not gl[i]])
    if tail_lvl < emax + thr:
        return False
    last_pre = first_tail - 1
    mid = (ta[last_pre] + ta[first_tail]) / 2.0
    return ta[-1] - mid < 7.0


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    ins = sorted(f for f in os.listdir(in_dir) if f.endswith(".in"))
    if not ins:
        return
    name = ins[0]
    with open(os.path.join(in_dir, name), "r", encoding="utf-8") as fh:
        data = json.load(fh)
    t = [float(x) for x in data["timestamps"]]
    v = [float(x) for x in data["values"]]
    label, onset = classify(t, v)
    if label in ("sustained_rise", "step_stable", "spike_recovery"):
        if onset is None or not math.isfinite(onset):
            onset = t[0]
        onset = min(max(onset, t[0]), t[-1])
    else:
        onset = None
    os.makedirs(out_dir, exist_ok=True)
    stem = name[:-3]
    with open(os.path.join(out_dir, stem + ".out"), "w",
              encoding="utf-8") as fh:
        fh.write(json.dumps({"label": label, "onset_time": onset}) + "\n")


if __name__ == "__main__":
    main()
