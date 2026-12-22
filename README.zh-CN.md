<p align="center">
  <img src="./assets/banner.svg" alt="fwqaaq/skills" width="100%" />
</p>

# Skills

面向 AI Agent 的专项技能集合，覆盖中文技术写作、商业影像精修和可校验的自动化工作流。

[English](./README.md) · [简体中文](./README.zh-CN.md)

## 安装

```bash
npx skills add fwqaaq/skills
```

按需安装单个技能：

```bash
npx skills add fwqaaq/skills --skill chinese-tech-writing
npx skills add fwqaaq/skills --skill pixcake-retouch
```

在本地克隆目录中，也可直接运行 `npx skills add .`。

## 技能清单

- [`chinese-tech-writing`](./skills/chinese-tech-writing) — 依据 GB/T 15834 和中文技术文档排版规范，辅助撰写、审阅并自动检测中文博客、README 和 API 文档
- [`pixcake-retouch`](./skills/pixcake-retouch) — 面向像素蛋糕（PixCake 10.2.5）的修图 Skill，支持诊断、构图裁剪、人像美型、蒙版、9 套风格卡及 Lab 实测闭环

## 目录结构

每个技能独立放在 `skills/<skill-name>/` 下，以 `SKILL.md` 为入口，按需加载参考文档与零安装校验脚本：

```text
skills/
├── chinese-tech-writing/   # SKILL.md + Node.js Markdown 检查器与文档模板
└── pixcake-retouch/        # SKILL.md + 33 份领域参考文档 + uv/Python 测量工具
```

## 校验与测试

```bash
npm test
uv run --with pytest --with pillow --with numpy pytest skills/pixcake-retouch/scripts/test_measure.py
```

## 许可

MIT
