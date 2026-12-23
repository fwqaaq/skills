# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow", "numpy"]
# ///
"""修图量化工具：测量照片的影调、色偏、肤色与清晰度，支持多图选片对比与风格指纹校验。

uv run scripts/measure.py stats <图> [--crop x,y,w,h] [--face x,y,w,h] [--neutral x,y,w,h]
uv run scripts/measure.py compare <前> <后> [--crop] [--face] [--neutral] [--after-crop] [--after-face] [--after-neutral]
uv run scripts/measure.py check <图> --style <风格卡名> [--variant 分支] [--crop] [--face]
uv run scripts/measure.py cull <图1> [图2 ...] [--crop x,y,w,h] [--face x,y,w,h]

坐标均为输入图片的像素坐标（--face、--neutral 与 --crop 使用同一坐标系）。
支持常见 PNG/JPEG/WebP/TIFF，并在 macOS 下自动通过内置 sips 解码 .HEIC/.HEIF 与相机 RAW（RAW 仅作初诊参考）。
色相为 Lab 色相角（0~360°：红≈40、肤色≈45~70、黄≈95、绿≈140、青≈200、蓝≈290），
与调色面板色轮的 H 值不是同一套刻度。
"""

import argparse
import io
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms, ImageOps

STYLE_DIR = Path(__file__).resolve().parent.parent / "references" / "styles"
HEIF_EXTS = {".heic", ".heif"}
RAW_EXTS = {".arw", ".cr2", ".cr3", ".nef", ".raf", ".dng", ".orf", ".rw2"}
RAW_PREVIEW_WARNING = (
    "RAW 经系统 sips 默认曲线解码，仅供第 0 步初诊参考；调色闭环请测像素蛋糕画布截图或导出 JPEG"
)
MIN_CHROMA_FOR_HUE = 2.0
FIELDS = {
    "luma_p1", "luma_p50", "luma_p99", "luma_span", "highlight_clip_max", "saturation_mean",
    "shadow_hue", "shadow_chroma", "highlight_hue", "highlight_chroma",
    "skin_hue", "skin_luma",
}


def _decode_via_sips(path):
    if not path.is_file():
        raise FileNotFoundError(f"找不到图片：{path}")
    sips = shutil.which("sips")
    if not sips:
        raise ValueError(
            f"当前环境无 macOS sips，无法直接测量 {path.suffix}：请改用像素蛋糕画布截图或导出的 JPEG"
        )
    with tempfile.TemporaryDirectory(prefix="pixcake_measure_", dir="/tmp") as tmp_dir:
        out_png = Path(tmp_dir) / "decoded.png"
        proc = subprocess.run(
            [sips, "-s", "format", "png", str(path), "--out", str(out_png)],
            capture_output=True, text=True,
        )
        if proc.returncode != 0 or not out_png.is_file():
            raise ValueError(
                f"sips 解码 {path.suffix} 失败：请改用像素蛋糕画布截图或导出的 JPEG（若在沙箱内可请求放行后重试）"
            )
        with Image.open(out_png) as decoded:
            img = ImageOps.exif_transpose(decoded)
            img.load()
            return img.copy()


def load_rgb(path):
    path = Path(path)
    ext = path.suffix.lower()
    if ext in HEIF_EXTS or ext in RAW_EXTS:
        img = _decode_via_sips(path)
    else:
        with Image.open(path) as raw:
            img = ImageOps.exif_transpose(raw)
            img.load()
    icc = img.info.get("icc_profile")
    img = img.convert("RGB")
    if icc:  # macOS 截图多为 Display P3，统一转到 sRGB
        img = ImageCms.profileToProfile(
            img, ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile("sRGB")
        )
    return np.asarray(img)


def cut(arr, box):
    x, y, w, h = box
    height, width = arr.shape[:2]
    if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > width or y + h > height:
        raise ValueError(f"区域 {box} 超出图像范围 {width}x{height}")
    return arr[y:y + h, x:x + w]


def to_pixels(arr, limit=2000):
    """按步长抽样（不插值，溢出比例不失真），返回 0~255 的 (N, 3)。"""
    step = max(1, math.ceil(max(arr.shape[:2]) / limit))
    return arr[::step, ::step].reshape(-1, 3).astype(np.float64)


def luma_of(rgb):
    return rgb @ np.array([0.2126, 0.7152, 0.0722])


def sharpness_of(arr, top_ratio=0.02):
    """计算二维亮度图的 Top-K% 拉普拉斯边缘能量，抗大面积虚化背景稀释。"""
    h, w = arr.shape[:2]
    if h < 3 or w < 3:
        return 0.0
    rgb = arr.astype(np.float32)
    luma = 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]
    lap = np.abs(
        luma[:-2, 1:-1] + luma[2:, 1:-1]
        + luma[1:-1, :-2] + luma[1:-1, 2:]
        - 4.0 * luma[1:-1, 1:-1]
    ).ravel()
    k = max(1, int(lap.size * top_ratio))
    top_k = np.partition(lap, lap.size - k)[lap.size - k:]
    return round(float(top_k.mean()), 2)


def saturation_of(rgb):
    high, low = rgb.max(axis=1), rgb.min(axis=1)
    return np.divide(high - low, high, out=np.zeros_like(high), where=high > 0) * 100


def lab_ab(rgb):
    c = rgb / 255
    linear = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    matrix = np.array([[0.4124, 0.3576, 0.1805],
                       [0.2126, 0.7152, 0.0722],
                       [0.0193, 0.1192, 0.9505]])
    xyz = linear @ matrix.T / matrix.sum(axis=1)  # 按 D65 白点归一化
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])


def hue_angle(a, b):
    return math.degrees(math.atan2(b, a)) % 360


def tone_region(rgb, mask):
    a, b = lab_ab(rgb[mask])
    mean_a, mean_b = a.mean(), b.mean()
    chroma = math.hypot(mean_a, mean_b)
    hue = hue_angle(mean_a, mean_b) if chroma >= MIN_CHROMA_FOR_HUE else None
    return (None if hue is None else round(hue, 1)), round(chroma, 1)


def skin_stats(rgb):
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    y = 0.299 * r + 0.587 * g + 0.114 * b
    cb = 128 - 0.168736 * r - 0.331264 * g + 0.5 * b
    cr = 128 + 0.5 * r - 0.418688 * g - 0.081312 * b
    # 阈值比常见肤色范围略宽，偏色的脸也要能量到；Cr 下限把中性灰挡在外面
    mask = (y > 40) & (cb >= 75) & (cb <= 135) & (cr >= 131) & (cr <= 180)
    ratio = round(float(mask.mean()) * 100, 1)
    result = {"skin_ratio": ratio, "skin_hue": None, "skin_saturation": None, "skin_luma": None}
    warnings = []
    if ratio < 10:
        warnings.append(f"人脸框内肤色像素仅 {ratio}%：可能色偏严重或人脸框不准，请复核")
    if mask.any():
        skin = rgb[mask]
        a, b_ = lab_ab(skin)
        angles = np.degrees(np.arctan2(b_, a))  # 肤色远离 ±180°，可直接取中位数
        result["skin_hue"] = round(float(np.median(angles)) % 360, 1)
        result["skin_saturation"] = round(float(np.median(saturation_of(skin))), 1)
        result["skin_luma"] = round(float(np.median(luma_of(skin))), 1)
    return result, warnings


def neutral_stats(rgb):
    luma_med = round(float(np.median(luma_of(rgb))), 1)
    a, b = lab_ab(rgb)
    mean_a, mean_b = float(a.mean()), float(b.mean())
    chroma = round(math.hypot(mean_a, mean_b), 1)
    hue = round(hue_angle(mean_a, mean_b), 1) if chroma >= MIN_CHROMA_FOR_HUE else None
    warnings = []
    if chroma > 6.0 and hue is not None:
        warnings.append(f"中性参照区色度 {chroma}（Lab hue {hue}°），存在明显杂色偏色，请结合固有色核查")
    return {
        "neutral_luma": luma_med,
        "neutral_hue": hue,
        "neutral_chroma": chroma,
    }, warnings


def stats(path, crop=None, face=None, neutral=None):
    arr = load_rgb(path)
    view = cut(arr, crop) if crop else arr
    rgb = to_pixels(view)
    luma = luma_of(rgb).round(3)
    p1, p25, p50, p75, p99 = np.percentile(luma, [1, 25, 50, 75, 99])
    result = {
        "size": [view.shape[1], view.shape[0]],
        "luma_p1": round(float(p1), 1),
        "luma_p50": round(float(p50), 1),
        "luma_p99": round(float(p99), 1),
        "luma_span": round(float(p99 - p1), 1),
        "highlight_clip": round(float((luma >= 250).mean()) * 100, 2),
        "shadow_clip": round(float((luma <= 5).mean()) * 100, 2),
        "saturation_mean": round(float(saturation_of(rgb).mean()), 1),
        "sharpness": sharpness_of(view, top_ratio=0.02),
    }
    result["shadow_hue"], result["shadow_chroma"] = tone_region(rgb, luma <= p25)
    result["highlight_hue"], result["highlight_chroma"] = tone_region(rgb, luma >= p75)
    result["warnings"] = []
    if Path(path).suffix.lower() in RAW_EXTS:
        result["warnings"].append(RAW_PREVIEW_WARNING)
    if face:
        if crop:
            face = (face[0] - crop[0], face[1] - crop[1], face[2], face[3])
        face_view = cut(view, face)
        skin, warnings = skin_stats(to_pixels(face_view))
        result.update(skin)
        result["face_sharpness"] = sharpness_of(face_view, top_ratio=0.05)
        result["warnings"].extend(warnings)
    if neutral:
        if crop:
            neutral = (neutral[0] - crop[0], neutral[1] - crop[1], neutral[2], neutral[3])
        neutral_view = cut(view, neutral)
        n_stats, n_warnings = neutral_stats(to_pixels(neutral_view))
        result.update(n_stats)
        result["warnings"].extend(n_warnings)
    return result


def hue_delta(before, after):
    """色相环上从 before 到 after 的最短有向角度。"""
    return (after - before + 180) % 360 - 180


def compare(before, after, crop=None, face=None, after_crop=None, after_face=None,
            neutral=None, after_neutral=None):
    a = stats(before, crop, face, neutral)
    b = stats(after, after_crop or crop, after_face or face, after_neutral or neutral)
    delta = {}
    for key, old in a.items():
        if key in ("size", "warnings") or key not in b:
            continue
        new = b[key]
        if old is None or new is None:
            delta[key] = None
        else:
            diff = hue_delta(old, new) if key.endswith("_hue") else new - old
            delta[key] = round(diff, 2)
    return {"before": a, "after": b, "delta": delta}


def load_fingerprint(card, variant=None):
    text = Path(card).read_text(encoding="utf-8")
    section = re.search(r"^## 目标指纹\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not section:
        raise ValueError(f"{card} 没有「目标指纹」小节")
    blocks = {}
    name = ""
    for heading, body in re.findall(r"^### (\S+)|^```yaml\n(.*?)^```", section[1], re.M | re.S):
        if heading:
            name = heading
        else:
            blocks[name] = body
    if not blocks:
        raise ValueError(f"{card} 的「目标指纹」没有 yaml 代码块")
    if variant is None and len(blocks) == 1:
        variant = next(iter(blocks))
    if variant not in blocks:
        raise ValueError(f"请用 --variant 指定分支：{', '.join(blocks)}")

    fingerprint = {}
    for line in blocks[variant].splitlines():
        line = line.split("#")[0].strip()
        if not line:
            continue
        match = re.fullmatch(r"(\w+):\s*\[\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\]", line)
        if not match or match[1] not in FIELDS:
            raise ValueError(f"{card} 指纹行无法识别：{line}")
        fingerprint[match[1]] = [float(match[2]), float(match[3])]
    return fingerprint


def judge(field, value, low, high):
    if field.endswith("_hue"):  # 区间允许跨 0°，如 [330, 30]
        if (value - low) % 360 <= (high - low) % 360:
            return "达标", 0
        under, over = (low - value) % 360, (value - high) % 360
        return ("偏低", under) if under <= over else ("偏高", over)
    if value < low:
        return "偏低", low - value
    if value > high:
        return "偏高", value - high
    return "达标", 0


def check(path, card, variant=None, crop=None, face=None):
    fingerprint = load_fingerprint(card, variant)
    measured = stats(path, crop, face)
    items = {}
    summary = {"达标": 0, "不达标": 0, "跳过": 0}
    for field, (low, high) in fingerprint.items():
        key = "highlight_clip" if field == "highlight_clip_max" else field
        value = measured.get(key)
        item = {"value": value, "target": [low, high]}
        if value is None:
            item["status"] = "跳过"
            item["reason"] = (
                "未提供 --face 或未检出肤色" if field.startswith("skin_") else "色偏极弱，色相无意义"
            )
        else:
            item["status"], off_by = judge(field, value, low, high)
            if off_by:
                item["off_by"] = round(off_by, 2)
        summary[item["status"] if item["status"] in ("达标", "跳过") else "不达标"] += 1
        items[field] = item
    return {"summary": summary, "items": items, "warnings": measured["warnings"]}


def cull(paths, crop=None, face=None):
    """多图横向对比与客观技术初筛，返回锐度排名、相对锐度与技术风险标签。"""
    if not paths:
        raise ValueError("请至少提供 1 张图片路径")
    raw_entries = []
    basis = "face_sharpness" if face else "sharpness"
    for p in paths:
        s = stats(p, crop=crop, face=face)
        primary = s[basis]
        raw_entries.append((p, s, primary))

    best_sharpness = max((primary for _, _, primary in raw_entries), default=0.0)
    names = [Path(p).name for p in paths]
    use_full_path = len(set(names)) != len(names)

    entries = []
    for p, s, primary in raw_entries:
        label = str(p) if use_full_path else Path(p).name
        rel = round(primary / best_sharpness * 100, 1) if best_sharpness > 0 else 0.0
        flags = []
        if crop is None and max(s["size"]) < 2048:
            flags.append("low_resolution")
        if s["highlight_clip"] > 8.0:
            flags.append("severe_highlight_clip")
        if s["shadow_clip"] > 15.0:
            flags.append("severe_shadow_clip")
        if s["luma_p50"] < 45:
            flags.append("extreme_underexposure")
        if s["luma_p50"] > 225:
            flags.append("extreme_overexposure")
        if primary < 5.0:
            flags.append("very_low_sharpness")
        if len(raw_entries) >= 2 and best_sharpness >= 8.0 and primary < 0.65 * best_sharpness:
            flags.append("soft_in_group")

        item = {
            "file": label,
            "path": str(p),
            "size": s["size"],
            "sharpness": s["sharpness"],
            "relative_sharpness": rel,
            "luma_p1": s["luma_p1"],
            "luma_p50": s["luma_p50"],
            "luma_p99": s["luma_p99"],
            "highlight_clip": s["highlight_clip"],
            "shadow_clip": s["shadow_clip"],
            "saturation_mean": s["saturation_mean"],
            "tech_flags": flags,
            "warnings": s["warnings"],
        }
        if face:
            item["face_sharpness"] = s["face_sharpness"]
            item["skin_ratio"] = s["skin_ratio"]
            item["skin_hue"] = s["skin_hue"]
            item["skin_luma"] = s["skin_luma"]
        entries.append((primary, item))

    ranking = [item["file"] for _, item in sorted(entries, key=lambda pair: pair[0], reverse=True)]
    return {
        "count": len(entries),
        "sharpness_basis": basis,
        "best_sharpness_file": ranking[0] if ranking else None,
        "ranking_by_sharpness": ranking,
        "images": [item for _, item in entries],
        "note": "脚本仅提供清晰度与曝光底线客观读数，最终去留须结合 AI 视觉核对眼神、微表情与光影构图。",
    }


def parse_box(text):
    parts = text.split(",")
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("格式应为 x,y,w,h")
    return tuple(int(p) for p in parts)


def resolve_card(name):
    path = Path(name)
    if path.is_file():
        return path
    path = STYLE_DIR / f"{name.removesuffix('.md')}.md"
    if not path.is_file():
        raise ValueError(f"找不到风格卡：{name}")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for command, images in (("stats", ["image"]), ("compare", ["before", "after"]), ("check", ["image"])):
        sub = commands.add_parser(command)
        for name in images:
            sub.add_argument(name)
        sub.add_argument("--crop", type=parse_box)
        sub.add_argument("--face", type=parse_box)
        if command in ("stats", "compare"):
            sub.add_argument("--neutral", type=parse_box)
        if command == "compare":
            sub.add_argument("--after-crop", type=parse_box)
            sub.add_argument("--after-face", type=parse_box)
            sub.add_argument("--after-neutral", type=parse_box)
        if command == "check":
            sub.add_argument("--style", required=True)
            sub.add_argument("--variant")
    cull_sub = commands.add_parser("cull")
    cull_sub.add_argument("images", nargs="+")
    cull_sub.add_argument("--crop", type=parse_box)
    cull_sub.add_argument("--face", type=parse_box)
    args = parser.parse_args()

    try:
        if args.command == "stats":
            result = stats(args.image, args.crop, args.face, args.neutral)
        elif args.command == "compare":
            result = compare(
                args.before, args.after, args.crop, args.face,
                args.after_crop, args.after_face, args.neutral, args.after_neutral,
            )
        elif args.command == "cull":
            result = cull(args.images, args.crop, args.face)
        else:
            result = check(args.image, resolve_card(args.style), args.variant, args.crop, args.face)
    except (ValueError, OSError) as error:
        print(f"错误：{error}", file=sys.stderr)
        sys.exit(2)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
