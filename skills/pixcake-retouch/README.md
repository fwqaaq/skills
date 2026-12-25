# pixcake-retouch

面向像素蛋糕（PixCake 10.2.5）的商业级 AI 修图指导与操控 skill，当前版本 `2.1.0`。

覆盖选片、诊断、顾问交互拍板、裁剪、去灰、93 款滤镜和自定义 LUT。同时涵盖三档人像精修、皮相/骨相美学、蒙版、风格与导出。配套脚本 `scripts/measure.py`。

## 安装

```bash
npx skills add fwqaaq/skills --skill pixcake-retouch -g
```

安装后，提到“像素蛋糕”“选片”“构图”“通透”“滤镜”“LUT”“调色”即可触发。上传照片请求挑片或方案同样触发。

## 五步修图闭环

1. **确认操控通道**：默认直写 `project.db` 滑杆，创建类动作走 GUI，按需配合官方 MCP 或人工执行。
2. **选片分流与诊断**：多图先跑 `scripts/measure.py cull` 完成三级分流，单图跑 `stats` 做 6 维诊断、硬伤预警和面部逐项过筛。
3. **顾问交互与方案卡**：单点诉求先做 6 维推理并给首推建议。经 1 轮交互拍板后，按场景红线与档位输出完整方案卡。
4. **分阶段执行**：按「镜头调整 → 透视拉直 → 裁剪 → 还原 → 人像 → 背景 → 风格 → 蒙版 → 颗粒」顺序操作。
5. **复测与交付**：导出后复测 `check` 或 `stats`，多图任务采用标准片驱动批量同步并排除坐标敏感项。

## 核心模块

| 分组 | 文件数 | 覆盖内容 |
| --- | --- | --- |
| 操控与安全 | 5 | 直写通道、MCP 探测、10.2.5 实机 GUI 布局、安全红线和调色校准表 |
| 选片与分流 | 1 | 三级分流、四道漏斗、连拍 PK 权重、单图硬伤抢救与三轮挑图闭环 |
| 诊断与场景 | 4 | 6 维检查清单、顾问推理与交互拍板、脸型判别和 5 类场景边界 |
| 构图与裁剪 | 1 | 实机 `裁剪工具` 面板、7 类比例换算、双保护线、多候选模板与六大禁忌补救 |
| 人像精修 | 7 | 皮相/骨相美学路由、四大磨皮与美白、面部重塑与丰盈提拉、11 套配方、五官、妆发头包脸和体态衣物 |
| 蒙版与局部 | 3 | AI 语义蒙版、手动蒙版布尔运算和 8 套局部配方 |
| 调色原理 | 6 | 前/后调色分工、93 款滤镜路由、自定义 LUT 模板、通透去灰、肤色防线与 `AI色彩` |
| 风格库 | 11 | 统一模板与 10 张风格卡（含宫崎骏/吉卜力、滨田英明、川内伦子、富士、Portra 400、王家卫、森山大道、蜷川实花、韩系奶油肌和青橙） |
| 背景与工作流 | 3 | 背景净化与消除、标准片批量同步和导出/证件照排版 |

## 量化测量脚本

`scripts/measure.py` 使用 `uv` 内联依赖，无需手动安装环境。支持 PNG / JPEG / WebP / TIFF；在 macOS 上可通过系统 `sips` 解码 `.HEIC` 和相机 RAW（RAW 仅作初诊参考）。

```bash
# 查看影调、动态跨度、溢出、锐度、中性参照偏色和肤色读数
uv run scripts/measure.py stats photo.jpg --face x,y,w,h --neutral x,y,w,h

# 多图连拍横向对比清晰度与曝光底线
uv run scripts/measure.py cull burst1.jpg burst2.jpg burst3.jpg --face x,y,w,h

# 对照风格卡目标指纹
uv run scripts/measure.py check shot.png --style hamada-hideaki --crop x,y,w,h --face x,y,w,h

# 对比修图前后差值
uv run scripts/measure.py compare before.png after.png --crop x,y,w,h --face x,y,w,h
```

运行脚本单元测试：

```bash
uv run --with pytest --with pillow --with numpy pytest -v scripts/test_measure.py
```

## 安全红线

- **绝不覆盖原片**：`AI降噪` 弹窗只选生成副本，成片导出到独立目录。
- **儿童与证件照**：禁止儿童美型、液化与上妆；证件照禁止改骨相、生成双眼皮、改唇形或擅自去特征痣。
- **高影响操作闸门**：批量同步、中度以上美型和换背景/天空须先确认。重度裁剪（面积低于 60% 或长边低于 2048 px）同样须确认。
