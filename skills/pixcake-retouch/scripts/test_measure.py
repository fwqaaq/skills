"""运行：uv run --with pytest --with pillow --with numpy pytest scripts/test_measure.py"""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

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
