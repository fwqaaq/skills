#!/usr/bin/env python3
"""Extract PixCake (像素蛋糕) pf parameter schema reproducibly.

Sources (read-only; never decrypts encrypted effect.json or modifies app files):
  1. PixCake agent Web UI JS bundles:
       - dnd-overlay*.js & unified-view*.js (enums, config defs, Vue render props,
         init Sets/Maps, option lists, default maps)
       - index-CeehR_fU.js (targeted cake.pet.* i18n labels ONLY; ignores error enums)
     Explicitly skips automation-view*.js (prevents pf=1 -> scaleX / pf=524287 -> h bugs).
  2. Verified experimental calibrations (mirrors pf-mapping.md + MANUAL WB/HSL/grading).
  3. Optional read-only project.db scan (or --db-snapshot JSON):
       - Imports DB self-describing `name` fields (24 PointColorParams + pf30091)
       - Records JS-unexposed DB pf codes honestly as kind="internal" (no fabricated labels)
  4. Optional mock-cake-service*.js check to note mock-observed internal pf codes.

Usage:
  python3 extract_params.py
  python3 extract_params.py --app /Volumes/ExternalData/Apps/pixcake.app --output params-schema.json
  python3 extract_params.py --assets-dir ./js_assets --db-snapshot ./db_pfs.json --output ./params-schema.json
"""
import argparse
import glob
import json
import os
import re
import sqlite3
import sys

DEFAULT_APP_PATHS = [
    "/Volumes/ExternalData/Apps/pixcake.app",
    "/Applications/pixcake.app",
]
DEFAULT_DB_ROOT = os.path.expanduser("~/Library/Application Support/PixCake-qt_pro")

# Non-pf enum identifiers found inside PixCake JS bundles.
JUNK_ENUMS = {
    "kc", "B1", "Mi", "Patterns", "l", "O1", "_1", "K1", "W", "S",
    "qr", "QI", "jI", "Cl", "hi", "hk", "wi", "Ea", "Yt",
}
NON_PF_OBJECT_KEYS = {
    "min", "max", "default", "step", "width", "height", "dpi",
    "value", "key", "x", "y", "r", "g", "b", "opacity", "duration",
    "delay", "offset", "padding", "margin", "radius", "angle", "index",
    "count", "code", "status", "id", "start", "end",
    "filename", "stars", "flags", "FourStar", "FiveStar",
}
CSS_COLORS = set("""aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond
blue blueviolet brown burlywood cadetblue chartreuse chocolate coral cornflowerblue cornsilk
crimson cyan darkblue darkcyan darkgoldenrod darkgray darkgreen darkgrey darkkhaki darkmagenta
darkolivegreen darkorange darkorchid darkred darksalmon darkseagreen darkslateblue darkslategray
darkslategrey darkturquoise darkviolet deeppink deepskyblue dimgray dimgrey dodgerblue firebrick
floralwhite forestgreen fuchsia gainsboro ghostwhite gold goldenrod gray green greenyellow grey
honeydew hotpink indianred indigo ivory khaki lavender lavenderblush lawngreen lemonchiffon
lightblue lightcoral lightcyan lightgoldenrodyellow lightgray lightgreen lightgrey lightpink
lightsalmon lightseagreen lightskyblue lightslategray lightslategrey lightsteelblue lightyellow
lime limegreen linen magenta maroon mediumaquamarine mediumblue mediumorchid mediumpurple
mediumseagreen mediumslateblue mediumspringgreen mediumturquoise mediumvioletred midnightblue
mintcream mistyrose moccasin navajowhite navy oldlace olive olivedrab orange orangered orchid
palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru pink plum powderblue
purple rebeccapurple red rosybrown royalblue saddlebrown salmon sandybrown seagreen seashell
sienna silver skyblue slateblue slategray slategrey snow springgreen steelblue tan teal thistle
tomato turquoise violet wheat white whitesmoke yellow yellowgreen""".split())

# Verified experimental calibrations from pf-mapping.md + MANUAL in pixcake_params.py.
# Applied only to fill missing fields (or fix known label/range discrepancies noted below).
CALIBRATED = {
    3000: ("曝光", -5, 5, 0),
    3002: ("对比度", -100, 100, 0),
    3003: ("高光", -100, 100, 0),
    3004: ("阴影", -100, 100, 0),
    3006: ("饱和度", -100, 100, 0),
    3007: ("色温", -100, 100, 0),   # relative in after/local; common uses K calibration in CLI
    3008: ("色调", -100, 100, 0),   # relative in after/local; common uses -150..168 in CLI
    3020: ("白色", -100, 100, 0),
    3021: ("黑色", -100, 100, 0),
    3022: ("清晰度", -100, 100, 0),
    8200: ("颗粒效果", 0, 100, 0),
    21001: ("亮度", -100, 100, 0),
    44799: ("纹理", -100, 100, 0),
    90014: ("鲜艳度", -100, 100, 0),
    90152: ("祛雾", -100, 100, 0),
    91155: ("分级.阴影色相", 0, 360, 0),
    91156: ("分级.阴影饱和度", 0, 100, 0),
    91158: ("分级.高光色相", 0, 360, 0),
    91159: ("分级.高光饱和度", 0, 100, 0),
    # Skin / face / body / hair / makeup verified batches (2026-12-23)
    0: ("祛斑祛痘", 0, 100, 0),
    1: ("祛痘", 0, 100, 100),
    2: ("祛斑", 0, 100, 100),
    3: ("质感保留", 0, 100, 0),
    5: ("祛黑眼圈", 0, 100, 0),
    8: ("阴影立体", 0, 100, 0),
    9: ("高光立体", 0, 100, 0),
    106: ("腮红程度", 0, 100, 0),
    107: ("口红程度", 0, 100, 0),
    210: ("鼻翼", -100, 100, 0),
    212: ("鼻尖", -100, 100, 0),
    233: ("M唇", -100, 100, 0),
    405: ("瘦身", -100, 100, 0),
    410: ("脖子长度", -100, 100, 0),
    413: ("天鹅颈（左）", 0, 100, 0),
    414: ("天鹅颈（右）", 0, 100, 0),
    8001: ("眉毛粗细（左）", -100, 100, 0),
    8002: ("眉毛粗细（右）", -100, 100, 0),
    8005: ("眉距（左）", -100, 100, 0),
    8006: ("眉距（右）", -100, 100, 0),
    8009: ("眉形（左）", -100, 100, 0),
    8010: ("眉形（右）", -100, 100, 0),
    8013: ("眼高（左）", -100, 100, 0),
    8014: ("眼高（右）", -100, 100, 0),
    8015: ("眼距（左）", -100, 100, 0),
    8016: ("眼距（右）", -100, 100, 0),
    8023: ("下颌（左）", -100, 100, 0),
    8024: ("下颌（右）", -100, 100, 0),
    8025: ("瘦脸（左）", 0, 100, 0),
    8026: ("瘦脸（右）", 0, 100, 0),
    8050: ("眼睛整体大小（左）", -100, 100, 0),
    8051: ("眼睛整体大小（右）", -100, 100, 0),
    21016: ("发量调整（左）", -100, 100, 0),
    21017: ("发量调整（右）", -100, 100, 0),
    30009: ("发色统一", -100, 100, 0),
    30013: ("中性灰平整", 0, 100, 0),
    30014: ("中性灰立体", 0, 100, 0),
    30021: ("高低频磨皮（脸部）", 0, 100, 0),
    30022: ("高低频磨皮（身体）", 0, 100, 0),
    30031: ("高频增强（脸部）", -100, 100, 10),
    30032: ("低频平整（脸部）", 0, 100, 0),
    30209: ("下颌线增强", 0, 100, 0),
    90004: ("肤色透亮", 0, 100, 0),
    90007: ("皮肤红润", 0, 100, 0),
    90020: ("眼妆增强（左）", -100, 100, 0),
    90021: ("唇妆增强", -100, 100, 0),
    90080: ("祛油光（脸部）", 0, 100, 0),
    90085: ("AI肤色统一（脸部）", 0, 100, 0),
    90086: ("AI肤色统一（身体）", 0, 100, 0),
    90088: ("祛碎发", 0, 100, 0),
    90115: ("AI面部流畅", 0, 100, 0),
    90119: ("眼妆增强（右）", -100, 100, 0),
    90139: ("头发柔顺", 0, 100, 0),
    90160: ("头发光泽", 0, 100, 0),
    # Filter & RAW profile discovered in JS small enums
    300: ("滤镜程度", None, None, 0),
    30035: ("RAW配置文件应用程度", None, None, 50),
    30036: ("RAW配置文件模式", None, None, "standard"),
    90098: ("滤镜LUT路径", None, None, ""),
}
HSL_COLORS = ["红", "橙", "黄", "绿", "青", "蓝", "紫", "品红"]
for _i, _color in enumerate(HSL_COLORS):
    for _j, _kind in enumerate(["色相", "饱和度", "明亮度"]):
        CALIBRATED[91170 + _i * 3 + _j] = (f"HSL.{_color}.{_kind}", -100, 100, 0)

# Manual group/label hints for duplicate sky/bg keys whose Vue titles are generic.
GENERIC_TITLES = {"左", "右", "手动微调", "原图阴影", "取消", "确定"}

SOURCE_PRIORITY = {
    "internal": 0,
    "db_name": 1,
    "js_enum": 2,
    "js_i18n": 3,
    "js_vue": 4,
    "js_config": 5,
    "calibrated": 6,
}


def find_assets_dir(app_path=None):
    candidates = [app_path] if app_path else DEFAULT_APP_PATHS
    for path in candidates:
        if not path:
            continue
        assets = os.path.join(path, "Contents", "Resources", "www", "agent", "assets")
        if os.path.isdir(assets):
            return assets
    raise SystemExit("PixCake JS assets dir not found; pass --app or --assets-dir")


def load_first_glob(assets_dir, pattern):
    hits = sorted(glob.glob(os.path.join(assets_dir, pattern)))
    if not hits:
        return None, ""
    return hits[0], open(hits[0], encoding="utf-8", errors="replace").read()


def parse_enums(src):
    """Extract pf enum objects (3+ entries, plus clean 1-2 entry pf enums like ai/Fl/Hl)."""
    enums = {}

    def accept(name, body, min_entries):
        if name in JUNK_ENUMS:
            return
        pairs = {
            k: int(float(v))
            for k, v in re.findall(r'([A-Za-z_$][\w$]*):(\d+(?:\.\d+)?(?:e\d+)?)', body)
        }
        if len(pairs) < min_entries:
            return
        if any(k in NON_PF_OBJECT_KEYS for k in pairs):
            return
        if any(v >= 1_000_000 for v in pairs.values()):
            return
        if sum(1 for k in pairs if k.lower() in CSS_COLORS) >= min(3, len(pairs)):
            return
        if min_entries < 3:
            if not any(300 <= v < 1_000_000 for v in pairs.values()):
                return
            if any(k in ("red", "green", "blue", "yellow", "purple") for k in pairs):
                return
        enums.setdefault(name, {}).update(pairs)

    # 3+ entry flat enums
    for m in re.finditer(
        r'([A-Za-z_$][\w$]*)=\{((?:[A-Za-z_$][\w$]*:(?:\d+(?:\.\d+)?(?:e\d+)?),?){3,})\}',
        src,
    ):
        accept(m.group(1), m.group(2), 3)

    # 1-2 entry flat pf enums (ai={removeBlueVeins:44297}, Fl={mode:30036,apply:30035}, Hl={path:90098,degree:300})
    for m in re.finditer(
        r'(?:const |[,;}\s])([A-Za-z_$][\w$]*)=\{((?:[A-Za-z_$][\w$]*:\d+,?){1,2})\}(?=[;,)\s])',
        src,
    ):
        accept(m.group(1), m.group(2), 1)

    # nested enums like _l={hue:{red:91170,...},saturation:{...},lightness:{...}}
    for m in re.finditer(
        r'([A-Za-z_$][\w$]*)=\{((?:[A-Za-z_$][\w$]*:\{(?:[A-Za-z_$][\w$]*:\d+,?){3,}\},?){2,})\}',
        src,
    ):
        for sub, body in re.findall(
            r'([A-Za-z_$][\w$]*):\{((?:[A-Za-z_$][\w$]*:\d+,?){3,})\}',
            m.group(2),
        ):
            pairs = {k: int(v) for k, v in re.findall(r'([A-Za-z_$][\w$]*):(\d+)', body)}
            if not any(v >= 1_000_000 for v in pairs.values()):
                enums.setdefault(f"{m.group(1)}.{sub}", {}).update(pairs)

    return enums


def parse_alias_bindings(src, enum_names):
    """Track Vue setup aliases like `const n=$t` / `const n=Jt` / `const n=fl`."""
    bindings = []
    for m in re.finditer(r'(?:const |,)([A-Za-z_$][\w$]*)=([A-Za-z_$][\w$]*)(?=[,;)\s])', src):
        alias, target = m.group(1), m.group(2)
        if target in enum_names and alias != target:
            bindings.append((m.start(), alias, target))
    return bindings


def parse_options_list(text):
    """Parse JS array literal of `{value:...,label:"..."}` or `{label:"...",value:...}` objects."""
    opts = []
    for om in re.finditer(r'\{[^{}]+\}', text):
        chunk = om.group(0)
        vm = re.search(r'\bvalue:("[^"]*"|\'[^\']*\'|-?\d+|[A-Za-z_$][\w$.]*)', chunk)
        lm = re.search(r'\blabel:"([^"]*)"', chunk)
        if not (vm and lm):
            continue
        raw_val, label = vm.group(1), lm.group(1)
        if raw_val.startswith(('"', "'")):
            val = raw_val[1:-1]
        elif re.fullmatch(r'-?\d+', raw_val):
            val = int(raw_val)
        else:
            val = raw_val
        opts.append({"value": val, "label": label})
    return opts


def parse_option_tables(src):
    """Collect option arrays from Cl={...}, hi={...}, jI=[...], QI=[...], and Mi/aiMode."""
    tables = {}
    for container in ("Cl", "hi"):
        m = re.search(rf'\b{container}=\{{', src)
        if not m:
            continue
        obj = extract_braced(src, m.end() - 1)
        for km in re.finditer(r'([A-Za-z_$][\w$]*):\[([^\]]+)\]', obj):
            opts = parse_options_list(km.group(2))
            if opts:
                tables[f"{container}.{km.group(1)}"] = opts
                tables[km.group(1)] = opts

    for name in ("jI", "QI"):
        m = re.search(rf'\b{name}=\[([^\]]+)\]', src)
        if m:
            opts = parse_options_list(m.group(1))
            if opts:
                tables[name] = opts

    # Mi={OFF:0,AUTO:1,VERTICAL:2,HORIZONTAL:3}
    mi_m = re.search(r'Mi=\{([^}]+)\}', src)
    mi_map = {}
    if mi_m:
        mi_map = {k: int(v) for k, v in re.findall(r'([A-Za-z_$][\w$]*):(\d+)', mi_m.group(1))}
    ai_arr = re.search(r'\[\{value:Mi\.AUTO,label:"[^"]+"\}[^\]]*\]', src)
    if ai_arr and mi_map:
        opts = []
        if "OFF" in mi_map:
            opts.append({"value": mi_map["OFF"], "label": "关闭"})
        for om in parse_options_list(ai_arr.group(0)):
            if isinstance(om["value"], str) and om["value"].startswith("Mi."):
                om["value"] = mi_map.get(om["value"][3:], om["value"])
            opts.append(om)
        tables["aiMode"] = opts
    return tables


def extract_braced(src, open_idx, limit=4000):
    """Return substring from `{` at open_idx through its matching `}` (respects strings)."""
    if open_idx < 0 or open_idx >= len(src) or src[open_idx] != "{":
        return ""
    depth = 0
    in_str = None
    esc = False
    end = min(len(src), open_idx + limit)
    for i in range(open_idx, end):
        ch = src[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = None
            continue
        if ch in ('"', "'", "`"):
            in_str = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return src[open_idx : i + 1]
    return ""


def enclosing_props_object(src, pos):
    """Find the tightest `{...}` Vue props object containing pos (without jumping across parens)."""
    depth = 0
    in_str = None
    esc = False
    start = max(0, pos - 600)
    for i in range(pos, start - 1, -1):
        ch = src[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = None
            continue
        if ch in ('"', "'"):
            # Best-effort backward scan stops at matching quote only when clear
            j = i - 1
            while j >= start:
                if src[j] == ch and (j == 0 or src[j - 1] != "\\"):
                    break
                j -= 1
            i_skip = j
            continue
        if ch == "}":
            depth += 1
        elif ch == "{":
            if depth == 0:
                obj = extract_braced(src, i, limit=900)
                if obj and ("model-value" in obj or "modelValue" in obj or "param-key" in obj or "value1" in obj):
                    return i, obj
            else:
                depth -= 1
    return -1, ""


def extract_props_safe(src, pos):
    """Forward-safe enclosing `{...}` finder by checking candidate `{` positions before pos."""
    window_start = max(0, pos - 520)
    best = (-1, "")
    for i in range(window_start, pos):
        if src[i] != "{":
            continue
        # Quick reject: must not end before pos
        obj = extract_braced(src, i, limit=850)
        if not obj:
            continue
        if i + len(obj) <= pos:
            continue
        if any(tok in obj for tok in ('"model-value"', "modelValue", '"param-key"', "value1:", "value2:")):
            if best[0] == -1 or len(obj) < len(best[1]):
                best = (i, obj)
    return best


def strip_js_number(raw):
    return float(raw) if "." in raw or "e" in raw.lower() else int(raw)


def format_num(val):
    if val is None:
        return None
    if isinstance(val, bool):
        return val
    f = float(val)
    return int(f) if f.is_integer() else f


def parse_pet_i18n(index_src):
    """Targeted read of cake.pet.* strings from index-CeehR_fU.js."""
    m = re.search(r'pet:\{([^}]{0,600})\}', index_src)
    if not m:
        return {}
    body = m.group(1)
    pairs = dict(re.findall(r'([A-Za-z_]\w*):"([^"]*)"', body))
    if not pairs.get("removeHair"):
        return {}
    left = pairs.get("left", "左")
    right = pairs.get("right", "右")
    return {
        "REMOVE_HAIR": pairs["removeHair"],
        "BRIGHT_EYE_LEFT": f"{pairs.get('brightEye', '亮眼')}（{left}）",
        "BRIGHT_EYE_RIGHT": f"{pairs.get('brightEye', '亮眼')}（{right}）",
        "IRIS_LEFT": f"{pairs.get('iris', '虹膜增强')}（{left}）",
        "IRIS_RIGHT": f"{pairs.get('iris', '虹膜增强')}（{right}）",
    }


def extract_db_observations(db_root=None, db_snapshot=None):
    """Read-only observation map: str(pf) -> {pf, locations, val_types, names, samples}."""
    if db_snapshot:
        return json.load(open(db_snapshot, encoding="utf-8"))
    if not db_root or not os.path.isdir(db_root):
        return {}
    info = {}

    def rec(pf, loc, item):
        if not isinstance(pf, int) or pf < 0:
            return
        e = info.setdefault(
            str(pf),
            {"pf": pf, "locations": set(), "val_types": set(), "names": set(), "samples": []},
        )
        e["locations"].add(loc)
        for vt in ("fe", "ie", "se", "ae"):
            if vt in item:
                e["val_types"].add(vt)
        if isinstance(item.get("name"), str) and item["name"]:
            e["names"].add(item["name"])
        s = json.dumps(item, ensure_ascii=False, sort_keys=True)
        if len(e["samples"]) < 4 and s not in e["samples"]:
            e["samples"].append(s)

    for db in sorted(glob.glob(os.path.join(db_root, "db", "user_*", "project_*", "project.db"))):
        try:
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            rows = con.execute("SELECT beautifyCfg, paletteCfg FROM presets_config_detail").fetchall()
            con.close()
        except sqlite3.Error:
            continue
        for beau_s, pal_s in rows:
            if beau_s:
                try:
                    beau = json.loads(beau_s)
                    for cat, arr in (beau.get("Params") or {}).items():
                        if isinstance(arr, list):
                            for it in arr:
                                if isinstance(it, dict):
                                    rec(it.get("pf"), f"beautify.Params.{cat}", it)
                except ValueError:
                    pass
            if pal_s:
                try:
                    pal = json.loads(pal_s)
                    for sec, path in (
                        ("Common", "palette.Common.Params"),
                        ("AfterEffect", "palette.AfterEffect.Common.Params"),
                    ):
                        node = pal.get(sec) or {}
                        if sec == "AfterEffect":
                            node = node.get("Common") or {}
                        for it in (node.get("Params") or []):
                            if isinstance(it, dict):
                                rec(it.get("pf"), path, it)
                    for loc in (pal.get("Local") or []):
                        sp_s = loc.get("StrParams")
                        if not sp_s:
                            continue
                        try:
                            sp = json.loads(sp_s)
                        except (ValueError, TypeError):
                            continue
                        if isinstance(sp, dict):
                            for it in (sp.get("Params") or []):
                                if isinstance(it, dict):
                                    rec(it.get("pf"), "palette.Local.StrParams.Params", it)
                            for it in (sp.get("PointColorParams") or []):
                                if isinstance(it, dict):
                                    rec(it.get("pf"), "palette.Local.StrParams.PointColorParams", it)
                except ValueError:
                    pass

    return {
        k: {
            "pf": v["pf"],
            "locations": sorted(v["locations"]),
            "val_types": sorted(v["val_types"]),
            "names": sorted(v["names"]),
            "samples": v["samples"],
        }
        for k, v in sorted(info.items(), key=lambda kv: int(kv[0]))
    }


def extract_schema(assets_dir, db_obs=None):
    db_obs = db_obs or {}
    _, dnd_src = load_first_glob(assets_dir, "dnd-overlay*.js")
    _, uni_src = load_first_glob(assets_dir, "unified-view*.js")
    _, idx_src = load_first_glob(assets_dir, "index-CeehR_fU.js")
    _, mock_src = load_first_glob(assets_dir, "mock-cake-service*.js")
    if not dnd_src:
        raise SystemExit(f"dnd-overlay*.js not found in {assets_dir}")

    # Collect enums per UI file and combined.
    enums = {}
    for src in (dnd_src, uni_src):
        if not src:
            continue
        for en, pairs in parse_enums(src).items():
            enums.setdefault(en, {}).update(pairs)

    # Reverse lookup: key -> sorted unique (enum_name, pf)
    key_to_pfs = {}
    for en, pairs in enums.items():
        for k, pf in pairs.items():
            if pf >= 0:
                key_to_pfs.setdefault(k, set()).add((en, pf))

    schema = {}

    def record(
        pf,
        key=None,
        label=None,
        mn=None,
        mx=None,
        default=None,
        group=None,
        kind=None,
        options=None,
        source="js_enum",
        enum_name=None,
        force_key=False,
    ):
        if pf is None or pf < 0 or pf >= 1_000_000:
            return
        entry = schema.setdefault(str(pf), {"pf": pf, "key": key or f"pf_{pf}", "source": source})
        if key and (force_key or entry.get("key", "").startswith("pf_")):
            entry["key"] = key
        if enum_name and not entry.get("enum"):
            entry["enum"] = enum_name
        if label and label not in GENERIC_TITLES:
            if not entry.get("label") or SOURCE_PRIORITY.get(source, 0) > SOURCE_PRIORITY.get(entry.get("label_source", "internal"), 0):
                entry["label"] = label
                entry["label_source"] = source
        if mn is not None and mx is not None:
            if entry.get("min") is None:
                entry["min"] = format_num(mn)
                entry["max"] = format_num(mx)
        if default is not None and entry.get("default") is None:
            entry["default"] = format_num(default) if not isinstance(default, (bool, str)) else default
        if group and not entry.get("group"):
            entry["group"] = group
        if options and not entry.get("options"):
            entry["options"] = options
        if kind:
            # Prefer specific non-slider types (bool/enum/button/string/color) over fallback internal
            cur = entry.get("kind")
            if cur is None or cur == "internal":
                entry["kind"] = kind
            elif cur == "slider" and kind in ("bool", "enum", "button", "string", "color") and entry.get("min") is None:
                entry["kind"] = kind
        if SOURCE_PRIORITY.get(source, 0) > SOURCE_PRIORITY.get(entry.get("source", "internal"), 0):
            entry["source"] = source

    # Seed every discovered enum entry first so keys & enum names are known.
    for en, pairs in enums.items():
        for k, pf in pairs.items():
            record(pf, key=k, source="js_enum", enum_name=en)

    def resolve_ref(src_bindings, pos, enum_name, key_name):
        # 1) direct enum match
        if enum_name in enums and key_name in enums[enum_name]:
            return enums[enum_name][key_name]
        # 2) active Vue setup alias before pos (e.g. const n=$t -> t(n).quxiaci_dimian)
        if src_bindings:
            best_target = None
            for bpos, alias, target in src_bindings:
                if bpos > pos:
                    break
                if alias == enum_name:
                    best_target = target
            if best_target and best_target in enums and key_name in enums[best_target]:
                return enums[best_target][key_name]
        # 3) unique key across PixCake enums
        candidates = key_to_pfs.get(key_name, set())
        pfs = {pf for _, pf in candidates}
        if len(pfs) == 1:
            return next(iter(pfs))
        return None

    option_tables = {}
    for src in (dnd_src, uni_src):
        option_tables.update(parse_option_tables(src))

    for src_label, src in (("dnd", dnd_src), ("uni", uni_src)):
        if not src:
            continue
        bindings = parse_alias_bindings(src, set(enums))

        # --- Pass A: structured config objects ---
        # A1) {key:Enum.name,label:"...",range:{min,max,default,step},group:"..."}
        for m in re.finditer(
            r'\{key:([A-Za-z_$][\w$]*)\.([A-Za-z_$][\w$]*),label:"([^"]*)"'
            r'(?:,range:\{min:(-?[\d.]+),max:(-?[\d.]+)(?:,default:(-?[\d.]+))?)?'
            r'[^}]*?(?:,group:"([^"]*)")?',
            src,
        ):
            en, kn, label, mn, mx, dft, grp = m.groups()
            pf = resolve_ref(bindings, m.start(), en, kn)
            record(pf, kn, label, float(mn) if mn else None, float(mx) if mx else None,
                   float(dft) if dft else None, grp, kind="slider" if mn else None, source="js_config")

        # A2) {key:Enum.name,label:"...",min:...,max:...,default:...}
        for m in re.finditer(
            r'\{key:([A-Za-z_$][\w$]*)\.([A-Za-z_$][\w$]*),label:"([^"]*)"'
            r',min:(-?[\d.]+),max:(-?[\d.]+)(?:,default:(-?[\d.]+))?',
            src,
        ):
            en, kn, label, mn, mx, dft = m.groups()
            pf = resolve_ref(bindings, m.start(), en, kn)
            record(pf, kn, label, float(mn), float(mx), float(dft) if dft else None, kind="slider", source="js_config")

        # A3) {key:Enum.name,label:"..."} (and boolean default:!0/!1)
        for m in re.finditer(
            r'\{key:([A-Za-z_$][\w$]*)\.([A-Za-z_$][\w$]*),label:"([^"]*)"(?:,default:(![01]))?\}',
            src,
        ):
            en, kn, label, bdef = m.groups()
            pf = resolve_ref(bindings, m.start(), en, kn)
            record(
                pf, kn, label,
                default=(bdef == "!0") if bdef else None,
                kind="bool" if bdef else None,
                source="js_config",
            )

        # A4) {label:"...",key:Enum.name}
        for m in re.finditer(r'\{label:"([^"]+)",key:([A-Za-z_$][\w$]*)\.([A-Za-z_$][\w$]*)\}', src):
            label, en, kn = m.groups()
            record(resolve_ref(bindings, m.start(), en, kn), kn, label, source="js_config")

        # A5) {title:"...",leftKey:E.x,rightKey:E.y,...} (handles leftLabel/rightLabel/options/min/max/default/group)
        for m in re.finditer(
            r'\{title:"([^"]+)",leftKey:([A-Za-z_$][\w$]*)\.([A-Za-z_$][\w$]*)'
            r',rightKey:([A-Za-z_$][\w$]*)\.([A-Za-z_$][\w$]*)',
            src,
        ):
            obj = extract_braced(src, m.start(), limit=400)
            title, le, lk, re_, rk = m.groups()
            mn_m = re.search(r'\bmin:(-?[\d.]+),max:(-?[\d.]+)', obj)
            df_m = re.search(r'\bdefault:(-?[\d.]+)', obj)
            gr_m = re.search(r'\bgroup:"([^"]*)"', obj)
            ll_m = re.search(r'\bleftLabel:"([^"]*)"', obj)
            rl_m = re.search(r'\brightLabel:"([^"]*)"', obj)
            op_m = re.search(r'\boptions:(\[[^\]]+\])', obj)
            opts = parse_options_list(op_m.group(1)) if op_m else None
            mn = float(mn_m.group(1)) if mn_m else None
            mx = float(mn_m.group(2)) if mn_m else None
            dft = float(df_m.group(1)) if df_m else None
            grp = gr_m.group(1) if gr_m else None
            l_label = f"{title}（{ll_m.group(1)}）" if ll_m else f"{title}（左）"
            r_label = f"{title}（{rl_m.group(1)}）" if rl_m else f"{title}（右）"
            kind = "button" if opts else ("slider" if mn is not None else None)
            record(resolve_ref(bindings, m.start(), le, lk), lk, l_label, mn, mx, dft, grp, kind=kind, options=opts, source="js_config")
            record(resolve_ref(bindings, m.start(), re_, rk), rk, r_label, mn, mx, dft, grp, kind=kind, options=opts, source="js_config")

        # A6) {title:"...",key:E.x,...} & {key:E.x,title:"...",...} (supports options combobox!)
        for m in re.finditer(r'\{title:"([^"]+)",key:([A-Za-z_$][\w$]*)\.([A-Za-z_$][\w$]*)', src):
            obj = extract_braced(src, m.start(), limit=400)
            title, en, kn = m.groups()
            mn_m = re.search(r'\bmin:(-?[\d.]+),max:(-?[\d.]+)', obj)
            df_m = re.search(r'\bdefault:(-?[\d.]+)', obj)
            op_m = re.search(r'\boptions:(\[[^\]]+\])', obj)
            opts = parse_options_list(op_m.group(1)) if op_m else None
            record(
                resolve_ref(bindings, m.start(), en, kn), kn, title,
                float(mn_m.group(1)) if mn_m else None,
                float(mn_m.group(2)) if mn_m else None,
                float(df_m.group(1)) if df_m else None,
                kind="enum" if opts else ("slider" if mn_m else None),
                options=opts, source="js_config",
            )
        for m in re.finditer(r'\{key:([A-Za-z_$][\w$]*)\.([A-Za-z_$][\w$]*),title:"([^"]*)"', src):
            obj = extract_braced(src, m.start(), limit=450)
            en, kn, title = m.groups()
            mn_m = re.search(r'\bmin:(-?[\d.]+),max:(-?[\d.]+)', obj)
            df_m = re.search(r'\bdefault:(-?[\d.]+)', obj)
            op_m = re.search(r'\boptions:(\[[^\]]+\])', obj)
            opts = parse_options_list(op_m.group(1)) if op_m else None
            lbl = title if title else None
            record(
                resolve_ref(bindings, m.start(), en, kn), kn, lbl,
                float(mn_m.group(1)) if mn_m else None,
                float(mn_m.group(2)) if mn_m else None,
                float(df_m.group(1)) if df_m else None,
                kind="enum" if opts else ("slider" if mn_m else None),
                options=opts, source="js_config",
            )

        # A7) material defs {title:"腮红",pathKey:E.x,degreeKey:E.y,colorKey:E.z}
        for m in re.finditer(r'\{title:"([^"]+)"', src):
            obj = extract_braced(src, m.start(), limit=320)
            if not any(k in obj for k in ("pathKey:", "degreeKey:", "colorKey:", "switchKey:")):
                continue
            title = m.group(1)
            pm = re.search(r'pathKey:([A-Za-z_$][\w$]*)\.([A-Za-z_$][\w$]*)', obj)
            dm = re.search(r'degreeKey:([A-Za-z_$][\w$]*)\.([A-Za-z_$][\w$]*)', obj)
            cm = re.search(r'colorKey:([A-Za-z_$][\w$]*)\.([A-Za-z_$][\w$]*)', obj)
            sm = re.search(r'switchKey:([A-Za-z_$][\w$]*)\.([A-Za-z_$][\w$]*)', obj)
            lm = re.search(r'leftKey:([A-Za-z_$][\w$]*)\.([A-Za-z_$][\w$]*)', obj)
            rm = re.search(r'rightKey:([A-Za-z_$][\w$]*)\.([A-Za-z_$][\w$]*)', obj)
            ll = re.search(r'leftLabel:"([^"]*)"', obj)
            rl = re.search(r'rightLabel:"([^"]*)"', obj)
            if pm:
                record(resolve_ref(bindings, m.start(), pm.group(1), pm.group(2)), pm.group(2), f"{title}素材路径", kind="string", source="js_config")
            if dm:
                d_title = re.search(r'degreeTitle:"([^"]*)"', obj)
                dl = f"{title}{d_title.group(1)}" if d_title else f"{title}程度"
                record(resolve_ref(bindings, m.start(), dm.group(1), dm.group(2)), dm.group(2), dl, source="js_config")
            if cm:
                record(resolve_ref(bindings, m.start(), cm.group(1), cm.group(2)), cm.group(2), f"{title}颜色", kind="color", source="js_config")
            if sm:
                record(resolve_ref(bindings, m.start(), sm.group(1), sm.group(2)), sm.group(2), title, kind="bool", source="js_config")
            if lm:
                lbl = f"{title}（{ll.group(1)}）" if ll else f"{title}程度（左）"
                record(resolve_ref(bindings, m.start(), lm.group(1), lm.group(2)), lm.group(2), lbl, source="js_config")
            if rm:
                lbl = f"{title}（{rl.group(1)}）" if rl else f"{title}程度（右）"
                record(resolve_ref(bindings, m.start(), rm.group(1), rm.group(2)), rm.group(2), lbl, source="js_config")

        # --- Pass B: Vue render props (resolves minified aliases like t(n).xxx and .xxx.key) ---
        ref_pat = re.compile(
            r'(?:modelValue|model-value|value1|value2|param-key)[^\n,;]{0,40}?'
            r'(?:t\(([A-Za-z_$][\w$]*)\)|([A-Za-z_$][\w$]*))\.([A-Za-z_$][\w$]*)(?:\.key)?'
        )
        for m in ref_pat.finditer(src):
            alias = m.group(1) or m.group(2)
            kn = m.group(3)
            if alias in ("e", "i", "o", "t", "ht", "Cl", "hi", "Object", "Math", "String", "Number", "JSON"):
                continue
            pf = resolve_ref(bindings, m.start(), alias, kn)
            if not pf:
                continue
            oi, obj = extract_props_safe(src, m.start())
            if oi < 0:
                continue
            # Component kind hint immediately preceding props object
            prefix = src[max(0, oi - 18):oi]
            is_switch = bool(re.search(r'\(t\((?:Mt|pa)\)|,\s*t\((?:Mt|pa)\)', prefix))
            is_select = bool(re.search(r'\(t\(ba\)', prefix))
            is_slider = bool(re.search(r'\(t\((?:le|dt)\)', prefix))

            # Avoid capturing labels from nested default slot children
            head = obj.split("default:")[0]
            tm = re.search(r'(?:^|[,{])title:"([^"]+)"', head)
            lm = re.search(r'(?:^|[,{])label:"([^"]+)"', head)
            lbl = (tm.group(1) if tm else (lm.group(1) if lm else None))
            if lbl in GENERIC_TITLES:
                lbl = None
            mn_m = re.search(r'\bmin:(-?[\d.]+),max:(-?[\d.]+)', head)
            op_m = re.search(r'\boptions:(?:t\()?([A-Za-z_$][\w$]*)\)?\.([A-Za-z_$][\w$]*)', head)
            opts = None
            if op_m:
                opts = option_tables.get(f"{op_m.group(1)}.{op_m.group(2)}") or option_tables.get(op_m.group(2))
            elif "options:t(jI)" in head or "options:jI" in head:
                opts = option_tables.get("jI")
            elif "options:t(QI)" in head or "options:QI" in head:
                opts = option_tables.get("QI")

            # For paired slider t(dt), append （左）/（右） for value1 vs value2
            if is_slider and "value1" in head and "value2" in head and lbl:
                if f"value1:e.modelValue[t({alias}).{kn}]" in head or f"value1:e.modelValue[{alias}.{kn}]" in head:
                    l1 = re.search(r'label1:"([^"]+)"', head)
                    lbl = f"{lbl}（{l1.group(1) if l1 else '左'}）"
                elif f"value2:e.modelValue[t({alias}).{kn}]" in head or f"value2:e.modelValue[{alias}.{kn}]" in head:
                    l2 = re.search(r'label2:"([^"]+)"', head)
                    lbl = f"{lbl}（{l2.group(1) if l2 else '右'}）"

            # Skip attaching parent Mt switch title to a child slider inside a nested param-key
            if (
                f'modelValue[t({alias}).{kn}]' not in head
                and f'modelValue[{alias}.{kn}]' not in head
                and f'modelValue[t({alias}).{kn}.key]' not in head
                and f'modelValue[{alias}.{kn}.key]' not in head
                and f't({alias}).{kn}]' not in head
            ):
                continue

            kind = None
            if is_select or opts:
                kind = "enum"
            elif is_switch or "!!" in head.split(kn)[0][-16:]:
                kind = "bool"
            elif is_slider or mn_m or "origin:" in head:
                kind = "slider"
            record(
                pf, kn, lbl,
                float(mn_m.group(1)) if mn_m else None,
                float(mn_m.group(2)) if mn_m else None,
                kind=kind, options=opts, source="js_vue",
            )

        # --- Pass C: initializer Sets/Maps & default maps ---
        # C1) Detect string/enum/bool initializer Sets inside `function XX(){...}`
        for fm in re.finditer(r'function\s+[A-Za-z_$][\w$]*\(\)\{', src):
            body = extract_braced(src, fm.end() - 1, limit=1800)
            if "new Set(" not in body and "new Map(" not in body:
                continue
            set_vars = {}
            for sm in re.finditer(r'(?:const |let |,)([A-Za-z_$][\w$]*)=new Set\(\[([^\]]+)\]\)', body):
                var, items = sm.group(1), sm.group(2)
                refs = re.findall(r'([A-Za-z_$][\w$]*)\.([A-Za-z_$][\w$]*)', items)
                set_vars[var] = refs
            for var, refs in set_vars.items():
                kind = None
                if re.search(rf'\b{var}\.has\([^)]+\)\?(?:[a-zA-Z_$]\w*\[[^\]]+\]=)""', body) or re.search(rf'\b{var}\.has\([^)]+\)\|\|[a-zA-Z_$]\w*\.has\([^)]+\)\?[a-zA-Z_$]\w*\[[^\]]+\]=""', body):
                    kind = "string"
                elif re.search(rf'\b{var}\.has\([^)]+\)\?(?:[a-zA-Z_$]\w*\[[^\]]+\]=)![01]', body):
                    kind = "bool"
                elif re.search(rf'\b{var}\.has\([^)]+\)\?(?:[a-zA-Z_$]\w*\[[^\]]+\]=)(?:[^:]+\?)?"-?[012]"', body):
                    kind = "enum"
                if kind:
                    for en, kn in refs:
                        pf = resolve_ref(bindings, fm.start(), en, kn)
                        eff_kind = "color" if (kind == "string" and "color" in kn.lower()) else kind
                        record(pf, kn, kind=eff_kind, source="js_enum")
            for mm in re.finditer(r'\[([A-Za-z_$][\w$]*)\.([A-Za-z_$][\w$]*),(![01])\]', body):
                pf = resolve_ref(bindings, fm.start(), mm.group(1), mm.group(2))
                record(pf, mm.group(2), default=(mm.group(3) == "!0"), kind="bool", source="js_enum")

        # C2) Default value maps `{[E.k]:number | bool | "str"}`
        for dm in re.finditer(r'\[([A-Za-z_$][\w$]*)\.([A-Za-z_$][\w$]*)\]:(-?[\d.]+|![01]|"[^"]*")', src):
            en, kn, raw_val = dm.groups()
            pf = resolve_ref(bindings, dm.start(), en, kn)
            if not pf:
                continue
            if raw_val in ("!0", "!1"):
                record(pf, kn, default=(raw_val == "!0"), kind="bool", source="js_enum")
            elif raw_val.startswith('"'):
                val = raw_val[1:-1]
                kind = "color" if "color" in kn.lower() else ("string" if val == "" else None)
                record(pf, kn, default=val, kind=kind, source="js_enum")
            else:
                record(pf, kn, default=strip_js_number(raw_val), source="js_enum")

    # Attach known option tables directly for mode/enum keys that build options dynamically.
    for p_entry in schema.values():
        k = p_entry["key"]
        if k in option_tables and not p_entry.get("options"):
            p_entry["options"] = option_tables[k]
            p_entry["kind"] = "enum"
        elif k == "kouxiangbaoliu" and option_tables.get("kouxiangBaoliuFanwei"):
            p_entry["options"] = option_tables["kouxiangBaoliuFanwei"]
            p_entry["kind"] = "enum"
        elif k == "type" and p_entry["pf"] == 3009 and option_tables.get("jI"):
            p_entry["options"] = option_tables["jI"]
            p_entry["kind"] = "enum"
        elif p_entry["pf"] == 30036 and option_tables.get("QI"):
            p_entry["options"] = option_tables["QI"]
            p_entry["kind"] = "enum"
        if p_entry["pf"] == 3009 and not p_entry.get("label"):
            p_entry["label"] = "白平衡模式"
        elif p_entry["pf"] == 21060 and not p_entry.get("label"):
            p_entry["label"] = "AI透视矫正模式"
        elif p_entry["pf"] == 90173 and not p_entry.get("label"):
            p_entry["label"] = "眼睛大小对称参照模式"

    # Explicit UI labels verified directly in dnd-overlay templates where the label sits
    # on a parent wrapper or sibling heading instead of inside the leaf widget props.
    WRAPPER_LABELS = {
        21012: ("纯色背景祛瑕疵-地面", "slider"),
        21013: ("纯色背景祛瑕疵-背景", "slider"),
        21014: ("抠像保留范围", "enum"),
        21042: ("AI保留阴影", "bool"),
        21043: ("AI保留阴影程度", "slider"),
        21044: ("纯色背景光影均匀程度", "slider"),
        21047: ("AI保留阴影混合模式", "enum"),
        21048: ("纯色背景光影均匀明度", "slider"),
        21052: ("纯色背景光影均匀", "bool"),
        21053: ("纯色背景光影均匀模式", "enum"),
        21055: ("衣服祛瑕疵", "slider"),
        21056: ("衣服边缘平整-道具保护", "bool"),
        21072: ("AI校准白平衡", "bool"),
        21075: ("祛背景色反光", "bool"),
        21138: ("衣服祛汗渍", "slider"),
        21002: ("背景填充模式", "enum"),
        21031: ("阴影混合模式", "enum"),
        30018: ("纯色背景祛穿帮", "bool"),
        30019: ("纯色背景祛穿帮模式", "enum"),
        34583: ("背景布祛褶皱", "slider"),
        35040: ("水平翻转天空", "bool"),
        90035: ("纯色背景祛瑕疵", "bool"),
        90036: ("纯色背景祛瑕疵模式", "enum"),
        90038: ("纯色背景祛色彩断层", "bool"),
        90039: ("纯色背景祛色彩断层模式", "enum"),
        90061: ("纯色背景祛瑕疵程度", "slider"),
        90141: ("衣服边缘平整", "slider"),
        90201: ("背景混合模式", "enum"),
        91102: ("镜头厂商", "string"),
        91103: ("镜头型号", "string"),
        40100: ("淡妆/卸妆开关", "bool"),
        40115: ("全脸减淡开关", "bool"),
    }
    for pf, (lbl, kind) in WRAPPER_LABELS.items():
        if str(pf) in schema:
            record(pf, label=lbl, kind=kind, source="js_vue")

    # Disambiguate duplicated sky vs background & linked clothes-crease keys cleanly.
    DUP_LABELS = {
        90060: ("天空不透明度", 0, 100, "sky"),
        90111: ("天空垂直位置", -100, 100, "sky"),
        90112: ("天空水平位置", -100, 100, "sky"),
        90134: ("背景垂直位置", -100, 100, "background"),
        90135: ("背景水平位置", -100, 100, "background"),
        90136: ("背景不透明度", 0, 100, "background"),
        100013: ("衣物祛褶皱-上装", 0, 100, "clothes"),
        100014: ("衣物祛粗褶皱-上装", 0, 100, "clothes"),
        100015: ("衣物祛细褶皱-上装", 0, 100, "clothes"),
        100016: ("衣物祛褶皱-下装", 0, 100, "clothes"),
        100017: ("衣物祛粗褶皱-下装", 0, 100, "clothes"),
        100018: ("衣物祛细褶皱-下装", 0, 100, "clothes"),
    }
    for pf, (lbl, mn, mx, grp) in DUP_LABELS.items():
        if str(pf) in schema:
            e = schema[str(pf)]
            e["label"] = lbl
            e["label_source"] = "js_vue"
            e["min"] = mn
            e["max"] = mx
            e["group"] = grp
            e["kind"] = "slider"

    GROUP_TAGS = {
        21055: "clothes", 21056: "clothes", 21138: "clothes", 90141: "clothes",
        21077: "pet", 21078: "pet", 21079: "pet", 21080: "pet", 21081: "pet",
        8065: "lipMakeup", 8066: "lipMakeup", 8067: "lipMakeup",
        21043: "bgShadow", 21044: "bgEvenLight", 21048: "bgEvenLight",
        21012: "bgBlemish", 21013: "bgBlemish", 90061: "bgBlemish",
    }
    for pf, grp in GROUP_TAGS.items():
        if str(pf) in schema and not schema[str(pf)].get("group"):
            schema[str(pf)]["group"] = grp

    # --- Pass D: targeted cake.pet.* i18n ---
    pet_labels = parse_pet_i18n(idx_src)
    for k, lbl in pet_labels.items():
        pfs = key_to_pfs.get(k, set())
        for _, pf in pfs:
            record(pf, k, lbl, kind="slider", source="js_i18n")

    # --- Pass E: calibrated experimental overrides ---
    for pf, (lbl, mn, mx, dft) in CALIBRATED.items():
        entry = schema.get(str(pf))
        if not entry:
            record(pf, label=lbl, mn=mn, mx=mx, default=dft, kind="slider" if mn is not None else None, source="calibrated")
        else:
            if not entry.get("label"):
                entry["label"] = lbl
                entry["label_source"] = "calibrated"
            if mn is not None and mx is not None and entry.get("min") is None:
                entry["min"] = mn
                entry["max"] = mx
                entry.setdefault("kind", "slider")
            if dft is not None and entry.get("default") is None:
                entry["default"] = dft
            if entry.get("label_source") == "calibrated" or (mn is not None and entry.get("min") == mn and entry.get("max") == mx):
                entry["source"] = "calibrated"

    # Special: ensure pf=1 is spotless_acne (never scaleX!)
    if "1" in schema and schema["1"]["key"] != "spotless_acne":
        schema["1"]["key"] = "spotless_acne"

    # --- Pass F: DB observations (24 PointColorParams + pf30091 + unexposed internal pfs) ---
    mock_hits = set()
    if mock_src:
        for m in re.finditer(r'(?<!\w)(\d{3,6}):', mock_src):
            mock_hits.add(int(m.group(1)))

    for pf_s, obs in db_obs.items():
        pf = obs["pf"]
        names = obs.get("names") or []
        locs = obs.get("locations") or []
        vts = obs.get("val_types") or []
        samples = obs.get("samples") or []
        entry = schema.get(pf_s)
        if not entry:
            if names:
                entry = {
                    "pf": pf,
                    "key": names[0],
                    "kind": "internal",
                    "source": "db_name",
                }
            else:
                entry = {
                    "pf": pf,
                    "key": f"pf_{pf}",
                    "kind": "internal",
                    "source": "internal",
                }
                if pf in mock_hits:
                    entry["note"] = "seen in mock-cake-service without label"
            schema[pf_s] = entry
        entry["locations"] = locs
        entry["val_types"] = vts
        if samples and entry.get("source") in ("internal", "db_name"):
            entry["sample"] = samples[0]

    # --- Final kind normalization (honest, never guesses ranges) ---
    for entry in schema.values():
        k = entry.get("key", "")
        if not entry.get("kind"):
            if re.search(r'(Path|_path|makerName|lensName)$', k):
                entry["kind"] = "string"
            elif re.search(r'(Color|_color)$', k):
                entry["kind"] = "color"
            elif entry.get("options"):
                entry["kind"] = "enum"
            elif entry.get("min") is not None:
                entry["kind"] = "slider"
            elif re.search(r'(Switch|Enable|Fanzhuan|PROTECT_THING)$', k):
                entry["kind"] = "bool"
            else:
                entry["kind"] = "slider" if entry.get("label") else "internal"
        # Clean internal helper key
        entry.pop("label_source", None)
        entry.pop("enum", None)

    params = [schema[k] for k in sorted(schema, key=int)]
    return {
        "schema_version": 2,
        "source": os.path.basename(assets_dir),
        "enums": {k: len(v) for k, v in sorted(enums.items())},
        "params": params,
    }


def summarize(out):
    params = out["params"]
    by_kind = {}
    by_source = {}
    labeled = ranged = labeled_no_range = unlabeled_non_internal = 0
    for p in params:
        k = p.get("kind", "?")
        s = p.get("source", "?")
        by_kind[k] = by_kind.get(k, 0) + 1
        by_source[s] = by_source.get(s, 0) + 1
        if p.get("label"):
            labeled += 1
            if p.get("min") is not None:
                ranged += 1
            elif k == "slider":
                labeled_no_range += 1
        elif k not in ("internal", "string", "color"):
            unlabeled_non_internal += 1
    print(f"total={len(params)} labeled={labeled} ranged={ranged} slider_no_range={labeled_no_range} unlabeled_non_internal={unlabeled_non_internal}")
    print("by_kind:", json.dumps(dict(sorted(by_kind.items())), ensure_ascii=False))
    print("by_source:", json.dumps(dict(sorted(by_source.items())), ensure_ascii=False))
    rem_range = [(p["pf"], p["key"], p["label"]) for p in params if p.get("kind") == "slider" and p.get("min") is None]
    rem_unlbl = [(p["pf"], p["key"], p.get("kind")) for p in params if not p.get("label") and p.get("source") not in ("internal", "db_name")]
    print(f"\nSliders still without explicit range ({len(rem_range)}):")
    for row in rem_range:
        print(" ", row)
    print(f"\nNon-internal entries still without Chinese label ({len(rem_unlbl)}):")
    for row in rem_unlbl:
        print(" ", row)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", help="Path to pixcake.app")
    parser.add_argument("--assets-dir", help="Direct path to www/agent/assets directory")
    parser.add_argument("--db-root", default=DEFAULT_DB_ROOT, help="PixCake data root (read-only scan)")
    parser.add_argument("--db-snapshot", help="Pre-exported DB pf JSON snapshot instead of scanning live DBs")
    parser.add_argument("--no-db", action="store_true", help="Skip DB scan")
    parser.add_argument("--output", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "params-schema.json"))
    args = parser.parse_args()

    assets_dir = args.assets_dir or find_assets_dir(args.app)
    db_obs = {} if args.no_db else extract_db_observations(None if args.db_snapshot else args.db_root, args.db_snapshot)
    out = extract_schema(assets_dir, db_obs)
    with open(args.output, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    summarize(out)
    print(f"\nWrote {args.output}")


if __name__ == "__main__":
    main()
