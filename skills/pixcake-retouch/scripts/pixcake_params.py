#!/usr/bin/env python3
"""pixcake-params: read/write PixCake (像素蛋糕) slider parameters directly.

Writes go to project.db `presets_config_detail` JSON ({pf, fe} items):
  paletteCfg.Common.Params             = 调色（基础还原）
  paletteCfg.AfterEffect.Common.Params = 后调色
  beautifyCfg.Params.PT_F              = 美颜/人像 (sparse; PT_* are per-person copies)
Verified 2026-12-23 on PixCake 10.2.5 macOS: backup -> quit app (SIGTERM) ->
edit fe -> reopen; GUI slider/preview follow the injected value.

Parameter schema (schema v2: pf code -> key/label/range/kind/options/source) is
reproducibly extracted by extract_params.py from PixCake's agent Web UI bundles,
experimental calibrations, and read-only project.db observations.
The schema JSON is loaded from $PIXCAKE_SCHEMA, next to this script,
~/.local/share/pixcake-params/, or ~/.local/bin/.

Usage:
  pixcake-params list
  pixcake-params show --project 486617170 --thumb 6
  pixcake-params params [keyword]          # search known parameters (label/key/group)
  pixcake-params set --project 486617170 --thumb 6 --stage after 对比度=-18 高光=-25
  pixcake-params set --project 486617170 --thumb 6 --stage beautify 瘦脸（左）=40
  pixcake-params set ... --quit-app --reopen 对比度=-18

Names: Chinese label (if unique), English key name, HSL.<颜色>.<色相|饱和度|明亮度>,
分级.阴影色相 etc., or pf:<code>. Values are in slider units.
"""
import argparse
import glob
import json
import math
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import time

BASE = os.path.expanduser("~/Library/Application Support/PixCake-qt_pro")
APP_PATHS = ["/Volumes/ExternalData/Apps/pixcake.app", "/Applications/pixcake.app"]

# Manual overrides/additions on top of the extracted schema.
# pf -> (label, min, max)
MANUAL = {
    3007: ("色温", -100, 100),    # relative in after/local; common uses K calibration below
    3008: ("色调", -100, 100),    # relative in after/local; common uses -150..168 below
    91155: ("分级.阴影色相", 0, 360),
    91156: ("分级.阴影饱和度", 0, 100),
    91158: ("分级.高光色相", 0, 360),
    91159: ("分级.高光饱和度", 0, 100),
}
HSL_COLORS = ["红", "橙", "黄", "绿", "青", "蓝", "紫", "品红"]
for i, color in enumerate(HSL_COLORS):
    for j, kind in enumerate(["色相", "饱和度", "明亮度"]):
        MANUAL[91170 + i * 3 + j] = (f"HSL.{color}.{kind}", -100, 100)

NON_SLIDER_KINDS = {"bool", "enum", "button", "string", "color", "internal"}


def load_schema():
    candidates = [
        os.environ.get("PIXCAKE_SCHEMA", ""),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "params-schema.json"),
        os.path.expanduser("~/.local/share/pixcake-params/params-schema.json"),
        os.path.expanduser("~/.local/bin/params-schema.json"),
    ]
    for path in candidates:
        if path and os.path.exists(path):
            data = json.load(open(path, encoding="utf-8"))
            schema = {p["pf"]: p for p in data["params"]}
            # CALIBRATED overlay: GUI-diff verified ranges/labels win over base
            cal_path = os.path.join(os.path.dirname(os.path.abspath(path)), "calibrated.json")
            if os.path.exists(cal_path):
                for entry in json.load(open(cal_path, encoding="utf-8")).get("params", []):
                    base = schema.setdefault(entry["pf"], {"pf": entry["pf"]})
                    base.update({k: v for k, v in entry.items() if k != "source"})
                    base["source"] = "calibrated"
            return schema
    return {}


SCHEMA = load_schema()
for pf, (label, mn, mx) in MANUAL.items():
    entry = SCHEMA.setdefault(pf, {"pf": pf, "key": label, "kind": "slider"})
    entry["label"] = label
    entry["min"], entry["max"] = mn, mx
    entry.setdefault("kind", "slider")
    entry.setdefault("default", 0)


def param_kind(pf):
    entry = SCHEMA.get(pf, {})
    return entry.get("kind") or ("slider" if entry.get("min") is not None else "internal")


def param_range(pf):
    entry = SCHEMA.get(pf, {})
    if entry.get("min") is not None and entry.get("max") is not None:
        return entry["min"], entry["max"], True
    return 0, 100, False  # assumed only for uncalibrated sliders


def guard_writable(pf):
    """Block silent 0..100 slider writes to non-slider / internal parameters."""
    entry = SCHEMA.get(pf)
    if not entry:
        return
    kind = param_kind(pf)
    if kind in NON_SLIDER_KINDS:
        opts = entry.get("options")
        opt_hint = ""
        if opts:
            opt_hint = " options=" + ", ".join(f"{o['value']}:{o['label']}" for o in opts)
        vts = entry.get("val_types")
        vt_hint = f" val_types={vts}" if vts else ""
        raise SystemExit(
            f"refusing slider write to pf{pf} ({entry.get('label') or entry.get('key')}): "
            f"kind={kind}{vt_hint}{opt_hint}"
        )


def encode(pf, value):
    guard_writable(pf)
    mn, mx, known = param_range(pf)
    if not mn <= value <= mx:
        raise SystemExit(f"value {value} out of range {mn}..{mx} for pf{pf}")
    return round((value - mn) / (mx - mn), 6), known


def decode(pf, fe):
    mn, mx, _known = param_range(pf)
    return mn + fe * (mx - mn)


# Common-stage white balance (calibrated 2026-12-23, DSC02292 GUI + DB diff):
# tint is exact linear fe=(v+150)/318 (points -20/5/7 all match to 1e-6).
# temperature is nonlinear; three exact points, interpolate in ln(K) between
# them and extrapolate with the nearest segment outside 4500..5850K.
TEMP_POINTS = [(4500, 0.454789), (5700, 0.552662), (5850, 0.562403)]


def encode_stage(stage, pf, value):
    if stage == "common" and pf == 3008:
        if not -150 <= value <= 168:
            raise SystemExit(f"色调 value {value} out of range -150..168")
        return round((value + 150) / 318, 6), True
    if stage == "common" and pf == 3007:
        if not 2000 <= value <= 50000:
            raise SystemExit(f"色温 value {value}K out of range 2000..50000")
        pts = TEMP_POINTS
        if value <= pts[0][0]:
            (k1, f1), (k2, f2) = pts[0], pts[1]
        elif value >= pts[-1][0]:
            (k1, f1), (k2, f2) = pts[-2], pts[-1]
        else:
            (k1, f1), (k2, f2) = next(
                (a, b) for a, b in zip(pts, pts[1:]) if a[0] <= value <= b[0]
            )
        fe = f1 + (f2 - f1) * (math.log(value) - math.log(k1)) / (math.log(k2) - math.log(k1))
        return round(fe, 6), True
    return encode(pf, value)


def decode_stage(stage, pf, fe):
    if stage == "common" and pf == 3008:
        return fe * 318 - 150
    if stage == "common" and pf == 3007:
        pts = TEMP_POINTS
        if fe <= pts[0][1]:
            (k1, f1), (k2, f2) = pts[0], pts[1]
        elif fe >= pts[-1][1]:
            (k1, f1), (k2, f2) = pts[-2], pts[-1]
        else:
            (k1, f1), (k2, f2) = next(
                (a, b) for a, b in zip(pts, pts[1:]) if a[1] <= fe <= b[1]
            )
        return math.exp(math.log(k1) + (fe - f1) * (math.log(k2) - math.log(k1)) / (f2 - f1))
    return decode(pf, fe)


def fmt(value):
    return f"{value:.2f}".rstrip("0").rstrip(".") if abs(value - round(value)) > 1e-9 else str(int(round(value)))


PRIORITY = {
    "曝光": 3000, "对比度": 3002, "高光": 3003, "阴影": 3004, "饱和度": 3006,
    "色温": 3007, "色调": 3008, "白色": 3020, "黑色": 3021, "清晰度": 3022,
    "鲜艳度": 90014, "祛雾": 90152, "颗粒": 8200, "颗粒效果": 8200, "亮度": 21001,
    "纹理": 44799,
}


def resolve_name(name):
    if name.startswith("pf:"):
        return int(name[3:])
    if name in PRIORITY:
        return PRIORITY[name]
    by_label = [pf for pf, e in SCHEMA.items() if e.get("label") == name]
    if len(by_label) == 1:
        return by_label[0]
    by_key = [pf for pf, e in SCHEMA.items() if e.get("key") == name]
    if len(by_key) == 1:
        return by_key[0]
    hits = by_label or by_key
    if len(hits) > 1:
        opts = ", ".join(f"pf{pf}({SCHEMA[pf].get('key')})" for pf in sorted(hits))
        raise SystemExit(f"ambiguous param {name!r}: {opts}; use key name or pf:<code>")
    raise SystemExit(f"unknown param {name!r}; try: pixcake-params params {name}")


def project_db(project_id):
    hits = glob.glob(os.path.join(BASE, "db", "user_*", f"project_{project_id}", "project.db"))
    if not hits:
        raise SystemExit(f"project {project_id} not found under {BASE}/db")
    return hits[0]


def app_pid():
    out = subprocess.run(["pgrep", "-x", "pixcake"], capture_output=True, text=True)
    pids = out.stdout.split()
    return int(pids[0]) if pids else None


def quit_app():
    pid = app_pid()
    if not pid:
        return
    os.kill(pid, signal.SIGTERM)
    for _ in range(30):
        time.sleep(0.5)
        if not app_pid():
            return
    raise SystemExit("PixCake did not quit after SIGTERM; aborting before any write")


def reopen_app():
    for path in APP_PATHS:
        if os.path.exists(path):
            subprocess.run(["open", path], check=False)
            return
    print("warning: pixcake.app not found to reopen", file=sys.stderr)


def backup_db(db_path):
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest = f"/tmp/pixcake-backups/{stamp}"
    os.makedirs(dest, exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        src = db_path + suffix
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(dest, "project.db" + suffix))
    return dest


def get_detail(con, thumb_id):
    row = con.execute(
        "SELECT id, beautifyCfg, paletteCfg FROM presets_config_detail WHERE thumbId=? ORDER BY id DESC",
        (thumb_id,),
    ).fetchone()
    if not row:
        raise SystemExit(
            f"thumb {thumb_id} has no presets_config_detail row yet; "
            "open the image once in PixCake (and nudge any slider) to create it, then retry"
        )
    return row


def cmd_list(_args):
    for db in sorted(glob.glob(os.path.join(BASE, "db", "user_*", "project_*", "project.db"))):
        project_id = os.path.basename(os.path.dirname(db)).removeprefix("project_")
        try:
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            thumbs = con.execute(
                "SELECT id, originalImagePath, optStatus, starLevel FROM thumbnail ORDER BY id"
            ).fetchall()
            details = {r[0] for r in con.execute("SELECT thumbId FROM presets_config_detail")}
            con.close()
        except sqlite3.Error:
            continue  # stale/empty project dirs
        if not thumbs:
            continue
        print(f"project {project_id}  ({len(thumbs)} images)")
        for tid, path, opt, star in thumbs:
            mark = "params" if tid in details else "no-params"
            print(f"  thumb {tid}: {os.path.basename(path or '?')} opt={opt} star={star} [{mark}]")


def describe_items(items, only_changed=True, stage=None):
    lines = []
    for item in items:
        pf = item.get("pf")
        if "fe" not in item:
            continue
        fe = item["fe"]
        entry = SCHEMA.get(pf, {})
        kind = param_kind(pf)
        label = entry.get("label") or entry.get("key") or f"pf{pf}"
        if stage == "common" and pf in (3007, 3008):
            unit = "K" if pf == 3007 else ""
            lines.append(f"    {label} = {fmt(decode_stage(stage, pf, fe))}{unit}  (pf{pf} fe{fe})")
            continue
        if kind == "internal":
            if only_changed and fe in (0.0, 0.5, 1.0, -1.0):
                continue
            lines.append(f"    {label} = fe{fe}  (pf{pf}, internal)")
            continue
        if kind == "bool":
            val_s = "on" if fe > 0.5 else "off"
            if only_changed and fe == 0.0:
                continue
            lines.append(f"    {label} = {val_s}  (pf{pf} fe{fe}, bool)")
            continue
        mn, mx, known = param_range(pf)
        default = entry.get("default", mn)
        if isinstance(default, bool) or isinstance(default, str):
            default = mn
        default_fe = (default - mn) / (mx - mn) if mx > mn else 0
        if only_changed and known and abs(fe - default_fe) < 1e-9:
            continue
        if only_changed and not known and fe in (0.0, 0.5, 1.0, -1.0):
            continue
        suffix = "" if known else " (range assumed 0..100)"
        lines.append(f"    {label} = {fmt(decode(pf, fe))}  (pf{pf} fe{fe}){suffix}")
    return lines


def cmd_show(args):
    con = sqlite3.connect(f"file:{project_db(args.project)}?mode=ro", uri=True)
    row_id, beautify, palette = get_detail(con, args.thumb)
    con.close()
    pal = json.loads(palette)
    beau = json.loads(beautify)
    print(f"project {args.project} thumb {args.thumb} detail-row {row_id}")
    print("  [调色 common]")
    print("\n".join(describe_items(pal.get("Common", {}).get("Params", []),
                                   only_changed=False, stage="common")) or "    (none)")
    print("  [后调色 after] (changed only)")
    print("\n".join(describe_items(
        pal.get("AfterEffect", {}).get("Common", {}).get("Params", []))) or "    (none)")
    for i, loc in enumerate(pal.get("Local", [])):
        masks = [m.get("MaskName") for m in loc.get("Masks", [])]
        feather = loc.get("MaskFeather")
        print(f"  [局部 local {i}] masks={masks}"
              + (f" 羽化={fmt(feather * 100)}" if feather is not None else ""))
        try:
            sp = json.loads(loc.get("StrParams") or "{}")
            items = sp.get("Params", []) if isinstance(sp, dict) else sp
        except (ValueError, TypeError):
            items = []
        print("\n".join(describe_items(items, only_changed=False)) or "    (none)")
    for cat, arr in beau.get("Params", {}).items():
        lines = describe_items(arr)
        if lines:
            print(f"  [美颜 beautify {cat}] (changed only)")
            print("\n".join(lines))


def format_spec(e):
    kind = e.get("kind") or ("slider" if e.get("min") is not None else "internal")
    if kind == "slider":
        return f"{fmt(e['min'])}..{fmt(e['max'])}" if e.get("min") is not None else "range?"
    if kind == "enum" and e.get("options"):
        return f"enum({len(e['options'])})"
    if kind == "button" and e.get("options"):
        return f"button({len(e['options'])})"
    return kind


def cmd_params(args):
    keyword = args.keyword or ""
    hits = [
        e for e in SCHEMA.values()
        if keyword in (e.get("label") or "")
        or keyword in (e.get("key") or "")
        or keyword in (e.get("group") or "")
        or keyword == f"pf{e['pf']}"
        or keyword == str(e["pf"])
    ]
    for e in sorted(hits, key=lambda e: e["pf"]):
        grp = f"  [{e['group']}]" if e.get("group") else ""
        src = f"  ({e['source']})" if e.get("source") in ("db_name", "internal") else ""
        print(f"pf{e['pf']:<7} {e.get('label') or '-':<24} {e.get('key') or '-':<36} {format_spec(e):<12}{grp}{src}")
    print(f"-- {len(hits)} params (schema total {len(SCHEMA)})")


def parse_assignment(text):
    if "=" not in text:
        raise SystemExit(f"expected NAME=VALUE, got {text!r}")
    name, _, raw = text.partition("=")
    name = name.strip()
    try:
        value = float(raw)
    except ValueError:
        raise SystemExit(f"bad numeric value in {text!r}")
    return resolve_name(name), value, name


def cmd_set(args):
    feather = None
    raw_assignments = []
    for text in args.assignments:
        name = text.split("=")[0].strip()
        if args.stage == "local" and name in ("羽化", "feather"):
            feather = float(text.partition("=")[2])
            if not 0 <= feather <= 100:
                raise SystemExit("羽化 must be 0..100")
        else:
            raw_assignments.append(text)
    assignments = [parse_assignment(t) for t in raw_assignments]
    # Validate all target types & ranges BEFORE touching app state or DB.
    encoded = []
    for pf, value, name in assignments:
        fe, known = encode_stage(args.stage, pf, value)
        encoded.append((pf, value, name, fe, known))

    db = project_db(args.project)
    if app_pid() and not args.dry_run:
        if args.quit_app:
            quit_app()
        else:
            raise SystemExit(
                "PixCake is running; quit it first or pass --quit-app "
                "(writing while it runs risks being overwritten)"
            )
    con = sqlite3.connect(db)
    row_id, beautify, palette = get_detail(con, args.thumb)
    pal = json.loads(palette)
    beau = json.loads(beautify)
    if args.stage == "common":
        items = pal.setdefault("Common", {}).setdefault("Params", [])
    elif args.stage == "after":
        items = pal.setdefault("AfterEffect", {}).setdefault("Common", {}).setdefault("Params", [])
    elif args.stage == "local":
        locals_ = pal.get("Local", [])
        if not locals_:
            raise SystemExit(
                "no local masks on this image; create one in PixCake first "
                "(局部 panel), then write its sliders"
            )
        if args.mask is None:
            if len(locals_) > 1:
                names = [[m.get("MaskName") for m in loc.get("Masks", [])] for loc in locals_]
                raise SystemExit(
                    f"{len(locals_)} local masks {names}; pick one with "
                    "--mask <index|MaskName substring>"
                )
            loc = locals_[0]
        elif args.mask.isdigit():
            loc = locals_[int(args.mask)]
        else:
            hits = [
                l for l in locals_
                if any(args.mask in (m.get("MaskName") or "") for m in l.get("Masks", []))
            ]
            if len(hits) != 1:
                raise SystemExit(f"--mask {args.mask!r} matched {len(hits)} local masks")
            loc = hits[0]
        try:
            sp = json.loads(loc.get("StrParams") or "{}")
        except ValueError:
            sp = {}
        if not isinstance(sp, dict):
            sp = {"Params": sp}
        items = sp.setdefault("Params", [])
        if feather is not None:
            old_f = loc.get("MaskFeather")
            print(f"羽化: {old_f} -> {feather / 100}  (value {fmt(feather)})")
            loc["MaskFeather"] = feather / 100
    else:  # beautify
        items = beau.setdefault("Params", {}).setdefault(args.category, [])
        beau["IsNoneEffect"] = False

    by_pf = {item.get("pf"): item for item in items}
    for pf, value, name, fe, known in encoded:
        old = by_pf.get(pf, {}).get("fe")
        label = SCHEMA.get(pf, {}).get("label") or name
        warn = "" if known else "  [range assumed 0..100]"
        print(f"{label} (pf{pf}): fe {old} -> {fe}  (value {fmt(value)}){warn}")
        if pf in by_pf:
            by_pf[pf]["fe"] = fe
            by_pf[pf].pop("se", None)
        else:
            items.append({"pf": pf, "fe": fe})
    if args.stage == "local":
        loc["StrParams"] = json.dumps(sp, ensure_ascii=False, separators=(",", ":"))
    if args.dry_run:
        print("dry-run: nothing written")
        con.close()
        return
    dest = backup_db(db)
    con.execute(
        "UPDATE presets_config_detail SET beautifyCfg=?, paletteCfg=? WHERE id=?",
        (json.dumps(beau, ensure_ascii=False, separators=(",", ":")),
         json.dumps(pal, ensure_ascii=False, separators=(",", ":")), row_id),
    )
    con.commit()
    ok = con.execute("PRAGMA integrity_check").fetchone()[0]
    con.close()
    print(f"written. backup: {dest}  integrity: {ok}")
    if args.reopen:
        reopen_app()
        print("PixCake reopened")


def main():
    parser = argparse.ArgumentParser(prog="pixcake-params", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    p_show = sub.add_parser("show")
    p_show.add_argument("--project", required=True)
    p_show.add_argument("--thumb", required=True, type=int)
    p_params = sub.add_parser("params")
    p_params.add_argument("keyword", nargs="?")
    p_set = sub.add_parser("set")
    p_set.add_argument("--project", required=True)
    p_set.add_argument("--thumb", required=True, type=int)
    p_set.add_argument("--stage", choices=["common", "after", "beautify", "local"], default="after")
    p_set.add_argument("--mask", default=None,
                       help="local stage: mask index or MaskName substring (e.g. Background)")
    p_set.add_argument("--category", default="PT_F",
                       help="beautify person category (PT_F/PT_M/PT_C/PT_O/PT_O_M/COMMON)")
    p_set.add_argument("--quit-app", action="store_true", help="SIGTERM PixCake before writing")
    p_set.add_argument("--reopen", action="store_true", help="reopen PixCake after writing")
    p_set.add_argument("--dry-run", action="store_true")
    p_set.add_argument("assignments", nargs="+", metavar="NAME=VALUE")
    args = parser.parse_args()
    {"list": cmd_list, "show": cmd_show, "params": cmd_params, "set": cmd_set}[args.cmd](args)


if __name__ == "__main__":
    main()
