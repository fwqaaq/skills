# 像素蛋糕 MCP 操控通道

本文档记录像素蛋糕（PixCake 10.2.5）内置 MCP（Model Context Protocol，模型上下文协议）服务端的探测结论、标准接入方式，以及内测权限开通后的参数校准流程。

## 当前状态与限制

| 项目 | 探测事实 |
|---|---|
| 二进制路径 | `<像素蛋糕.app>/Contents/MacOS/pixcake-mcp`（app 位置用下方命令查找，默认在 `/Applications`，也可能装在外置盘） |
| 服务端版本 | `PixCake MCP v17` |
| 协议版本 | `2025-06-18`（JSON-RPC 2.0，使用 `Content-Length` 头部长度分帧） |
| 运行前提 | 像素蛋糕主程序必须处于运行状态，否则返回 `-32000: pixcake is not running` |
| 访问权限 | **当前仅对内测用户开放**；普通账号调用 `tools/list` 返回 `-32000: Non-beta users cannot use pixcake mcp for now.` |

> 安全约束：严禁尝试绕过、破解或篡改内测权限校验。未获得官方内测权限前，必须自动降级到 `references/control/gui.md`（GUI 协同通道）或方案卡人工执行模式。

## 通道探测流程

每次会话首次进入像素蛋糕修图任务时，可按以下步骤探测 MCP 是否已可用：

1. 定位 app 并确认主程序正在运行：
   ```bash
   mdfind "kMDItemCFBundleIdentifier == 'com.xiangtian.pixcakepc'"
   pgrep -l pixcake
   ```
2. 通过标准 `Content-Length` 分帧向 `pixcake-mcp` 发送 `initialize`、`notifications/initialized` 与 `tools/list`。
3. 判定返回结果：
   - 返回包含 `result.tools` 数组：启用 MCP 通道，并将工具清单与下方映射表对齐。
   - 返回 `Non-beta users cannot use pixcake mcp for now.`：记录状态为「未开通内测」，提示用户可通过像素蛋糕官方渠道申请 MCP 内测，随后切入 GUI / 方案卡模式。
   - 返回 `pixcake is not running`：提示用户先打开像素蛋糕主程序并载入目标项目。

## 协议分帧格式说明

像素蛋糕 MCP 服务端不使用换行分隔 JSON（NDJSON），而是采用 LSP（Language Server Protocol，语言服务器协议）风格的 `Content-Length` 分帧：

```text
Content-Length: <字节长度>\r\n
\r\n
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"pixcake-retouch","version":"1.0.0"}}}
```

发送 `initialize` 并收到服务端响应后，需发送 `notifications/initialized` 通知，再调用 `tools/list` 获取工具 schema。

## 工具映射表（待内测开通后填充）

下表已按像素蛋糕 10.2.5 内部真实模块预留槽位。获得官方内测资格并拉取 `tools/list` 后，将真实工具名、参数键名与滑杆数值范围填入对应行，并同步校准 `references/control/gui.md` 的映射表。

| 修图能力分类 | 像素蛋糕内部模块参考 | MCP 工具名（待填） | 参数范围（待校准） | 状态 |
|---|---|---|---|---|
| 项目与选图 | 图库 / 当前选中图片 / 导出预览 | `TBD` | `TBD` | 待开通 |
| 基础校正 | `Edit` / `LensCorrect` / `PerspectiveTransform` | `TBD` | `TBD` | 待开通 |
| 皮肤清洁与磨皮 | `FaceAcne` / `FaceDermabrasionHLF` / `SkinTexture` / `AISkinUnify` | `TBD` | 界面实测 `0~100` | 待开通 |
| 面部重塑 | `FaceShaping3D` / `JawLine` / `DoubleChin` / `MouthJawReshape` | `TBD` | `TBD` | 待开通 |
| 五官与表情 | `EyesSize` / `BrightEye` / `SmileMouth3D` / `TeethWhitenV3` | `TBD` | `TBD` | 待开通 |
| 头发与妆容 | `HairSmooth` / `HairSeam` / `Makeups` / `MakeupProtect` | `TBD` | `TBD` | 待开通 |
| 身体与衣物 | `Liquify` / `AIReshape` / `PoseRefine` / `ClothesCrease` | `TBD` | `TBD` | 待开通 |
| 背景与环境 | `BgClean` / `BgReplace` / `Sky` / `AIBgInpaint` / `LensBlur` | `TBD` | `TBD` | 待开通 |
| 局部与语义蒙版 | 语义蒙版 / 手动蒙版 / AI 点修 | `TBD` | `TBD` | 待开通 |
| 调色与风格 | `E2EColorTuner` / `Filters` / `RealGrain` / `NeutralGray` | `TBD` | `TBD` | 待开通 |
| 预设与批量同步 | 保存新预设 / 同步到选中图片 / 导出 | `TBD` | `TBD` | 待开通 |

## 开通内测后的校准清单

开通后以 `tools/list` 返回的 schema 为准；未返回的功能不得声称可用。

收到用户通知「MCP 内测已开通」后，按以下四步完成升级：

1. 运行 `tools/list` 导出完整 JSON Schema 到本地暂存文件。
2. 核对每个工具的 `min`、`max`、`default` 范围（特别区分单向 `0~100`、双向 `-100~+100` 与程度值 `0~2`）。
3. 更新本文件的「工具映射表」以及 `references/control/gui.md` 中的 LR 语义换算系数。
4. 用 1 张测试照片验证「读取状态 → 单项调参 → 撤销回退 → 预览对比」闭环，再更新 `SKILL.md` 版本号。
