# 调色滑杆实机校准

用实测代替「LR 语义换算」的估算。只校准风格卡实际用到的调色滑杆；人像美型滑杆按轻/中/重档位给值，不在范围内。软件版本升级后需要复核。

**当前状态：尚未实测**（目标版本 10.2.5）。下表空格表示没有数据，方案卡仍按 `references/control/gui.md` 的换算表给值，并靠测量闭环收敛。

## 前提

- 用户指定一张测试照片并确认开始；照片里最好同时有人脸、高光、暗部和绿色。
- 只在该照片的副本上操作，遵守 `references/control/safety.md`。不做批量同步，不覆盖原片。
- 校准期间不改窗口大小与缩放（建议「合适」）。

## 流程

1. 在「历史」面板确认起点是未调节状态，截图作为基线 `base.png`。
2. 对每个滑杆：记录面板上的实际范围与默认值 → 输入 `+25` 截图 → 输入 `+50` 截图 → 复位为默认值。单向或 EV 滑杆按量程换等价的两档（曝光用 `+0.5` / `+1.0`）。
3. 每张截图与基线对比：
   ```bash
   uv run scripts/measure.py compare base.png step.png --crop x,y,w,h --face x,y,w,h
   ```
4. 填写结果表。全部测完后再截一张图与 `base.png` 对比，`delta` 应接近 0，否则说明有滑杆没复位。
5. 按结果改写 `gui.md` 的换算表：只改已实测的行，删掉对应的估算措辞和「待校准」提示。

## 同时核对

- RAW 色温 K 值变化与风格卡色温数值的对应（面板结构、`AI降噪` 位置及脸型/妆容滑杆名与正负方向已在像素蛋糕 10.2.5 实机核实并同步至对应文档）。

## 结果表

| 滑杆 | 面板范围 / 默认 | 观察指标 | 第一档 delta | 第二档 delta |
|---|---|---|---|---|
| 曝光 | | `luma_p50` | | |
| 对比度 | | `luma_p1` / `luma_p99` | | |
| 高光 | | `luma_p99`、`highlight_clip` | | |
| 阴影 | | `luma_p1` | | |
| 白色 | | `luma_p99` | | |
| 黑色 | | `luma_p1`、`shadow_clip` | | |
| 色温 | | `highlight_hue`、`skin_hue` | | |
| 色调 | | `highlight_hue`、`skin_hue` | | |
| 自然饱和度 | | `saturation_mean`、`skin_saturation` | | |
| 饱和度 | | `saturation_mean` | | |
| HSL 橙 饱和度 / 明度 | | `skin_saturation` / `skin_luma` | | |
| HSL 黄 饱和度 / 明度 | | `saturation_mean` / `luma_p50` | | |
| HSL 绿 饱和度 / 明度 | | `saturation_mean` / `luma_p50` | | |
| 颜色分级·阴影 | | `shadow_hue`、`shadow_chroma`（记录色轮 H 与 Lab 色相的对应） | | |
| 颗粒 | | 目测（脚本不量颗粒） | | |
