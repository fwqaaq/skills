# 直写通道（pixcake-params）

2026-12-23 实测验证（PixCake 10.2.5 macOS）：滑杆参数在本地明文 JSON，
AI 可直接写数值，不模拟点击、不依赖 MCP 内测白名单。

## 原理

- 每张图参数在 `~/Library/Application Support/PixCake-qt_pro/db/user_*/project_*/project.db`
  的 `presets_config_detail` 表：
  - `paletteCfg.Common.Params` = 调色（基础还原），稀疏
  - `paletteCfg.AfterEffect.Common.Params` = 后调色，全量 218 项
  - `paletteCfg.Local[].StrParams` = 局部蒙版（JSON 字符串，Params 稀疏带 name）
  - `beautifyCfg.Params.PT_F` 等 = 美颜/人像（PT_F/PT_M/PT_C/PT_O/PT_O_M 同一套 pf 按人群副本）
- 参数项 `{pf: 编号, fe: 归一化值}`，另有 `se` 字符串（素材路径）、`ie` 枚举、`ae` 数组（颜色 RGBA）。
- 编码 `fe=(value-min)/(max-min)`：-100..100 滑杆 fe=(v+100)/200；曝光 -5..5；色相 0..360；0..100 fe=v/100。
- 调色白平衡：色调 fe=(v+150)/318 精确；色温非线性，工具用三点标定
  (4500K,0.454789)(5700K,0.552662)(5850K,0.562403) 在 lnK 上分段插值。
- 字典 `scripts/params-schema.json`（507 编号/402 中文标签/259 量程）从 App 内置
  agent Web UI JS 提取；`scripts/calibrated.json` 是 GUI diff 实测覆盖层（CALIBRATED），
  加载时覆盖基础字典。App 升级后重跑 `extract_params.py` 再生基础字典，覆盖层保留。

## 工具

```bash
pixcake-params list
pixcake-params show --project <id> --thumb <id>
pixcake-params params [关键词]
pixcake-params set --project <id> --thumb <id> --stage common 色温=5850 色调=7 曝光=-0.65
pixcake-params set --project <id> --thumb <id> --stage after 对比度=-18 高光=-30
pixcake-params set --project <id> --thumb <id> --stage beautify 瘦脸（左）=15 瘦脸（右）=15
pixcake-params set --project <id> --thumb <id> --stage local --mask Background 羽化=25 曝光=-0.25
# 通用开关：--quit-app 自动退出 App（SIGTERM）、--reopen 写后重开、--dry-run 只看将改什么
```

- 名字：中文标签、英文 key、`HSL.绿.色相`、`分级.阴影色相`、`pf:<编号>`。
- 写入自动备份 project.db（含 -wal/-shm）到 `/tmp/pixcake-backups/<时间戳>/` 并 integrity_check。
- App 运行时拒绝写入（除非 `--quit-app`）；AppleEvent quit 会超时，工具用 SIGTERM。
- 图片须先在像素蛋糕打开过（有 detail 行）；局部蒙版须先在局部面板建好，工具只写已有蒙版滑杆。

## 通道分工

- **直写（默认执行）**：一切滑杆数值写入（含已挂载滤镜后的 `滤镜程度` `pf=300`），精确、可批量、可审计。
- **GUI（兜底）**：新建局部蒙版、点选内置滤镜或导入 `.cube` LUT（`pf=90098`）、选妆容素材、液化涂抹、换天空等创建/选择类动作。
- **MCP（工作流）**：导入、套预设、导出；官方 MCP 仍内测白名单且无滑杆级工具。
- **判断**：看图审美由 AI（或用户）给数值清单，直写负责执行，重开后看预览迭代。

## 限制

- **滤镜空路径防呆**：直写 `pixcake-params set --stage after 滤镜程度=55` 前，先用 `pixcake-params show` 确认 `pf=90098`（`滤镜LUT路径`，`se` 字符串）非空；若为空则单独改 `pf=300` 无视觉效果（详见 `references/color/filters.md`）。
- 143 个有标签滑杆量程未确认，工具按 0..100 假设并标注，写入前 dry-run 并告知用户。
- 约 105 个编号无中文标签（拼音模块）、217 个 DB 内部编号不在字典，不猜语义。
- 非官方通道：App 大版本升级可能改格式，写前备份不可省。
