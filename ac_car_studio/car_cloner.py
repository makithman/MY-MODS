#!/usr/bin/env python3
"""
car_cloner.py - copy an Assetto Corsa car to a new car folder, optionally
with the drift package from apply_drift_mod.py applied to the copy.

The original car is never touched.  The copy gets:
  * every file of the original (models, skins, extension, sfx ...) except
    drift-mod / studio backups,
  * an unpacked data folder (data.acd is decrypted with the ORIGINAL folder
    name, because the key comes from the folder name, and is then left out:
    the game loads the data folder when there is no data.acd),
  * ui_car.json with the new name,
  * sound remapped to the new folder name (sfx\\GUIDs.txt + <name>.bank),
  * the drift package, when asked.

Command line:
  python car_cloner.py <source car folder> <new folder name> ["Display name"] [--no-drift]
"""
import json
import os
import re
import shutil
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.append(str(HERE))

SKIP_NAMES = {"data_backup_original", "data.acd", "data.acd.bak", "data"}
SKIP_SUFFIXES = (".acss-backup",)
TAG_SYMBOLS = "$#!@%&+~^="      # group-tag symbols a new car folder may start with
FOLDER_RE = re.compile(r"^[" + re.escape(TAG_SYMBOLS) + r"]*[A-Za-z0-9_\-]+$")


# ----------------------------- data.acd ------------------------------------
def _i32(x):
    x &= 0xFFFFFFFF
    return x - 0x100000000 if x >= 0x80000000 else x


def _cdiv(a, b):
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def _cmod(a, b):
    return a - _cdiv(a, b) * b


def acd_key(folder_name):
    """Key string Kunos derives from the car's folder name (C# int32 maths)."""
    c = [ord(ch) for ch in folder_name.lower()]
    n = len(c)
    k = []
    v = 0
    for x in c:
        v = _i32(v + x)
    k.append(v)
    v = 0
    for i in range(0, n - 1, 2):
        v = _i32(_i32(v * c[i]) - c[i + 1])
    k.append(v)
    v = 0
    for i in range(1, n - 3, 3):
        v = _i32(v * c[i])
        v = _cdiv(v, c[i + 1] + 27)
        v = _i32(v + (-27 - c[i - 1]))
    k.append(v)
    v = 5763
    for i in range(1, n):
        v = _i32(v - c[i])
    k.append(v)
    v = 66
    for i in range(1, n - 4, 4):
        t = _i32((c[i] + 15) * v)
        v = _i32(_i32((c[i - 1] + 15) * t) + 22)
    k.append(v)
    v = 101
    for i in range(0, n - 2, 2):
        v = _i32(v - c[i])
    k.append(v)
    v = 171
    for i in range(0, n - 2, 2):
        v = _cmod(v, c[i])
    k.append(v)
    v = 171
    for i in range(0, n - 1):
        v = _i32(_cdiv(v, c[i]) + c[i + 1])
    k.append(v)
    return "-".join(str(x & 0xFF) for x in k)


def read_acd(acd_path, folder_name):
    """{file name: bytes} from a data.acd packed for car folder `folder_name`."""
    raw = Path(acd_path).read_bytes()
    key = acd_key(folder_name).encode("ascii")
    kl = len(key)
    pos = 0
    if struct.unpack_from("<i", raw, 0)[0] == -1111:
        pos = 8
    files = {}
    while pos < len(raw):
        nlen = struct.unpack_from("<i", raw, pos)[0]
        pos += 4
        name = raw[pos:pos + nlen].decode("latin-1")
        pos += nlen
        size = struct.unpack_from("<i", raw, pos)[0]
        pos += 4
        enc = raw[pos:pos + size * 4:4]
        pos += size * 4
        files[name] = bytes((b - key[i % kl]) & 0xFF for i, b in enumerate(enc))
    return files


def unpack_acd(acd_path, folder_name, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = read_acd(acd_path, folder_name)
    for name, data in files.items():
        dest = out_dir / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    return len(files)


def source_data(car_dir, out_dir):
    """Fill out_dir with the car's data the way the game would read it:
    data.acd if present (the game prefers it), else the data folder."""
    car_dir = Path(car_dir)
    acd = car_dir / "data.acd"
    if acd.is_file():
        n = unpack_acd(acd, car_dir.name, out_dir)
        if not (Path(out_dir) / "car.ini").is_file():
            raise RuntimeError(f"data.acd of {car_dir.name} did not decrypt (no car.ini)")
        return f"data.acd decrypted ({n} files)"
    if (car_dir / "data").is_dir():
        shutil.copytree(car_dir / "data", out_dir)
        return "data folder copied"
    raise RuntimeError(f"{car_dir.name} has neither data.acd nor a data folder")


# ----------------------------- sound ---------------------------------------
def remap_sound(ac_root, src_dir, dest_dir, log):
    old, new = src_dir.name, dest_dir.name
    sfx = dest_dir / "sfx"
    if not sfx.is_dir():
        log("sound: no sfx folder - the car will use default sounds")
        return
    pat = re.compile(r"(event:/cars/)" + re.escape(old) + r"(/)", re.I)
    guids = sfx / "GUIDs.txt"
    lines = []
    if guids.is_file():
        lines = guids.read_text("latin-1").splitlines()
    else:  # Kunos cars: GUIDs live in content\sfx\GUIDs.txt
        glob_g = Path(ac_root) / "content" / "sfx" / "GUIDs.txt"
        if glob_g.is_file():
            lines = [l for l in glob_g.read_text("latin-1").splitlines()
                     if pat.search(l) or l.lower().rstrip().endswith(f"bank:/{old.lower()}")]
    lines = [pat.sub(lambda m: m.group(1) + new + m.group(2), l) for l in lines]
    lines = [re.sub(r"bank:/" + re.escape(old) + r"\s*$", "bank:/" + new, l, flags=re.I)
             for l in lines]
    if lines:
        guids.write_text("\n".join(lines) + "\n", "latin-1")
    bank = next((b for b in sfx.glob("*.bank") if b.stem.lower() == old.lower()), None)
    if bank:
        bank.rename(sfx / f"{new}.bank")
    log(f"sound: {len(lines)} GUID line(s) remapped to {new}"
        + ("" if bank else " (no <car>.bank found - check sound in game)"))


# ----------------------------- clone ---------------------------------------
def _ignore(_dir, names):
    return [n for n in names if n.lower().endswith(SKIP_SUFFIXES)]


def clone_car(ac_root, src_dir, new_folder, display_name="", drift=True,
              gearing=True, log=print, before_drift=None, flame_fix=True,
              keep_own_flames=False):
    """Copy src_dir to content\\cars\\<new_folder>; returns the new Path.
    before_drift(dest_dir) runs after the copy (e.g. to write unsaved skin edits).
    keep_own_flames: the drift package keeps the car's own flames.ini (positions)."""
    src_dir = Path(src_dir).resolve()
    if not new_folder or new_folder[0] not in TAG_SYMBOLS:
        new_folder = "$" + new_folder       # every new car folder starts with a group tag symbol
    if not FOLDER_RE.match(new_folder):
        raise ValueError("folder name: use letters, digits, _ and - only")
    dest = src_dir.parent / new_folder
    if dest.exists():
        raise FileExistsError(f"{new_folder} already exists")
    log(f"copying {src_dir.name} -> {new_folder} ...")
    dest.mkdir()
    try:
        for item in src_dir.iterdir():
            if item.name.lower() in SKIP_NAMES or item.name.lower().endswith(SKIP_SUFFIXES):
                continue
            if item.is_dir():
                shutil.copytree(item, dest / item.name, ignore=_ignore)
            else:
                shutil.copy2(item, dest / item.name)
        log("data: " + source_data(src_dir, dest / "data"))

        ui = dest / "ui" / "ui_car.json"
        if ui.is_file():
            try:
                meta = json.loads(ui.read_bytes().decode("utf-8-sig", "replace"), strict=False)
            except ValueError:
                meta = None
            if isinstance(meta, dict):
                meta["name"] = display_name or f"{meta.get('name', src_dir.name)} Drift"
                tags = meta.get("tags") if isinstance(meta.get("tags"), list) else []
                if drift and "drift" not in [str(t).lower() for t in tags]:
                    meta["tags"] = tags + ["drift"]
                meta.pop("parent", None)
                ui.write_text(json.dumps(meta, indent=2, ensure_ascii=False), "utf-8")
                log(f"ui: name set to \"{meta['name']}\"")
            else:
                log("ui: ui_car.json unreadable - name not changed")
        remap_sound(ac_root, src_dir, dest, log)

        if before_drift:
            before_drift(dest)
        import apply_drift_mod
        if drift:
            apply_drift_mod.apply_to_car(dest, gearing=gearing, log=log, backup_first=False,
                                         gearing_resolver=gearing_data_dir, flames=flame_fix,
                                         keep_own_flames=keep_own_flames)
        else:
            # every generated car steers like the reference car, drift package or not
            log("steering (no drift package): same steering as "
                f"{apply_drift_mod.STEER_REF_NAME}")
            apply_drift_mod.apply_steering_to_car(dest, log=log)
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True)
        raise
    log(f"done: {dest}")
    return dest


_GEAR_CACHE = {}


def gearing_data_dir(car_dir):
    """An unpacked data folder for the gearing reference car (packed is fine)."""
    car_dir = Path(car_dir)
    if (car_dir / "data.acd").is_file():
        if car_dir not in _GEAR_CACHE:
            import tempfile
            tmp = Path(tempfile.mkdtemp(prefix="acgear_")) / car_dir.name / "data"
            unpack_acd(car_dir / "data.acd", car_dir.name, tmp)
            _GEAR_CACHE[car_dir] = tmp
        return _GEAR_CACHE[car_dir]
    return car_dir / "data"


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) < 2:
        sys.exit(__doc__)
    src = Path(args[0])
    root = src.resolve().parents[2]
    clone_car(root, src, args[1], args[2] if len(args) > 2 else "",
              drift="--no-drift" not in sys.argv)


if __name__ == "__main__":
    main()
