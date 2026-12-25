"""运行：uv run --with pytest --with pillow --with numpy pytest scripts/test_measure.py"""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).parent))
import measure  # noqa: E402

SKIN = (220, 170, 140)


def solid(tmp_path, name, color, size=(100, 100), patches=()):
    img = Image.new("RGB", size, color)
    for box, fill in patches:
        img.paste(fill, box)
    path = tmp_path / name
    img.save(path)
    return path


def style_file(tmp_path, body):
    path = tmp_path / "style.md"
    path.write_text(f"# 测试\n\n## 目标指纹\n\n```yaml\n{body}\n```\n\n## 自检标准\n", encoding="utf-8")
    return path


def test_neutral_gray(tmp_path):
    s = measure.stats(solid(tmp_path, "g.png", (128, 128, 128)))
    assert s["luma_p1"] == s["luma_p50"] == s["luma_p99"] == 128
    assert s["highlight_clip"] == 0 and s["shadow_clip"] == 0
    assert s["saturation_mean"] == 0
    assert s["shadow_chroma"] < 1
    assert s["shadow_hue"] is None  # 无色偏时色相没有意义
    assert "skin_hue" not in s


def test_clipping_is_percent(tmp_path):
    path = solid(tmp_path, "c.png", (128, 128, 128),
                 patches=[((0, 0, 100, 10), (255, 255, 255)), ((0, 10, 100, 30), (0, 0, 0))])
    s = measure.stats(path)
    assert s["highlight_clip"] == 10
    assert s["shadow_clip"] == 20


def test_cool_shadows_neutral_highlights(tmp_path):
    path = solid(tmp_path, "s.png", (200, 200, 200), patches=[((0, 0, 100, 50), (40, 65, 75))])
    s = measure.stats(path)
    assert 190 < s["shadow_hue"] < 260
    assert s["shadow_chroma"] > 3
    assert s["highlight_chroma"] < 1


def test_skin_only_from_face_box(tmp_path):
    path = solid(tmp_path, "f.png", (60, 120, 60), patches=[((20, 20, 60, 60), SKIN)])
    s = measure.stats(path, face=(10, 10, 60, 60))
    assert 45 < s["skin_hue"] < 75
    assert s["skin_luma"] == pytest.approx(179, abs=2)
    assert 0 < s["skin_ratio"] < 100


def test_crop_uses_original_coordinates_for_face(tmp_path):
    path = solid(tmp_path, "x.png", (0, 0, 0), size=(200, 100),
                 patches=[((100, 0, 200, 100), (128, 128, 128)), ((120, 20, 160, 60), SKIN)])
    s = measure.stats(path, crop=(100, 0, 100, 100), face=(120, 20, 40, 40))
    assert s["shadow_clip"] == 0
    assert s["skin_ratio"] == 100


def test_face_outside_crop_is_error(tmp_path):
    path = solid(tmp_path, "o.png", SKIN)
    with pytest.raises(ValueError):
        measure.stats(path, crop=(0, 0, 50, 50), face=(60, 60, 20, 20))


def test_no_skin_pixels_warns(tmp_path):
    s = measure.stats(solid(tmp_path, "n.png", (30, 90, 200)), face=(0, 0, 100, 100))
    assert s["skin_hue"] is None
    assert s["warnings"]


def test_compare_reports_delta(tmp_path):
    a = solid(tmp_path, "a.png", (100, 100, 100))
    b = solid(tmp_path, "b.png", (130, 130, 130))
    result = measure.compare(a, b)
    assert result["delta"]["luma_p50"] == 30
    assert result["delta"]["shadow_hue"] is None


def test_hue_delta_wraps():
    assert measure.hue_delta(350, 10) == 20
    assert measure.hue_delta(10, 350) == -20


def test_check_pass_fail_skip(tmp_path):
    img = solid(tmp_path, "k.png", (128, 128, 128))
    style = style_file(tmp_path, "luma_p50: [150, 180]\nluma_p1: [0, 200]\n"
                                 "highlight_clip_max: [0, 1]\nshadow_hue: [200, 260]\nskin_hue: [45, 70]")
    result = measure.check(img, style)
    items = result["items"]
    assert items["luma_p50"] == {"value": 128, "target": [150, 180], "status": "偏低", "off_by": 22}
    assert items["luma_p1"]["status"] == "达标"
    assert items["highlight_clip_max"]["status"] == "达标"
    assert items["shadow_hue"]["status"] == "跳过"
    assert items["skin_hue"]["status"] == "跳过"
    assert result["summary"] == {"达标": 2, "不达标": 1, "跳过": 2}


def test_check_wrapping_hue_range(tmp_path):
    img = solid(tmp_path, "r.png", (150, 80, 110))  # 洋红偏红，Lab 色相接近 0°
    style = style_file(tmp_path, "shadow_hue: [330, 30]")
    assert measure.check(img, style)["items"]["shadow_hue"]["status"] == "达标"


def test_unknown_field_is_error(tmp_path):
    img = solid(tmp_path, "u.png", (128, 128, 128))
    with pytest.raises(ValueError):
        measure.check(img, style_file(tmp_path, "lumaP50: [1, 2]"))


def test_missing_fingerprint_is_error(tmp_path):
    img = solid(tmp_path, "m.png", (128, 128, 128))
    card = tmp_path / "empty.md"
    card.write_text("# 无指纹\n", encoding="utf-8")
    with pytest.raises(ValueError):
        measure.check(img, card)


def test_variant_selects_block(tmp_path):
    img = solid(tmp_path, "v.png", (128, 128, 128))
    card = tmp_path / "two.md"
    card.write_text("## 目标指纹\n\n### a\n\n```yaml\nluma_p50: [0, 10]\n```\n\n"
                    "### b\n\n```yaml\nluma_p50: [120, 130]\n```\n", encoding="utf-8")
    assert measure.check(img, card, variant="b")["items"]["luma_p50"]["status"] == "达标"
    with pytest.raises(ValueError):
        measure.check(img, card)


def test_cli_outputs_json(tmp_path):
    img = solid(tmp_path, "cli.png", (128, 128, 128))
    script = Path(__file__).parent / "measure.py"
    out = subprocess.run([sys.executable, str(script), "stats", str(img)],
                         capture_output=True, text=True, check=True).stdout
    assert json.loads(out)["luma_p50"] == 128


def _fake_sips_runner(color):
    def _run(cmd, capture_output=True, text=True):
        out_path = Path(cmd[cmd.index("--out") + 1])
        Image.new("RGB", (60, 60), color).save(out_path, format="PNG")
        return subprocess.CompletedProcess(cmd, 0, "", "")
    return _run


def test_heic_decodes_via_sips(tmp_path, monkeypatch):
    heic = tmp_path / "photo.HEIC"
    heic.write_bytes(b"placeholder")
    monkeypatch.setattr(measure.shutil, "which", lambda name: "/usr/bin/sips")
    monkeypatch.setattr(measure.subprocess, "run", _fake_sips_runner((160, 160, 160)))
    s = measure.stats(heic)
    assert s["luma_p50"] == 160
    assert s["warnings"] == []


def test_raw_decodes_via_sips_and_warns(tmp_path, monkeypatch):
    raw = tmp_path / "DSC02318.ARW"
    raw.write_bytes(b"placeholder")
    monkeypatch.setattr(measure.shutil, "which", lambda name: "/usr/bin/sips")
    monkeypatch.setattr(measure.subprocess, "run", _fake_sips_runner((30, 90, 200)))
    s = measure.stats(raw, face=(0, 0, 60, 60))
    assert any("RAW" in w and "sips" in w for w in s["warnings"])
    assert any("肤色像素" in w for w in s["warnings"])


def test_sips_unavailable_or_failed_raises_value_error(tmp_path, monkeypatch):
    heic = tmp_path / "bad.heic"
    heic.write_bytes(b"placeholder")
    monkeypatch.setattr(measure.shutil, "which", lambda name: None)
    with pytest.raises(ValueError, match="sips"):
        measure.stats(heic)

    monkeypatch.setattr(measure.shutil, "which", lambda name: "/usr/bin/sips")
    monkeypatch.setattr(
        measure.subprocess,
        "run",
        lambda cmd, capture_output=True, text=True: subprocess.CompletedProcess(cmd, 13, "", "error"),
    )
    with pytest.raises(ValueError, match="解码"):
        measure.stats(heic)


def _patterned(tmp_path, name, size=(120, 120), blur_radius=0, white_box=None, stripe_box=None):
    img = Image.new("RGB", size, (128, 128, 128))
    draw = ImageDraw.Draw(img)
    target = stripe_box or (20, 20, size[0] - 20, size[1] - 20)
    x0, y0, x1, y1 = target
    for x in range(x0, x1, 4):
        draw.rectangle((x, y0, x + 1, y1), fill=(240, 240, 240))
    if blur_radius:
        img = img.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    if white_box:
        draw = ImageDraw.Draw(img)
        draw.rectangle(white_box, fill=(255, 255, 255))
    path = tmp_path / name
    img.save(path)
    return path


def test_sharpness_distinguishes_sharp_edge_from_blur(tmp_path):
    sharp_path = _patterned(tmp_path, "sharp.png")
    blur_path = _patterned(tmp_path, "blur.png", blur_radius=3)
    solid_path = solid(tmp_path, "solid.png", (128, 128, 128), size=(120, 120))

    s_sharp = measure.stats(sharp_path, face=(20, 20, 80, 80))
    s_blur = measure.stats(blur_path, face=(20, 20, 80, 80))
    s_solid = measure.stats(solid_path, face=(20, 20, 80, 80))

    assert s_sharp["sharpness"] > s_blur["sharpness"] > s_solid["sharpness"] == 0.0
    assert s_sharp["face_sharpness"] > s_blur["face_sharpness"] > s_solid["face_sharpness"] == 0.0


def test_cull_ranks_burst_and_flags_soft_in_group(tmp_path):
    sharp_ok = _patterned(tmp_path, "01_sharp.png")
    soft_blur = _patterned(tmp_path, "02_soft.png", blur_radius=3)
    clipped = _patterned(tmp_path, "03_clipped.png", white_box=(0, 0, 120, 30))

    res = measure.cull([soft_blur, clipped, sharp_ok])
    by_file = {item["file"]: item for item in res["images"]}
    assert res["ranking_by_sharpness"][-1] == "02_soft.png"
    assert res["best_sharpness_file"] in ("01_sharp.png", "03_clipped.png")
    assert "soft_in_group" in by_file["02_soft.png"]["tech_flags"]
    assert "severe_highlight_clip" in by_file["03_clipped.png"]["tech_flags"]
    assert "severe_highlight_clip" not in by_file["01_sharp.png"]["tech_flags"]


def test_cull_flags_low_resolution_only_without_crop(tmp_path):
    small = _patterned(tmp_path, "small.png", size=(120, 120))
    no_crop = measure.cull([small])
    with_crop = measure.cull([small], crop=(10, 10, 100, 100))
    assert "low_resolution" in no_crop["images"][0]["tech_flags"]
    assert "low_resolution" not in with_crop["images"][0]["tech_flags"]


def test_cull_uses_face_sharpness_when_face_provided(tmp_path):
    sharp_face = _patterned(tmp_path, "sharp_face.png", size=(160, 160), stripe_box=(40, 40, 120, 120))
    img_b = Image.new("RGB", (160, 160), (128, 128, 128))
    draw_b = ImageDraw.Draw(img_b)
    for x in range(0, 36, 2):
        draw_b.rectangle((x, 0, x, 160), fill=(255, 255, 255))
    blur_face = tmp_path / "blur_face.png"
    img_b.save(blur_face)

    res = measure.cull([blur_face, sharp_face], face=(40, 40, 80, 80))
    assert res["sharpness_basis"] == "face_sharpness"
    assert res["best_sharpness_file"] == "sharp_face.png"
    assert res["ranking_by_sharpness"] == ["sharp_face.png", "blur_face.png"]


def test_cli_cull_subcommand_json(tmp_path):
    img1 = _patterned(tmp_path, "a.png")
    img2 = _patterned(tmp_path, "b.png", blur_radius=3)
    script = Path(__file__).parent / "measure.py"
    out = subprocess.run(
        [sys.executable, str(script), "cull", str(img1), str(img2)],
        capture_output=True, text=True, check=True,
    ).stdout
    data = json.loads(out)
    assert data["count"] == 2
    assert data["best_sharpness_file"] == "a.png"
    assert data["ranking_by_sharpness"] == ["a.png", "b.png"]
    assert "note" in data


def test_luma_span_and_check_field(tmp_path):
    hazy = solid(tmp_path, "hazy.png", (128, 128, 128),
                 patches=[((0, 0, 100, 30), (90, 90, 90)), ((0, 70, 100, 100), (190, 190, 190))])
    clear = solid(tmp_path, "clear.png", (128, 128, 128),
                  patches=[((0, 0, 100, 30), (15, 15, 15)), ((0, 70, 100, 100), (242, 242, 242))])
    s_hazy = measure.stats(hazy)
    s_clear = measure.stats(clear)
    assert s_hazy["luma_span"] == pytest.approx(100, abs=1)
    assert s_clear["luma_span"] == pytest.approx(227, abs=1)
    assert measure.compare(hazy, clear)["delta"]["luma_span"] == pytest.approx(127, abs=1)

    style = style_file(tmp_path, "luma_span: [200, 245]")
    assert measure.check(hazy, style)["items"]["luma_span"]["status"] == "偏低"
    assert measure.check(clear, style)["items"]["luma_span"]["status"] == "达标"


def test_neutral_box_detects_yellow_and_green_casts(tmp_path):
    pure_gray = solid(tmp_path, "ng.png", (180, 180, 180))
    s_gray = measure.stats(pure_gray, neutral=(10, 10, 40, 40))
    assert s_gray["neutral_luma"] == pytest.approx(180, abs=1)
    assert s_gray["neutral_chroma"] == 0
    assert s_gray["neutral_hue"] is None
    assert s_gray["warnings"] == []

    yellow_white = solid(tmp_path, "yw.png", (232, 224, 185))
    s_yw = measure.stats(yellow_white, neutral=(10, 10, 40, 40))
    assert 80 < s_yw["neutral_hue"] < 115
    assert s_yw["neutral_chroma"] > 6
    assert any("中性参照区" in w for w in s_yw["warnings"])

    green_dark = solid(tmp_path, "gd.png", (38, 62, 42))
    s_gd = measure.stats(green_dark, neutral=(10, 10, 40, 40))
    assert 120 < s_gd["neutral_hue"] < 165
    assert s_gd["neutral_chroma"] > 6


def test_neutral_coordinates_with_crop_and_bounds(tmp_path):
    img = solid(tmp_path, "nc.png", (255, 0, 0), size=(200, 100),
                patches=[((100, 0, 200, 100), (200, 200, 200))])
    s = measure.stats(img, crop=(100, 0, 100, 100), neutral=(120, 20, 40, 40))
    assert s["neutral_chroma"] == 0
    assert s["neutral_hue"] is None
    with pytest.raises(ValueError):
        measure.stats(img, crop=(0, 0, 100, 100), neutral=(120, 20, 40, 40))


def test_compare_neutral_delta(tmp_path):
    before = solid(tmp_path, "nb.png", (232, 224, 185))
    after = solid(tmp_path, "na.png", (222, 222, 222))
    res = measure.compare(before, after, neutral=(10, 10, 40, 40), after_neutral=(20, 20, 30, 30))
    assert res["before"]["neutral_chroma"] > 6
    assert res["after"]["neutral_chroma"] == 0
    assert res["delta"]["neutral_chroma"] < -6
    assert res["delta"]["neutral_hue"] is None


def test_cli_stats_with_neutral_flag(tmp_path):
    img = solid(tmp_path, "cli_n.png", (230, 222, 185))
    script = Path(__file__).parent / "measure.py"
    out = subprocess.run(
        [sys.executable, str(script), "stats", str(img), "--neutral", "10,10,40,40"],
        capture_output=True, text=True, check=True,
    ).stdout
    data = json.loads(out)
    assert "luma_span" in data
    assert data["neutral_chroma"] > 6
    assert 80 < data["neutral_hue"] < 115


def test_builtin_style_cards_fingerprints_load_cleanly():
    cards = sorted(
        p for p in measure.STYLE_DIR.glob("*.md") if p.name != "style-template.md"
    )
    assert len(cards) == 10
    for card in cards:
        if card.stem == "fuji-film":
            for variant in ("pro400h", "classic-chrome"):
                fp = measure.load_fingerprint(card, variant)
                assert fp
        elif card.stem == "miyazaki-hayao":
            for variant in ("summer", "twilight"):
                fp = measure.load_fingerprint(card, variant)
                assert fp
        else:
            fp = measure.load_fingerprint(card)
            assert fp
