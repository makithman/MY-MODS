#!/usr/bin/env python3
"""
apply_drift_mod.py - apply the Chaser drift package to any Assetto Corsa car.

What it changes (tune the numbers in the SETTINGS block below):
  1. Steering angle kit: the SAME steering as the reference car
     STEER_REF_CAR ($30_gravygarage_street_s13_tim_drift): its STEER_LOCK,
     STEER_RATIO and FFB, and its front-wheel angle at full lock (about 76 deg),
     measured from its own geometry.  Each car's front tie rod is moved in or
     out so both front wheels reach about the same angle (near-parallel
     steer), and LINEAR_STEER_ROD_RATIO is fitted so the wheels reach that
     angle - more lock or less, whatever the car had.  It never goes past
     STEER_LIMIT_FRACTION of the point where the steering arm would flip over
     centre, and never turns either wheel past MAX_WHEEL_DEG.
  2. Rear tyres. Sideways grip (DY0, DY1, DY_REF) x REAR_LATERAL_GRIP_SCALE
     on every rear compound. Forward grip (DX) is not touched, so
     straight-line traction stays the same.
  3. Diff. Lock under power raised to at least DIFF_POWER_MIN.
  4. Rear anti-roll bar x REAR_ARB_SCALE.
  5. Gearing. Copied from a reference car (default: the VDC S13): gear
     ratios, final drive, and the gear / final-drive options in the setup menu.
  6. Renames data.acd to data.acd.bak so the game loads the edited data folder.

The first run copies the untouched data folder to <car>\\data_backup_original.
Every later run starts again from that backup, so running it twice does not
stack the changes, and you can change a setting below and simply re-run.

Usage (the path can be the car folder or its data folder):
  python apply_drift_mod.py "...\\content\\cars\\<car>\\data"
  python apply_drift_mod.py "<path>" --dry-run       show changes, write nothing
  python apply_drift_mod.py "<path>" --no-gearing    skip the gearing copy
  python apply_drift_mod.py "<path>" --gearing-from "...\\<other car>\\data"
  python apply_drift_mod.py "<path>" --restore       put the original car back

Note: online servers check car files, so a modded car will usually be kicked
from servers running the original. Use --restore before joining those.
"""
import argparse
import builtins
import math
import re
import shutil
import sys
from pathlib import Path

# ----------------------------- SETTINGS -------------------------------------
TARGET_LOCK_DEG = 75.8         # front wheel angle at full lock when the reference
                               # car (STEER_REF_CAR) cannot be read: its measured value
MAX_WHEEL_DEG = 90.0        # neither front wheel may turn further than this
STEER_LIMIT_FRACTION = 0.98     # max share of the over-centre travel to use
HANDBRAKE_TORQUE_MIN = 2500     # handbrake torque (Nm), at least this (brakes.ini)
INERTIA_SCALE = 0.85            # car polar inertia x this (car.ini INERTIA): rotates quicker
REAR_LATERAL_GRIP_SCALE = 0.95  # 0.95 = 5% less sideways grip at the rear
DIFF_POWER_MIN = 0.90           # diff lock under power, at least this
REAR_ARB_SCALE = 1.5            # rear anti-roll bar multiplier
SPEED_SCALE = 6.0               # top speed multiplier (final drive ratio / this)
POWER_SCALE = 6.0               # engine power curve multiplier (acceleration)
SHIFT_UP_MS = 40                # auto upshift time (ms); never made slower than stock
SHIFT_DN_MS = 50                # auto downshift time (ms)
SHIFT_CUTOFF_MS = 30            # ignition cut during auto upshift (ms)
DEFAULT_GEARING_CAR = "vdc6_nissan_s13_240sx_public"
BACKUP_NAME = "data_backup_original"
TAG = "drift-mod"
# ----------------------------------------------------------------------------

TOUCHED_FILES = ["car.ini", "suspensions.ini", "tyres.ini", "drivetrain.ini", "setup.ini"]
SETUP_GEAR_SECTION = re.compile(r"(GEARS|GEAR_\d+|GEAR_R|GEARSET_.+|FINAL_GEAR_RATIO)$")
SECTION_RE = re.compile(r"^\s*\[([^\]]+)\]")


def fmt(x, places=4):
    s = f"{x:.{places}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


# ----------------------------- INI editing ----------------------------------
class Ini:
    """Line-based INI editor that keeps the file's layout, comments and bytes."""

    def __init__(self, path):
        self.path = Path(path)
        raw = self.path.read_bytes()
        self.bom = raw.startswith(b"\xef\xbb\xbf")
        if self.bom:
            raw = raw[3:]
        self.nl = "\r\n" if b"\r\n" in raw else "\n"
        self.lines = raw.decode("latin-1").splitlines()
        self.changes = []

    def save(self, path):
        raw = (self.nl.join(self.lines) + self.nl).encode("latin-1")
        Path(path).write_bytes((b"\xef\xbb\xbf" if self.bom else b"") + raw)

    @staticmethod
    def strip(line):
        for c in (";", "//"):
            i = line.find(c)
            if i >= 0:
                line = line[:i]
        return line.strip()

    def sections(self):
        out, cur = [], None
        for i, line in enumerate(self.lines):
            m = SECTION_RE.match(self.strip(line))
            if m:
                if cur:
                    out.append((cur[0], cur[1], i))
                cur = (m.group(1).strip().upper(), i)
        if cur:
            out.append((cur[0], cur[1], len(self.lines)))
        return out

    def find(self, sec):
        for name, s, e in self.sections():
            if name == sec:
                return s, e
        return None

    def key_index(self, sec, key):
        r = self.find(sec)
        if not r:
            return None
        for i in range(r[0] + 1, r[1]):
            st = self.strip(self.lines[i])
            if "=" in st and st.split("=", 1)[0].strip().upper() == key:
                return i
        return None

    def get(self, sec, key):
        i = self.key_index(sec, key)
        return None if i is None else self.strip(self.lines[i]).split("=", 1)[1].strip()

    def getf(self, sec, key):
        v = self.get(sec, key)
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    def set(self, sec, key, value, inline_note=True):
        i = self.key_index(sec, key)
        if i is None:
            raise KeyError(f"{self.path.name} [{sec}] {key} not found")
        old = self.get(sec, key)
        line = self.lines[i]
        orig_comment = line[line.find(";") + 1:].strip() if ";" in line else ""
        if inline_note:
            note = f"{TAG}: was {old}" + (f" | {orig_comment}" if orig_comment else "")
            self.lines[i] = f"{key}={value}\t\t; {note}"
        else:  # vectors: keep the line clean, put the note on its own line
            self.lines[i] = f"{key}={value}"
            self.lines.insert(i, f"; {TAG}: {key} was {old}")
        self.changes.append((sec, key, old, value))

    def _body(self, sec):
        """Header..last key line; trailing blank/comment lines belong to the next section."""
        r = self.find(sec)
        if not r:
            return None
        end = r[0] + 1
        for i in range(r[0] + 1, r[1]):
            if self.strip(self.lines[i]):
                end = i + 1
        return r[0], end

    def section_lines(self, sec):
        r = self._body(sec)
        return None if r is None else self.lines[r[0]:r[1]]

    def remove_section(self, sec):
        r = self._body(sec)
        if r:
            del self.lines[r[0]:r[1]]

    def replace_section(self, sec, new_lines):
        r = self._body(sec)
        if r:
            self.lines[r[0]:r[1]] = list(new_lines)
        else:
            self.lines += [""] + list(new_lines)


# ----------------------------- steering geometry ----------------------------
def vec(s):
    v = [float(x) for x in s.split(",")]
    if len(v) != 3:
        raise ValueError(s)
    return v


def sub(a, b):
    return [a[i] - b[i] for i in range(3)]


def dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


def norm(a):
    return math.sqrt(dot(a, a))


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


class SteerGeo:
    """One front corner. The hub turns about the kingpin axis (top -> bottom);
    the steering-arm end is pulled by a tie rod whose inner end slides along
    the car's x axis (AC suspension x is positive towards the car centre)."""

    STEP = 0.25  # degrees

    def __init__(self, top, bottom, tyre_steer, car_steer):
        axis = sub(top, bottom)
        self.u = [x / norm(axis) for x in axis]
        v = sub(tyre_steer, bottom)
        self.c = [bottom[i] + self.u[i] * dot(v, self.u) for i in range(3)]
        rad = sub(tyre_steer, self.c)
        self.r = norm(rad)
        self.e1 = [x / self.r for x in rad]
        self.e2 = cross(self.u, self.e1)
        self.cs = car_steer
        self.L = norm(sub(car_steer, tyre_steer))
        self.curves = {s: self._curve(s) for s in (1, -1)}

    def _travel(self, th_deg):
        th = math.radians(th_deg)
        p = [self.c[i] + self.r * (math.cos(th) * self.e1[i] + math.sin(th) * self.e2[i]) for i in range(3)]
        dy, dz = self.cs[1] - p[1], self.cs[2] - p[2]
        rem = self.L ** 2 - dy * dy - dz * dz
        if rem < 0:
            return None
        return abs(p[0] + math.sqrt(rem) - self.cs[0])

    def _curve(self, s):
        pts, th = [(0.0, 0.0)], 0.0
        while th < 190:
            th += self.STEP
            d = self._travel(s * th)
            if d is None or d < pts[-1][1]:
                break  # arm has gone over centre
            pts.append((th, d))
        return pts

    def min_limit(self):
        return min(self.curves[1][-1][1], self.curves[-1][-1][1])

    def angle(self, s, travel):
        pts = self.curves[s]
        if travel > pts[-1][1]:
            return None
        for (t0, d0), (t1, d1) in zip(pts, pts[1:]):
            if d1 >= travel:
                return t0 + (t1 - t0) * (travel - d0) / (d1 - d0) if d1 > d0 else t1
        return pts[-1][0]

    def angles(self, travel):
        return self.angle(1, travel), self.angle(-1, travel)


def shift_x(vstr, dx):
    parts = [p.strip() for p in vstr.split(",")]
    parts[0] = f"{float(parts[0]) + dx:.5f}"
    return ", ".join(parts)


# Every generated car steers like this car (the user's pick, 2026-12-18).  Read
# live; the numbers below are its values, used when it cannot be read.
STEER_REF_NAME = "$30_gravygarage_street_s13_tim_drift"
STEER_REF_CAR = Path(__file__).resolve().parent.parent / "content" / "cars" / STEER_REF_NAME / "data"
STEER_REF_FALLBACK = {"STEER_LOCK": "450", "STEER_RATIO": "8.5",
                      "LINEAR_STEER_ROD_RATIO": "0.001226",
                      "FFMULT": "1.8"}     # force feedback strength (same as that car)


def _front_geometry(susp):
    """(SteerGeo, wbtyre_steer str, wbcar_steer str) of a car's front axle, or
    raises ValueError with the reason."""
    ftype = (susp.get("FRONT", "TYPE") or "").upper()
    top_key = {"STRUT": "STRUT_CAR", "DWB": "WBTYRE_TOP"}.get(ftype)
    if not top_key:
        raise ValueError(f"front suspension type '{ftype}' not supported")
    try:
        top, bottom = vec(susp.get("FRONT", top_key)), vec(susp.get("FRONT", "WBTYRE_BOTTOM"))
        ts_s, cs_s = susp.get("FRONT", "WBTYRE_STEER"), susp.get("FRONT", "WBCAR_STEER")
        ts, cs = vec(ts_s), vec(cs_s)
    except (TypeError, ValueError):
        raise ValueError("front suspension points missing or unreadable") from None
    return SteerGeo(top, bottom, ts, cs), ts_s, cs_s


_REF_ANGLE = {}


def reference_lock_deg():
    """The front-wheel angle the reference car reaches at full lock (the
    weaker of its two front wheels), from its own car.ini and suspension
    geometry.  TARGET_LOCK_DEG when it cannot be read."""
    key = str(STEER_REF_CAR)
    if key in _REF_ANGLE:
        return _REF_ANGLE[key]
    angle = TARGET_LOCK_DEG
    try:
        car, susp = Ini(STEER_REF_CAR / "car.ini"), Ini(STEER_REF_CAR / "suspensions.ini")
        lock, ratio = car.getf("CONTROLS", "STEER_LOCK"), car.getf("CONTROLS", "STEER_RATIO")
        lsrr = car.getf("CONTROLS", "LINEAR_STEER_ROD_RATIO")
        g, _ts, _cs = _front_geometry(susp)
        a = g.angles(abs(lock / ratio) * abs(lsrr))
        if None not in a and min(a) > 10:
            angle = min(a)
    except Exception:
        pass
    _REF_ANGLE[key] = angle
    return angle


def apply_steering(car, susp, log):
    """ALWAYS give the car the reference car's steering (STEER_REF_CAR): its
    STEER_LOCK, STEER_RATIO and FFMULT (read live from its car.ini, with the
    same numbers as a fallback), and its front-wheel angle at full lock - the
    rod ratio and tie rod are fitted to this car's own geometry for that."""
    ref = {}
    try:
        ref_ini = Ini(STEER_REF_CAR / "car.ini")
        for k in STEER_REF_FALLBACK:
            v = ref_ini.get("CONTROLS", k)
            if v:
                ref[k] = v
    except Exception:
        pass
    for k, v in STEER_REF_FALLBACK.items():
        ref.setdefault(k, v)
    target = reference_lock_deg()
    for k, v in ref.items():
        if k == "LINEAR_STEER_ROD_RATIO":
            continue   # depends on each car's suspension: worked out below so it reaches full lock
        try:
            old = car.get("CONTROLS", k)
            # Take the reference MAGNITUDE but keep THIS car's own sign: some cars
            # use a negative STEER_RATIO / rod ratio, others positive, and copying
            # the wrong sign flips the steering direction.
            try:
                mag = abs(float(v))
                oldf = float(old)
                if k != "STEER_LOCK" and oldf != 0:
                    v = f"{math.copysign(mag, oldf):g}"
                else:
                    v = f"{mag:g}"
            except (TypeError, ValueError):
                pass
            if old is not None and old.strip() == v:
                continue
            car.set("CONTROLS", k, v)
        except KeyError:
            log(f"steering: {k} missing in this car's car.ini - skipped")
    log(f"steering: FFB FFMULT set to {ref['FFMULT']} ({STEER_REF_NAME} value)")
    log(f"steering: using {STEER_REF_NAME} lock "
        f"{ref['STEER_LOCK']} and ratio {ref['STEER_RATIO']} (sign kept); "
        f"rod ratio is fitted to this car's geometry for its {target:.1f} deg wheel angle")
    lock, ratio = car.getf("CONTROLS", "STEER_LOCK"), car.getf("CONTROLS", "STEER_RATIO")
    lsrr = car.getf("CONTROLS", "LINEAR_STEER_ROD_RATIO")
    if not lock or not ratio or not lsrr:
        log("steering: STEER_LOCK / STEER_RATIO / LINEAR_STEER_ROD_RATIO missing - skipped")
        return
    try:
        cur, ts_s, cs_s = _front_geometry(susp)
    except ValueError as exc:
        log(f"steering: {exc} - skipped")
        return
    ts, cs = vec(ts_s), vec(cs_s)
    top = [cur.c[i] + cur.u[i] for i in range(3)]          # a point on the kingpin axis
    bottom = cur.c
    if cs[0] <= ts[0]:
        log("steering: unexpected tie-rod layout - skipped")
        return

    nominal = abs(lock / ratio)
    cur_angles = cur.angles(nominal * abs(lsrr))
    cur_ok = None not in cur_angles
    if not cur_ok:
        log("steering: current rod ratio goes over centre with the new lock - refitting it")
        cur_angles = [0.0, 0.0]
    else:
        log(f"steering: now about {cur_angles[0]:.0f} / {cur_angles[1]:.0f} deg (the two front wheels)")
    if cur_ok and abs(min(cur_angles) - target) <= 0.5:
        log(f"steering: already at the {target:.0f} deg of {STEER_REF_NAME} - left as is")
        return

    def travel_where(g, hi, pick, value):
        """Rack travel in [0, hi] where pick(angles) reaches value (pick is min or max)."""
        lo = 0.0
        for _ in range(40):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if pick(g.angles(mid)) < value else (lo, mid)
        return lo

    reach, short = [], []
    for k in range(-60, 61):  # tie-rod shift -30 mm .. +30 mm
        dx = k * 0.0005
        g = SteerGeo(top, bottom, [ts[0] + dx, ts[1], ts[2]], [cs[0] + dx, cs[1], cs[2]])
        cap = STEER_LIMIT_FRACTION * g.min_limit()  # over-centre safety margin
        if None in g.angles(cap):
            continue
        if max(g.angles(cap)) > MAX_WHEEL_DEG:      # and neither wheel past MAX_WHEEL_DEG
            cap = travel_where(g, cap, max, MAX_WHEEL_DEG)
        a = g.angles(cap)
        if min(a) >= target:  # target reachable: prefer equal angles (parallel steer)
            t = travel_where(g, cap, min, target)
            at = g.angles(t)
            reach.append((abs(at[0] - at[1]), abs(dx), dx, g, t))
        else:
            short.append((min(a), abs(a[0] - a[1]), abs(dx), dx, g, cap))
    if reach:
        _, _, dx, g, travel = min(reach)
    elif short:  # target not reachable: most lock on the weaker wheel, then least lopsided
        best = max(s[0] for s in short)
        _, _, _, dx, g, travel = min((s for s in short if s[0] >= best - 0.5), key=lambda s: (s[1], s[2]))
        log(f"steering: {target:.0f} deg on both wheels isn't possible within the "
            f"{MAX_WHEEL_DEG:.0f} deg / over-centre limits - using the most that fits")
    else:
        log("steering: no safe geometry found - skipped")
        return
    new_angles = g.angles(travel)
    if cur_ok and abs(min(new_angles) - min(cur_angles)) <= 0.5:
        log("steering: this car's geometry can't get closer to the reference angle - left as is")
        return

    if abs(dx) > 1e-9:
        susp.set("FRONT", "WBCAR_STEER", shift_x(cs_s, dx), inline_note=False)
        susp.set("FRONT", "WBTYRE_STEER", shift_x(ts_s, dx), inline_note=False)
    new_lsrr = math.copysign(travel / nominal, lsrr)
    car.set("CONTROLS", "LINEAR_STEER_ROD_RATIO", f"{new_lsrr:.6f}")
    log(f"steering: tie rod moved {dx * 1000:+.1f} mm, rod ratio {fmt(lsrr, 6)} -> {new_lsrr:.6f}")
    log(f"steering: new lock about {new_angles[0]:.0f} / {new_angles[1]:.0f} deg, "
        f"{travel / g.min_limit() * 100:.0f}% of the over-centre limit")


def apply_steering_to_car(car_dir, log=None):
    """ONLY the steering of the drift package (apply_steering: the reference
    car's lock, ratio, FFB and wheel angle) on car_dir - for new cars built
    without the drift package, so every generated car steers the same."""
    out = log or builtins.print
    car_dir = Path(car_dir)
    data = Path(ensure_data_folder(car_dir, out))
    car, susp = Ini(data / "car.ini"), Ini(data / "suspensions.ini")
    apply_steering(car, susp, lambda m: out("  " + m))
    car.save(data / "car.ini")
    susp.save(data / "suspensions.ini")
    _activate_data(car_dir, out)


# ----------------------------- other changes ---------------------------------
def apply_handbrake(brakes, log):
    if brakes is None:
        log("handbrake: brakes.ini not found - skipped")
        return
    v = brakes.getf("DATA", "HANDBRAKE_TORQUE")
    if v is None:
        log("handbrake: HANDBRAKE_TORQUE missing - skipped")
        return
    if v >= HANDBRAKE_TORQUE_MIN:
        log(f"handbrake: torque {fmt(v)} Nm already >= {HANDBRAKE_TORQUE_MIN} - left as is")
        return
    brakes.set("DATA", "HANDBRAKE_TORQUE", fmt(HANDBRAKE_TORQUE_MIN))
    log(f"handbrake: torque {fmt(v)} -> {HANDBRAKE_TORQUE_MIN} Nm")


def apply_inertia(car, log):
    raw = car.get("BASIC", "INERTIA")
    try:
        vals = [float(x) for x in raw.split(",")]
        if len(vals) != 3:
            raise ValueError
    except (AttributeError, ValueError):
        log("inertia: INERTIA missing or unreadable - skipped")
        return
    new = ",".join(fmt(x * INERTIA_SCALE) for x in vals)
    car.set("BASIC", "INERTIA", new)
    log(f"inertia: {raw} -> {new}  (x{INERTIA_SCALE})")


def apply_rear_grip(tyres, log):
    n = 0
    for name, _, _ in tyres.sections():
        if re.fullmatch(r"REAR(_\d+)?", name):
            for key in ("DY0", "DY1", "DY_REF"):
                v = tyres.getf(name, key)
                if v is not None:
                    tyres.set(name, key, fmt(v * REAR_LATERAL_GRIP_SCALE))
            n += 1
    log(f"rear tyres: sideways grip x{REAR_LATERAL_GRIP_SCALE} on {n} rear compound(s), forward grip unchanged")


def apply_diff(drivetrain, log):
    p = drivetrain.getf("DIFFERENTIAL", "POWER")
    if p is None:
        log("diff: no POWER value - skipped")
    elif p < DIFF_POWER_MIN:
        drivetrain.set("DIFFERENTIAL", "POWER", fmt(DIFF_POWER_MIN, 2))
        log(f"diff: power lock {fmt(p, 2)} -> {fmt(DIFF_POWER_MIN, 2)}")
    else:
        log(f"diff: power lock already {fmt(p, 2)} - left as is")


def apply_rear_arb(susp, setup, log):
    r = susp.getf("ARB", "REAR")
    if r is None or r <= 0:
        log("rear ARB: missing or zero - skipped")
        return
    new = round(r * REAR_ARB_SCALE)
    mx = setup.getf("ARB_REAR", "MAX") if setup else None
    if mx is not None and new > mx:
        new = int(mx)  # keep it inside the setup-menu range
    if new <= r:
        log(f"rear ARB: {fmt(r, 0)} is already at/above the setup-menu max - left as is")
        return
    susp.set("ARB", "REAR", str(new))
    log(f"rear ARB: {fmt(r, 0)} -> {new}")


def apply_autoshift(dt, engine, lut_path, log):
    """Faster, better-timed automatic gearbox: shift times capped at SHIFT_*_MS and
    the auto up/down shift rpm worked out from this car's power curve and gears."""
    if engine is None:
        log("autoshift: no engine.ini - skipped")
        return
    limiter = engine.getf("ENGINE_DATA", "LIMITER")
    count = dt.getf("GEARS", "COUNT")
    if not limiter or not count:
        log("autoshift: no limiter / gear count - skipped")
        return
    # quicker shifts (never slower than the car already is)
    for sec, key, ms in (("GEARBOX", "CHANGE_UP_TIME", SHIFT_UP_MS),
                         ("GEARBOX", "CHANGE_DN_TIME", SHIFT_DN_MS),
                         ("GEARBOX", "AUTO_CUTOFF_TIME", SHIFT_CUTOFF_MS)):
        v = dt.getf(sec, key)
        if v is not None and v > ms:
            dt.set(sec, key, fmt(ms, 0))
            log(f"autoshift: {key} {fmt(v, 0)} -> {fmt(ms, 0)} ms")
    # peak-power rpm from the (torque) curve
    peak_rpm = None
    if lut_path and Path(lut_path).is_file():
        best = 0.0
        for line in Path(lut_path).read_text("latin-1").splitlines():
            body = line.split(";")[0].strip()
            if "|" in body:
                try:
                    r, t = (float(x) for x in body.split("|", 1))
                except ValueError:
                    continue
                if r * t > best:
                    best, peak_rpm = r * t, r
    if not peak_rpm or peak_rpm >= limiter:
        peak_rpm = limiter * 0.85
    up = min(limiter - 150, peak_rpm + 0.6 * (limiter - peak_rpm))
    ratios = [dt.getf("GEARS", f"GEAR_{i}") for i in range(1, int(count) + 1)]
    steps = [ratios[i + 1] / ratios[i] for i in range(len(ratios) - 1) if ratios[i] and ratios[i + 1]]
    after_up = up * (min(steps) if steps else 0.7)  # rpm after the biggest upshift
    down = max(after_up * 0.85, peak_rpm * 0.55)
    if dt.key_index("AUTOSHIFTER", "UP") is None or dt.key_index("AUTOSHIFTER", "DOWN") is None:
        log("autoshift: no [AUTOSHIFTER] UP/DOWN - shift rpm left as is")
        return
    dt.set("AUTOSHIFTER", "UP", fmt(round(up, -1), 0))
    dt.set("AUTOSHIFTER", "DOWN", fmt(round(down, -1), 0))
    log(f"autoshift: upshift at {round(up, -1):.0f} rpm, downshift at {round(down, -1):.0f} rpm "
        f"(power peak ~{peak_rpm:.0f}, limiter {limiter:.0f})")


def gear_speeds(drivetrain, engine, tyres):
    try:
        limiter = engine.getf("ENGINE_DATA", "LIMITER")
        idx = int(tyres.getf("COMPOUND_DEFAULT", "INDEX") or 0)
        radius = tyres.getf("REAR" if idx == 0 else f"REAR_{idx}", "RADIUS")
        final = drivetrain.getf("GEARS", "FINAL")
        count = int(drivetrain.getf("GEARS", "COUNT"))
        if not limiter or not radius or not final or final > 20:
            return None
        k = limiter / 60 * 2 * math.pi * radius * 3.6 / final
        return " / ".join(f"{k / drivetrain.getf('GEARS', f'GEAR_{i}'):.0f}" for i in range(1, count + 1))
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def apply_gearing(drivetrain, setup, ref_dir, data_dir, rto_copies, log):
    ref_dt = Ini(ref_dir / "drivetrain.ini")
    gears = ref_dt.section_lines("GEARS")
    if not gears:
        log("gearing: reference car has no [GEARS] - skipped")
        return
    drivetrain.replace_section("GEARS", gears[:1] + [f"; {TAG}: gearing copied from {ref_dir.parent.name}"] + gears[1:])
    log(f"gearing: [GEARS] copied from {ref_dir.parent.name}")
    if setup is None:
        return
    for name, _, _ in reversed(setup.sections()):
        if SETUP_GEAR_SECTION.match(name):
            setup.remove_section(name)
    ref_setup_path = ref_dir / "setup.ini"
    if not ref_setup_path.is_file():
        log("gearing: reference has no setup.ini - gear options removed from setup menu")
        return
    ref_setup = Ini(ref_setup_path)
    for name, _, _ in ref_setup.sections():
        if SETUP_GEAR_SECTION.match(name):
            block = ref_setup.section_lines(name)
            setup.lines += [""] + block
            for line in block:
                st = Ini.strip(line)
                if st.upper().startswith("RATIOS="):
                    fname = st.split("=", 1)[1].strip()
                    if (ref_dir / fname).is_file():
                        rto_copies.append((ref_dir / fname, data_dir / fname))
                    else:
                        log(f"gearing: WARNING {fname} missing in reference car")
    log(f"gearing: setup-menu gear options copied ({', '.join(p.name for p, _ in rto_copies) or 'no ratio files'})")


# ----------------------------- tyres.ini grip editor -------------------------
GRIP_BACKUP = "tyres.ini.before-grip"
GRIP_KEYS = ("DX_REF", "DX0", "DX1", "DY_REF", "DY0", "DY1")
TYRE_SECTION = re.compile(r"(FRONT|REAR)(_\d+)?$")


def ensure_data_folder(car_dir, log=None):
    """Make sure <car>/data exists (unpacking data.acd when needed)."""
    car_dir = Path(car_dir)
    data = car_dir / "data"
    if (car_dir / "data.acd").is_file() and not data.is_dir():
        here = str(Path(__file__).resolve().parent)
        if here not in sys.path:
            sys.path.append(here)
        import car_cloner
        n = car_cloner.unpack_acd(car_dir / "data.acd", car_dir.name, data)
        if not (data / "car.ini").is_file():
            shutil.rmtree(data, ignore_errors=True)
            raise RuntimeError("data.acd did not decrypt")
        if log:
            log(f"data.acd unpacked ({n} files)")
    if not (data / "car.ini").is_file():
        raise RuntimeError(f"no car data found in {data}")
    return data


def _activate_data(car_dir, log):
    """Rename data.acd so the game loads the edited data folder."""
    acd, abak = Path(car_dir) / "data.acd", Path(car_dir) / "data.acd.bak"
    if acd.is_file():
        if abak.exists():
            log("WARNING: data.acd and data.acd.bak both exist - the game loads data.acd; "
                "remove data.acd for the edit to show")
        else:
            acd.rename(abak)
            log("data.acd renamed to data.acd.bak so the game loads the edited data folder")


# ----------------------------- power / speed ---------------------------------
POWER_SUFFIX = ".before-power"


def _power_lut_name(data):
    eng = data / "engine.ini"
    name = Ini(eng).get("HEADER", "POWER_CURVE") if eng.is_file() else None
    return name or "power.lut"


def _scale_lut_lines(lines, scale):
    """Scale the value column of rpm|value lines; other lines are kept."""
    out, peak_old, peak_new = [], 0.0, 0.0
    for line in lines:
        body = line.split(";")[0].strip()
        if "|" in body:
            a, b = body.split("|", 1)
            try:
                v = float(b)
            except ValueError:
                out.append(line)
                continue
            peak_old, peak_new = max(peak_old, v), max(peak_new, v * scale)
            out.append(f"{a.strip()}|{fmt(v * scale, 3)}")
        else:
            out.append(line)
    return out, peak_old, peak_new


def power_info(car_dir, power=1.0, speed=1.0):
    """One-line summary of what the power / speed multipliers do to this car."""
    data = Path(car_dir) / "data"
    if not data.is_dir():
        return ""
    name = _power_lut_name(data)
    lut = data / (name + POWER_SUFFIX)
    lut = lut if lut.is_file() else data / name
    if not lut.is_file():
        return ""
    peak = max((float(l.split(";")[0].split("|")[1]) for l in
                lut.read_text("latin-1").splitlines()
                if "|" in l.split(";")[0] and l.split(";")[0].split("|")[1].strip()),
               default=0.0)
    text = f"peak engine curve {peak:.0f} -> {peak * power:.0f}"
    try:
        dtb = data / ("drivetrain.ini" + POWER_SUFFIX)
        dt = Ini(dtb if dtb.is_file() else data / "drivetrain.ini")
        sp = gear_speeds(dt, Ini(data / "engine.ini"), Ini(data / "tyres.ini"))
        if sp:
            top = float(sp.split("/")[-1])
            text += f";  top gear at rev limiter {top:.0f} -> {top * speed:.0f} km/h"
    except Exception:
        pass
    return text


def apply_power(car_dir, power=1.0, speed=1.0, log=None, dry_run=False):
    """power: multiplies the engine curve (power.lut). speed: gearing - the
    final drive ratio is divided by it, so top speed at the rev limiter scales
    by it. Always scales the original values (kept as *.before-power)."""
    log = log or print
    car_dir = Path(car_dir)
    data = ensure_data_folder(car_dir, log)
    name = _power_lut_name(data)
    lut, lutb = data / name, data / (name + POWER_SUFFIX)
    dt, dtb = data / "drivetrain.ini", data / ("drivetrain.ini" + POWER_SUFFIX)
    if not lut.is_file():
        raise RuntimeError(f"{name} not found in {data}")
    if not dry_run:
        for cur, bak in ((lut, lutb), (dt, dtb)):
            if not bak.is_file():
                shutil.copyfile(cur, bak)
                log(f"backup: original {cur.name} kept as {bak.name}")
    src = lutb if lutb.is_file() else lut
    lines, old, new = _scale_lut_lines(src.read_text("latin-1").splitlines(), power)
    log(f"power: {name} x{power:g}  (peak {old:.0f} -> {new:.0f})")
    d = Ini(dtb if dtb.is_file() else dt)
    final = d.getf("GEARS", "FINAL")
    if final and abs(speed - 1.0) > 1e-9 and speed > 0:
        d.set("GEARS", "FINAL", fmt(final / speed, 4))
        log(f"speed: final drive {fmt(final, 4)} -> {fmt(final / speed, 4)}  (top speed x{speed:g})")
    elif not final:
        log("speed: no [GEARS] FINAL found - speed left as is")
    else:
        log("speed: x1.00 - gearing left as is")
    if dry_run:
        return
    lut.write_bytes(("\r\n".join(lines) + "\r\n").encode("latin-1"))
    d.save(dt)
    _activate_data(car_dir, log)


def restore_power(car_dir, log=None):
    log = log or print
    data = Path(car_dir) / "data"
    done = False
    for b in list(data.glob("*" + POWER_SUFFIX)):
        shutil.copyfile(b, data / b.name[:-len(POWER_SUFFIX)])
        b.unlink()
        done = True
    log("power: original power curve and gearing restored" if done
        else "power: no backup - nothing to restore")
    return done


def grip_source(car_dir):
    """The tyres.ini the grip scaling starts from: the saved pre-grip copy if
    there is one, else the car's current file."""
    data = Path(car_dir) / "data"
    b = data / GRIP_BACKUP
    return b if b.is_file() else data / "tyres.ini"


def list_compounds(car_dir):
    """[(section, compound name, {key: float})] from the grip source file
    (original values, so the UI always shows the unscaled numbers)."""
    ini = Ini(grip_source(car_dir))
    out = []
    for name, _, _ in ini.sections():
        if TYRE_SECTION.match(name):
            vals = {k: ini.getf(name, k) for k in GRIP_KEYS}
            out.append((name, ini.get(name, "NAME") or "", vals))
    return out


def apply_tyre_grip(car_dir, front_x=1.0, front_y=1.0, rear_x=1.0, rear_y=1.0,
                    log=None, dry_run=False):
    """Scale grip in tyres.ini. x = forward (DX*), y = sideways (DY*), applied to
    every FRONT / REAR compound. Always scales the ORIGINAL values (a copy is
    kept in data/tyres.ini.before-grip), so re-running never stacks."""
    log = log or print
    car_dir = Path(car_dir)
    data = ensure_data_folder(car_dir, log)
    cur, bak = data / "tyres.ini", data / GRIP_BACKUP
    if not bak.is_file() and not dry_run:
        shutil.copyfile(cur, bak)
        log("backup: original tyres.ini kept as " + GRIP_BACKUP)
    ini = Ini(bak if bak.is_file() else cur)
    scales = {"FRONT": (front_x, front_y), "REAR": (rear_x, rear_y)}
    n = 0
    for name, _, _ in ini.sections():
        m = TYRE_SECTION.match(name)
        if not m:
            continue
        sx, sy = scales[m.group(1)]
        for key in GRIP_KEYS:
            v = ini.getf(name, key)
            if v is None:
                continue
            s = sx if key.startswith("DX") else sy
            if abs(s - 1.0) > 1e-9:
                ini.set(name, key, fmt(v * s))
        n += 1
    log(f"tyres: front x{front_x:g} fwd / x{front_y:g} side, rear x{rear_x:g} fwd / "
        f"x{rear_y:g} side on {n} compound(s)")
    if dry_run:
        return n
    ini.save(cur)
    acd, abak = car_dir / "data.acd", car_dir / "data.acd.bak"
    if acd.is_file():
        if abak.exists():
            log("WARNING: data.acd and data.acd.bak both exist - the game loads data.acd; "
                "remove data.acd for the edit to show")
        else:
            acd.rename(abak)
            log("data.acd renamed to data.acd.bak so the game loads the edited data folder")
    return n


def restore_tyre_grip(car_dir, log=None):
    log = log or print
    data = Path(car_dir) / "data"
    b = data / GRIP_BACKUP
    if not b.is_file():
        log("tyres: no grip backup - nothing to restore")
        return False
    shutil.copyfile(b, data / "tyres.ini")
    b.unlink()
    log("tyres: original tyres.ini restored")
    return True


# ----------------------------- exhaust flames --------------------------------
# Works on any car: builds data/flames.ini from the car's own geometry when the
# existing one is missing or puts flames somewhere silly (inside the body, on
# the bonnet, pointing up), and makes extension/ext_config.ini fire them.
FORCE_NEW_FLAMES_INI = True   # always write a fresh data/flames.ini (old one kept as .before-flames)
FLAME_INTENSITY = 100
FLAME_BURN_FUEL_MULT = 3.0    # more unburnt fuel -> flames fire more often
FLAME_FLASH_THRESHOLD = 0.5   # lower -> flames trigger on smaller throttle lifts
FLAME_EXT_KEYS = {          # [EXHAUST_FLAMES] keys forced for drift use - HIGH FREQUENCY
    "DISCHARGE": "1",
    "DISCHARGE_INTENSITY": "2.0",
    "DISCHARGE_PROBABILITY": "1.0",
    "DISCHARGE_RPM_THRESHOLD_MIN": "1000",
    "DISCHARGE_WATER_TEMPERATURE_THRESHOLD": "0",
    "FLAT_SHIFT": "1",
    "FLAT_SHIFT_GAS_THRESHOLD": "0.1",
}
REAR_OVERHANG = 0.85        # metres from rear axle to the exhaust tips (estimate)


def _car_rear_geometry(data_dir):
    """(rear_axle_z, rear_half_track, tyre_radius) from the car's data, with fallbacks."""
    wb, cg, track, radius = 2.6, 0.5, 1.5, 0.32
    try:
        s = Ini(data_dir / "suspensions.ini")
        wb = s.getf("BASIC", "WHEELBASE") or wb
        cg = s.getf("BASIC", "CG_LOCATION") or cg
        track = s.getf("REAR", "TRACK") or track
    except Exception:
        pass
    try:
        t = Ini(data_dir / "tyres.ini")
        radius = t.getf("REAR", "RADIUS") or radius
    except Exception:
        pass
    return -wb * cg, track / 2.0, radius      # CG_LOCATION = front weight share


def _parse_flames(path):
    """[(position[3], direction[3])] of every [FLAME_n] section."""
    out = []
    if not path.is_file():
        return out
    ini = Ini(path)
    for name, _, _ in ini.sections():
        if re.fullmatch(r"FLAME_\d+", name):
            try:
                out.append((vec(ini.get(name, "POSITION")), vec(ini.get(name, "DIRECTION"))))
            except (TypeError, ValueError):
                out.append((None, None))
    return out


def _flames_ok(flames, rear_z):
    """True if at least one flame sits at the back, low down, pointing rearwards,
    and none sits in the front half of the car."""
    if not flames:
        return False
    for pos, d in flames:
        if pos is None:
            return False
        # every flame: in the rear part of the car, low down, pointing rearwards
        if pos[2] > rear_z * 0.6 or not 0.03 <= pos[1] <= 0.75 or d[2] >= 0:
            return False
    return True


def _build_flames(rear_z, half_track, radius):
    z = rear_z - REAR_OVERHANG
    y = max(0.15, radius * 0.9)
    x = max(0.2, half_track * 0.22)
    lines = ["[HEADER]", "VERSION=2", "EDIT_MODE=0", f"INTENSITY={FLAME_INTENSITY}",
             f"BURN_FUEL_MULT={FLAME_BURN_FUEL_MULT}", f"FLASH_THRESHOLD={FLAME_FLASH_THRESHOLD}", "",
             f"; {TAG}: generated rear exhaust flames (+X = left, -Z = rear). EDIT_MODE=1 to nudge in game."]
    for i, sx in enumerate((1, -1)):
        lines += [f"[FLAME_{i}]", f"POSITION={sx * x:.3f},{y:.3f},{z:.3f}",
                  f"DIRECTION={sx * 0.05:.2f},-0.12,-1", "VSIZE_START=0.15", "VSIZE_END=0.05",
                  "LSIZE=0.5", "SIZE_MULT=1.5", f"IS_LEFT={1 if sx > 0 else 0}", "GROUP=0", ""]
    return lines


def _patch_exhaust_ext(path, limiter, log, dry_run):
    """Set the drift keys in [EXHAUST_FLAMES]; create the file/section if missing."""
    raw = path.read_bytes().decode("latin-1") if path.is_file() else ""
    nl = "\r\n" if "\r\n" in raw else "\n"
    lines = raw.split(nl) if raw else []
    want = dict(FLAME_EXT_KEYS)
    if limiter:
        want["DISCHARGE_RPM_THRESHOLD_MAX"] = fmt(limiter + 500, 0)
    sec = None
    for i, ln in enumerate(lines):
        if ln.strip().upper() == "[EXHAUST_FLAMES]":
            sec = i
            break
    changed = 0
    if sec is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines += ["[EXHAUST_FLAMES]"] + [f"{k}={v}" for k, v in want.items()]
        changed = len(want)
    else:
        end = len(lines)
        for j in range(sec + 1, len(lines)):
            if lines[j].strip().startswith("["):
                end = j
                break
        present = {}
        for j in range(sec + 1, end):
            st = lines[j].split(";")[0].strip()
            if "=" in st:
                present[st.split("=", 1)[0].strip().upper()] = j
        add = []
        for k, v in want.items():
            if k in present:
                j = present[k]
                cur = lines[j].split(";")[0].split("=", 1)[1].strip()
                if k == "DISCHARGE_RPM_THRESHOLD_MAX":
                    try:
                        if float(cur) >= float(v):
                            continue          # already covers the limiter
                    except ValueError:
                        pass
                elif cur == v:
                    continue
                lines[j] = f"{k}={v}\t\t; {TAG}: was {cur}"
                changed += 1
            else:
                add.append(f"{k}={v}")
                changed += 1
        if add:
            lines[sec + 1:sec + 1] = add
    if changed and not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_file() and not Path(str(path) + ".before-flames").exists():
            shutil.copyfile(path, str(path) + ".before-flames")
        path.write_bytes(nl.join(lines).encode("latin-1"))
    log(f"flames: ext_config.ini [EXHAUST_FLAMES] {changed} setting(s) {'would change' if dry_run else 'updated'}")


def apply_flames(car_dir, log=None, dry_run=False, keep_own=False):
    """Make exhaust flames work on any car (see block comment above). Idempotent.
    keep_own=True (AC Car Studio): a car that already has flames keeps its own
    flames.ini - its own positions - and only a car with none gets new ones."""
    log = log or print
    car_dir = Path(car_dir)
    data = car_dir / "data"
    rear_z, half_track, radius = _car_rear_geometry(data)
    fl = data / "flames.ini"
    own = _parse_flames(fl)
    if keep_own and any(pos is not None for pos, _ in own):
        log(f"flames: the car's own flames.ini kept ({len(own)} flame(s) at their own positions)")
    elif not FORCE_NEW_FLAMES_INI and _flames_ok(own, rear_z):
        log("flames: existing flames.ini already sits at the exhaust - kept")
    else:
        log(f"flames: flames.ini {'missing' if not fl.is_file() else 'replaced by a new one'} - "
            f"{'would write' if dry_run else 'writing'} rear exhaust flames")
        if not dry_run:
            if fl.is_file() and not (data / "flames.ini.before-flames").exists():
                shutil.copyfile(fl, data / "flames.ini.before-flames")
            fl.write_bytes(("\r\n".join(_build_flames(rear_z, half_track, radius)) + "\r\n").encode("latin-1"))
    limiter = None
    try:
        limiter = Ini(data / "engine.ini").getf("ENGINE_DATA", "LIMITER")
    except Exception:
        pass
    _patch_exhaust_ext(car_dir / "extension" / "ext_config.ini", limiter, log, dry_run)


# ----------------------------- main -----------------------------------------
def resolve(path):
    p = Path(path.strip().strip('"')).resolve()
    if p.name.lower() == "data" or p.name.lower() == BACKUP_NAME.lower():
        return p.parent, p.parent / "data"
    return p, p / "data"


def restore(car_dir, data_dir):
    backup = car_dir / BACKUP_NAME
    if not backup.is_dir():
        sys.exit(f"No {BACKUP_NAME} folder in {car_dir} - nothing to restore.")
    if data_dir.exists():
        shutil.rmtree(data_dir)
    shutil.copytree(backup, data_dir)
    print(f"data folder restored from {BACKUP_NAME}")
    acd, bak = car_dir / "data.acd", car_dir / "data.acd.bak"
    if bak.is_file() and not acd.exists():
        bak.rename(acd)
        print("data.acd.bak renamed back to data.acd (game uses the original packed data again)")


def main():
    ap = argparse.ArgumentParser(description="Apply the drift package (more lock, looser rear, S13 gearing) to an AC car.")
    ap.add_argument("path", help="car folder or its data folder")
    ap.add_argument("--dry-run", action="store_true", help="show what would change, write nothing")
    ap.add_argument("--no-gearing", action="store_true", help="don't copy gearing")
    ap.add_argument("--gearing-from", help="data folder of the car to copy gearing from")
    ap.add_argument("--restore", action="store_true", help="put the original files back")
    ap.add_argument("--power", nargs=2, type=float, metavar=("POWER", "SPEED"),
                    help="only scale engine power and top speed (multipliers) and exit")
    ap.add_argument("--grip", nargs=4, type=float, metavar=("FRONT_FWD", "FRONT_SIDE", "REAR_FWD", "REAR_SIDE"),
                    help="only scale tyres.ini grip (multipliers) and exit")
    ap.add_argument("--flames", action="store_true",
                    help="only add / repair exhaust flames (flames.ini + ext_config.ini) and exit")
    ap.add_argument("--no-flames", action="store_true", help="skip the exhaust flame fix")
    args = ap.parse_args()

    car_dir, data_dir = resolve(args.path)
    if args.flames:
        try:
            apply_flames(car_dir, dry_run=args.dry_run)
        except (RuntimeError, OSError) as exc:
            sys.exit(str(exc))
        return
    if args.power:
        try:
            apply_power(car_dir, *args.power, dry_run=args.dry_run)
        except RuntimeError as exc:
            sys.exit(str(exc))
        return
    if args.grip:
        try:
            apply_tyre_grip(car_dir, *args.grip, dry_run=args.dry_run)
        except RuntimeError as exc:
            sys.exit(str(exc))
        return
    if args.restore:
        return restore(car_dir, data_dir)
    if not data_dir.is_dir():
        msg = f"No data folder in {car_dir}."
        if (car_dir / "data.acd").is_file():
            msg += " The car is packed: in Content Manager open the car and use 'Unpack data' first."
        sys.exit(msg)
    try:
        apply_to_car(car_dir, gearing=not args.no_gearing, gearing_from=args.gearing_from,
                     dry_run=args.dry_run, flames=not args.no_flames)
    except RuntimeError as exc:
        sys.exit(str(exc))


def apply_to_car(car_dir, gearing=True, gearing_from=None, dry_run=False, log=None,
                 backup_first=True, gearing_resolver=None, flames=True, keep_own_flames=False):
    """Apply the drift package to car_dir's data folder.  gearing_resolver(car_dir)
    may return an unpacked data folder for a packed gearing reference car.
    keep_own_flames: see apply_flames(keep_own)."""
    car_dir = Path(car_dir).resolve()
    data_dir = car_dir / "data"
    out = log or builtins.print
    print = out  # noqa: A001 - every message goes through the caller's log
    if not data_dir.is_dir():
        raise RuntimeError(f"No data folder in {car_dir}.")

    class _A:
        pass
    args = _A()
    args.dry_run, args.no_gearing, args.gearing_from = dry_run, not gearing, gearing_from

    backup = car_dir / BACKUP_NAME
    if not backup_first and not backup.is_dir():
        backup = data_dir  # fresh copy: the data folder itself is the original
    if not backup.is_dir():
        if args.dry_run:
            print(f"(dry run) would back up data -> {BACKUP_NAME}")
        else:
            shutil.copytree(data_dir, backup)
            print(f"backup: original data copied to {backup}")
    src = backup if backup.is_dir() else data_dir

    def load(name):
        for d in (src, data_dir):
            if (d / name).is_file():
                return Ini(d / name)
        return None

    ini = {name: load(name) for name in TOUCHED_FILES + ["engine.ini"]}
    for need in ("car.ini", "suspensions.ini", "tyres.ini", "drivetrain.ini"):
        if ini[need] is None:
            raise RuntimeError(f"{need} not found in {data_dir}")
    car, susp, tyres, dt, setup = (ini[n] for n in TOUCHED_FILES)

    print(f"\n== {car_dir.name} ==")
    log = lambda m: out("  " + m)
    speeds_before = gear_speeds(dt, ini["engine.ini"], tyres) if ini["engine.ini"] else None

    brakes = load("brakes.ini")
    apply_steering(car, susp, log)
    apply_handbrake(brakes, log)
    apply_inertia(car, log)
    apply_rear_grip(tyres, log)
    apply_diff(dt, log)
    apply_rear_arb(susp, setup, log)

    rto_copies = []
    if not args.no_gearing:
        ref = Path(args.gearing_from).resolve() if args.gearing_from else car_dir.parent / DEFAULT_GEARING_CAR / "data"
        if ref.name.lower() != "data":
            ref = ref / "data"
        if gearing_resolver and ref.parent.resolve() != car_dir:
            ref = Path(gearing_resolver(ref.parent))
        if ref.parent.resolve() == car_dir.resolve():
            log("gearing: reference is this car - skipped")
        elif not (ref / "drivetrain.ini").is_file():
            log(f"gearing: no unpacked data at {ref} - skipped")
        else:
            apply_gearing(dt, setup, ref, data_dir, rto_copies, log)
            speeds_after = gear_speeds(dt, ini["engine.ini"], tyres) if ini["engine.ini"] else None
            log(f"gearing: speed at rev limiter per gear (km/h) before: {speeds_before or 'n/a'}")
            log(f"gearing: speed at rev limiter per gear (km/h) after:  {speeds_after or 'n/a'}")

    lut_name = (ini["engine.ini"].get("HEADER", "POWER_CURVE") if ini["engine.ini"] else None) or "power.lut"
    lut_path = next((p for p in (src / (lut_name + POWER_SUFFIX), data_dir / (lut_name + POWER_SUFFIX),
                                 src / lut_name, data_dir / lut_name) if p.is_file()), None)
    apply_autoshift(dt, ini["engine.ini"], lut_path, log)

    if flames:
        try:
            apply_flames(car_dir, log=log, dry_run=args.dry_run, keep_own=keep_own_flames)
        except Exception as exc:  # never let flames break the rest of the mod
            log(f"flames: skipped ({exc})")

    if args.dry_run:
        print("\n(dry run) nothing written.")
        return

    for name in TOUCHED_FILES:
        if ini[name] is not None:
            ini[name].save(data_dir / name)
    if brakes is not None:
        brakes.save(data_dir / "brakes.ini")
    for s, d in rto_copies:
        shutil.copyfile(s, d)

    if abs(SPEED_SCALE - 1.0) > 1e-9 or abs(POWER_SCALE - 1.0) > 1e-9:
        stale = data_dir / ("drivetrain.ini" + POWER_SUFFIX)
        if stale.is_file():
            stale.unlink()  # drivetrain was just rebuilt from the original; rescale from it
        apply_power(car_dir, POWER_SCALE, SPEED_SCALE, log=lambda m: out("  " + m))

    acd, bak = car_dir / "data.acd", car_dir / "data.acd.bak"
    if acd.is_file():
        if bak.exists():
            print("  WARNING: data.acd and data.acd.bak both exist. The game loads data.acd, so these edits")
            print("           won't show in game until you re-pack (Content Manager: Pack data) or remove data.acd.")
        else:
            acd.rename(bak)
            print("  data.acd renamed to data.acd.bak so the game loads the edited data folder")
    print("done.")


if __name__ == "__main__":
    main()
