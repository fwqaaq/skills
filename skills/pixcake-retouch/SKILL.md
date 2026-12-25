---
name: pixcake-retouch
description: 像素蛋糕（PixCake 10.x）商业级 AI 修图指导与操控 Skill。用于选片与精修价值分流、看图诊断、构图禁忌补救与二次裁剪（含 AI 背景扩图确认闸门）、照片通透去灰与去杂色（色阶/单通道曲线/色彩减法）、生成分模块修图方案卡，并通过直写、GUI、MCP 或人工协同在像素蛋糕中执行精修、三档人像精修路由（Tier 0~3）、皮相美与骨相美三分法美学（亚洲皮相/东方清冷骨相/西方立体骨相）、补光式美白（冷白皮/肤色透亮）、头包脸高颅顶协同瘦脸、鼻基底丰盈、AI 语义蒙版、内置滤镜定调/自定义 LUT（推荐与我的）、调色与风格复刻（滨田英明、川内伦子、富士、Portra 400、王家卫、森山大道、蜷川实花、韩系奶油肌、电影青橙、宫崎骏/吉卜力）及批量同步导出。只要用户提到“像素蛋糕”“PixCake”“选片”“挑图”“AI挑图”“哪张值得修”“废片筛选”“连拍选优”“修图”“精修”“通透”“去灰”“发灰发脏”“去杂色”“只亮不透”“构图”“构图禁忌”“穿头消除”“二次构图”“裁剪”“AI扩图”“比例转换”“人像美型”“美白”“冷白皮”“肤色透亮”“下颌线”“瘦脸”“头包脸”“高颅顶”“皮相美”“骨相美”“鼻基底”“丰盈”“滤镜”“滤镜打底”“LUT”“.cube”“调色”“风格复刻”“宫崎骏”“吉卜力”“漫画云”“批量修图”“证件照修图”，或上传单张/多张照片请求挑选与给出后期方案，都应触发此 Skill。
metadata:
  version: 2.1.0
  target_app: PixCake 10.2.5 (com.xiangtian.pixcakepc)
  language: zh-CN
  default_aesthetic: 顾问共创 + 分档路由（先跨模块深想给首推主见并交互拍板；Tier 2 默认配齐美白与头包脸）
---

本 Skill 帮助 AI Agent 完成像素蛋糕（PixCake 10.x）的端到端修图闭环：**确认操控通道 → 测量与诊断 → 顾问推理与交互拍板 → 生成方案卡并执行复测 → 自检交付**。所有模块均对齐像素蛋糕 10.2.5 真实布局，零编造参数。

## 核心原则

- **顾问共创**：遇到只提风格或单点诉求时，先读 `references/diagnosis/consultation.md`。推演影调、风格、皮骨相、妆发与留白的冲突，给首推搭配并交互拍板。
- **分档精修**：先判 `Tier 0~3` 与皮相/骨相路线。写真商业（Tier 2）默认配齐磨皮、补光式美白与头包脸，保留辨识度；Tier 3（`> 35`）先确认。
- **不破坏原片**：优先在 RAW 或项目内非破坏性调节，严禁直接覆盖原始文件。详见 `references/control/safety.md`。
- **先全局后局部**：按「基础校正 → 人像清洁与美型 → 背景与环境 → 调色与风格 → 蒙版局部与肤色回保 → 颗粒/细节」顺序执行，防止后步放大前步瑕疵。
- **先量后判**：曝光、色偏与肤色的结论以 `scripts/measure.py` 实测为准，不凭目测下数字。
- **按需加载模块**：不要一次性读取全部参考文件，仅按当前照片的需求加载对应 `references/` 模块。

## 5 步标准工作流

### 第 1 步：确认操控通道

按优先级判定执行方式，并读取对应控制文档：

1. **直写通道（默认执行）**：滑杆数值用 `scripts/pixcake_params.py` 直接写入本地 project.db，读取 `references/control/direct-write.md`。精确、可批量、可审计，不模拟点击。
2. **GUI 协同通道（创建类兜底）**：新建局部蒙版、选妆容素材、液化涂抹、换天空等直写做不了的动作，读取 `references/control/gui.md` 用界面完成；由 AI 还是用户操作，按该文件「谁来操作」判定。
3. **MCP 通道（工作流）**：导入、套预设、导出；若官方 MCP 内测已开通，读取 `references/control/mcp.md`。MCP 无滑杆级工具，不替代直写。
4. **方案卡人工执行（降级）**：若未授权或用户倾向手动操作，输出结构化修图方案卡供用户逐项调节。

每次涉及修改照片或批量操作前，必须先遵守 `references/control/safety.md`。

### 第 2 步：选片分流与看图诊断

接收照片或画布截图后，按单图/多图分支测量与诊断。原片（含 HEIC/RAW）在 macOS 可直接跑 `measure.py` 初诊，调色闭环测画布截图或导出 JPEG：

- **多图选片 / 连拍 PK**：先跑 `measure.py cull` 并读 `references/culling/selection.md` 完成三级分流，仅对胜出的 `4~5★` 主片生成第 3 步精修方案卡。
- **单图硬伤预警**：检出严重跑焦、闭眼或面部死白时，先按 `references/culling/selection.md` 预警“不建议重度精修”并问替代片。无替代片仅给低成本抢救。
- **单图常规诊断**：必读 `references/diagnosis/checklist.md` 完成第 0 步测量与 6 维检查（排查发灰/脏杂色时加传 `--neutral x,y,w,h` 并读 `references/color/transparency.md`）；有人像时判定 Tier 0~3 与皮相/骨相路线并读 `references/portrait/aesthetics.md`；涉及裁剪/构图禁忌补救/比例转换读 `references/composition/cropping.md`，涉及美型读 `references/diagnosis/face-shape.md`，按题材读 `references/diagnosis/scenes.md`。

### 第 3 步：顾问式交互拍板与生成方案卡

- **欠定或单维诉求（先给主见再拍板）**：只提风格名、单部位或未附图且存在 ≥ 2 个审美分歧时，必读 `references/diagnosis/consultation.md`。首轮先给精炼的诊断洞察与首推搭配理由。再优先用宿主提问组件（`ask_question` / `AskUserQuestion`）在 1 轮内确认 2~4 个高杠杆决策点；无组件时输出带 `【推荐】` 的单轮选项卡片。用户拍板后再输出下方完整方案卡。
- **明确诉求或单轮环境（直出快车道）**：已说清核心偏好、要求直接给方案、命中红线分流或处于无追问评测环境时，直接按首推搭配输出下方方案卡，并附可切换备选分支。

```markdown
## 修图诊断摘要
- 场景与主体：<拍摄类型 / 人物分组（女/男/儿童/长辈）>
- 精修价值与档位：<推荐精修 (4~5★) / 基础快修 (3★) / 仅抢救> | <Tier 0~3> | <亚洲皮相柔美 / 东方清冷骨相 / 西方立体骨相>
- 主要问题：<列出 3~5 条核心观察，如偏暗、下颌线略宽、背景偏杂>
- 面部逐项（有人像时）：脸型 / 下颌 / 眼下 / 眼皮 / 眉鼻 / 唇 / 牙 / 妆，各写结论或「不动」
- 目标风格：<如自然清透 / 滨田英明>

## 修图方案卡（默认自然轻度）
> 数值基准：人像滑杆为像素蛋糕 0~100；调色参数默认以 LR 语义标注，按 `references/control/gui.md` 映射表换算。

| 阶段 | 像素蛋糕面板路径 | 核心模块 / 滑杆 | 建议区间 | 目的说明 |
|---|---|---|---|---|
| 1. 基础 | 调色 / 裁剪 | 镜头 / 拉直裁剪 / 曝光白平衡 | 例：水平 -1.2°，曝光 +0.3 | 消除倾斜、修正欠曝与色偏 |
| 2. 人像 | 人像 → 祛除瑕疵 / 面部重塑 | 祛斑祛痘 / 下颌线 | 例：30~45 / 15~25 | 轻度收紧下颌角 |
| 3. 风格 | 后调色 → 滤镜 / 调色 | 滤镜基调（推荐/我的）+ 微调 | 例：日系清新 55，分级减半 | 加速定调防重复叠加 |
| 4. 蒙版 | 局部 → 人物·面部皮肤 | 色温 / 曝光 | 例：色温 +4 | 防止冷调令肤色发青 |

## 验收方式
- 实测：<`measure.py` 读数；还没拿到图片时写“未测量，拿到图后先跑 `stats`”，诊断标注为推测，不编造读数>
- 对照：<有参考图用 `compare`；否则 `check --style <风格卡名>` 对照目标指纹>，按偏差修正，最多迭代 3 轮（无风格时只复测 `stats`）

## 执行前确认
- 操控方式：<直写 / MCP / GUI（AI 操作） / GUI（用户操作） / 人工按卡调节>
- 风险提示：<是否涉及批量同步、是否超过轻度美型>
```

涉及二次构图裁剪时，在方案卡前部或阶段 1 附出 **2~3 个裁剪候选表**（比例、左/上/宽/高百分比、三分线落点、保留面积与双保护线评估），并在「执行前确认」请用户拍板候选（跌破 `60%` / `2048 px` 保护线时必提示）。批量同步、超过轻度美型、更换背景/天空、重度裁剪四类操作，必须经用户明确确认后才可执行。

### 第 4 步：按模块执行

遵循以下执行顺序，并严格执行场景红线：

1. **基础校正**：镜头调整 → 透视拉直（预警吃边切头脚）→ 裁剪（零余量才提需确认的 `AI背景扩图`）→ 曝光、白平衡与通透还原（见 `references/color/transparency.md`）。
2. **人像清洁与精修**：先在右侧「人像」顶部选定正确分组（女/男/儿童/长辈/单人/所有人）。按顺序处理：祛瑕疵 → 磨皮/中性灰平整 → 透亮美白与全身统一 → 丰盈提拉/骨相立体 → 头包脸与五官 → 妆发 → 身体衣物（见 `references/portrait/aesthetics.md`）。
3. **背景与环境**：清除杂物、去摩尔纹、去眼镜反光、压暗或净化背景。
4. **调色与风格复刻**：在「调色」只做中性还原与去灰（**不挂风格滤镜**），在「后调色」按下方三轨定调。**曝光防呆**：还原与风格增量绝不重复叠加；正向提亮风格若还原后 `luma_p50` 已达目标指纹中位值以上或 `highlight_clip` 逼近上限则跳过风格曝光（落在下半区给轻档增量），面部蒙版在 `skin_luma` 已达指纹中位值以上时免加曝光（见 `references/color/fundamentals.md`）。
5. **蒙版局部与肤色保护**：通过「局部」AI 语义蒙版单独回暖肤色、提亮主体、压暗背景。
6. **颗粒与细节**：最后加颗粒、清晰度等质感项。

**风格复刻闭环**（按优先级，均在 `后调色` 执行）：

1. **有参考图**：走 **`AI色彩`** 追色（`references/color/ai-color-match.md`，强度 50%~75%），再用 `compare` 收口。
2. **无参考图 · 滤镜加速轨（默认高效）**：先查 `~/.config/pixcake-retouch/my-filters.md`，再查 `references/color/filters.md`。GUI 挂 `后调色 → 滤镜`（`pf=90098`），直写/调节 `滤镜程度`（`pf=300`，常规 `40~75` / 黑白 `65~90`），跳过或减半重叠手调项，用 `check / stats` 复测。
3. **无参考图 · 纯手工轨（精准复刻）**：按风格卡全量配方调节，再用 `check --style` 对照目标指纹修正。
4. 三条路径都**最多迭代 3 轮**。仍不达标就停下，说明哪几项差多少；因画面内容（大片草地、红墙）带偏读数时说明原因，不硬调。

**绝对红线（不可违反）**：

- **儿童与未成年人**：禁止身体塑形与明显改变骨骼/脸型结构，仅做清洁类修饰（轻微祛瑕疵、擦净口水/污渍、均匀肤色与自然调色）。
- **证件照与严肃形象照**：禁止改变五官比例与骨相结构，仅做皮肤清洁、碎发整理、规范背景替换与排版。

### 第 5 步：自检、保存预设与批量交付

1. **视觉自检**：对比修图前后（预览区单视图/对比切换），放大 100% 检查皮肤是否塑料感、下颌线/背景边缘是否液化变形、高光是否溢出、肤色是否发青或偏黄。
2. **标准片驱动批量**：多图任务先精修 1 张标准片，点击右下角「保存新预设」，再点击「同步到选中图片」旁的齿轮 `⚙` 勾选安全同步项（见 `references/workflow/presets-batch.md`）。
3. **导出交付**：按用途匹配色彩空间、分辨率、水印或证件照排版（见 `references/workflow/export.md`）。
4. **交付复测**：对导出的 JPEG 跑一次 `check`（有风格时）或 `stats`（无风格时），把结果附在交付说明里。

## 按需加载模块索引

| 需求类型 | 参考文件 | 何时读取 |
|---|---|---|
| 操控通道与安全 | `references/control/direct-write.md` | 直写滑杆参数、查参数编号/编码、白平衡写入时 |
| 操控通道与安全 | `references/control/mcp.md` | 检查或调用像素蛋糕官方 MCP 时 |
| 操控通道与安全 | `references/control/gui.md` | 使用截图、快捷键、`⌘F` 搜索或换算 LR/像素蛋糕滑杆时 |
| 操控通道与安全 | `references/control/safety.md` | 执行修改、批量同步、遇到未成年人或证件照时 |
| 测量与校准 | `scripts/measure.py` | 诊断、选片对比、风格对照、交付复测时运行（`stats` / `cull` / `compare` / `check`，无需读源码） |
| 测量与校准 | `references/control/calibration.md` | 调色滑杆实测校准，或软件升级后复核数值时 |
| 选片与分流 | `references/culling/selection.md` | 收到多图选片/连拍 PK、单图硬伤预警或大批量 AI 挑图分流时 |
| 诊断与场景 | `references/diagnosis/checklist.md` | 每次首次看图诊断时 |
| 诊断与场景 | `references/diagnosis/consultation.md` | 用户只提风格或单点诉求，需跨模块推理最佳搭配并做顾问式交互拍板时 |
| 诊断与场景 | `references/diagnosis/face-shape.md` | 需要判断脸型、下颌线或面部不对称时 |
| 诊断与场景 | `references/diagnosis/scenes.md` | 需要匹配 5 类场景的默认流程与上限时 |
| 构图与裁剪 | `references/composition/cropping.md` | 询问构图禁忌补救、二次裁剪、比例转换、防切关节或证件照头占比规范时 |
| 人像精修 | `references/portrait/aesthetics.md` | 判定 Tier 0~3、皮相/骨相三分法美学、补光式美白与头包脸协同瘦脸时 |
| 人像精修 | `references/portrait/skin.md` | 祛痘、四大磨皮引擎、肌理三剑客、美白透亮、肤色统一、黑眼圈/眼袋时 |
| 人像精修 | `references/portrait/face-reshape.md` | 丰盈、紧致提拉、骨相立体、下颌线增强、头包脸、颌面矫正与 3D 塑颜时 |
| 人像精修 | `references/portrait/face-recipes.md` | 需要按 8 种脸型或 3 套皮相/骨相一键直写套组执行时 |
| 人像精修 | `references/portrait/features.md` | 调整眼、眼皮（单双眼皮）、眉、鼻、嘴、牙、表情管理时 |
| 人像精修 | `references/portrait/hair-makeup.md` | 整理碎发、发缝、发际线、口红与各项妆容、保护原妆时 |
| 人像精修 | `references/portrait/body.md` | 全身液化、AI 体型、体态矫正、锁骨、衣物去皱时 |
| 蒙版与局部 | `references/masks/semantic.md` | 使用人物或背景 AI 语义蒙版时 |
| 蒙版与局部 | `references/masks/manual.md` | 使用画笔、渐变、颜色/亮度范围、加减运算或 AI 点修 `A` 时 |
| 蒙版与局部 | `references/masks/local-recipes.md` | 需要常用局部光影与肤色修补组合配方时 |
| 调色原理 | `references/color/fundamentals.md` | 调整白平衡、影调、色阶、HSL、曲线、分级、滤镜与颗粒时 |
| 调色原理 | `references/color/filters.md` | 在 `后调色 → 滤镜` 选 93 款内置「推荐」滤镜或折算风格卡参数时 |
| 调色原理 | `references/color/my-filters.md` | 读取个人 `~/.config/pixcake-retouch/my-filters.md` 或套用 `.cube` LUT 时 |
| 调色原理 | `references/color/transparency.md` | 照片发灰、“只亮不透”、亮暗交叉杂色净化或 HSL 色彩减法时 |
| 调色原理 | `references/color/skin-tone-guard.md` | 风格调色导致人物偏青、发黄或发灰时 |
| 调色原理 | `references/color/ai-color-match.md` | 使用 AI 色彩追色或复刻参考图色调时 |
| 风格库（10 张） | `references/styles/style-template.md` | 新增风格卡或核对风格卡统一结构时 |
| 风格库（10 张） | `references/styles/hamada-hideaki.md` | 滨田英明：日系空气感、青蓝阴影、微暖肤色 |
| 风格库（10 张） | `references/styles/kawauchi-rinko.md` | 川内伦子：高调过曝、柔光诗意、轻盈透明 |
| 风格库（10 张） | `references/styles/fuji-film.md` | 富士胶片：Pro400H 日系空气感 / Classic Chrome 纪实 |
| 风格库（10 张） | `references/styles/kodak-portra400.md` | Kodak Portra 400：暖调通透、柔和人像胶片 |
| 风格库（10 张） | `references/styles/wong-kar-wai.md` | 王家卫/港风：高反差、绿黄霓虹、青绿暗部 |
| 风格库（10 张） | `references/styles/moriyama-daido.md` | 森山大道：高反差黑白、粗颗粒、街头情绪 |
| 风格库（10 张） | `references/styles/ninagawa-mika.md` | 蜷川实花：高饱和、艳丽花色、浓郁反差 |
| 风格库（10 张） | `references/styles/korean-clean.md` | 韩系奶油肌/清透白：柔和低对比、细腻通透 |
| 风格库（10 张） | `references/styles/teal-orange.md` | 电影青橙：冷暖强互补、暗部青蓝、高光暖橙 |
| 风格库（10 张） | `references/styles/miyazaki-hayao.md` | 宫崎骏/吉卜力：漫画云蓝天、水粉翠绿、金色黄昏双分支 |
| 背景与环境 | `references/background/environment.md` | 净化背景、换背景/天空、AI 消除、去摩尔纹、去反光、景深虚化时 |
| 工作流与导出 | `references/workflow/presets-batch.md` | 保存预设、AI 挑图、标准片批量同步与同步项配置时 |
| 工作流与导出 | `references/workflow/export.md` | 导出格式、色彩空间、证件照排版与自定义水印时 |
