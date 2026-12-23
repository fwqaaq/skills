<p align="center">
  <img src="./assets/banner.svg" alt="fwqaaq/skills" width="100%" />
</p>

# Skills

Specialized skills for AI agents — technical writing, commercial photo retouching, and deterministic workflows.

[English](./README.md) · [简体中文](./README.zh-CN.md)

## Install

```bash
npx skills add fwqaaq/skills
```

Install a single skill:

```bash
npx skills add fwqaaq/skills --skill chinese-tech-writing
npx skills add fwqaaq/skills --skill pixcake-retouch
```

From a local checkout, run `npx skills add .` in the repo root.

## Catalog

- [`chinese-tech-writing`](./skills/chinese-tech-writing) — Draft, review, and auto-lint Chinese technical documentation, READMEs, and API specs against GB/T 15834 and modern bilingual typesetting rules
- [`pixcake-retouch`](./skills/pixcake-retouch) — Cull bursts and triage retouch value, diagnose photos, plan crop compositions, and execute commercial-grade portrait retouching and film-style color grading in PixCake (像素蛋糕 10.2.5) with Lab/luma verification

## Structure

Each skill lives in `skills/<skill-name>/` with a `SKILL.md` entrypoint and progressive-disclosure references or zero-install verification scripts:

```text
skills/
├── chinese-tech-writing/   # SKILL.md + Node.js Markdown linter & templates
└── pixcake-retouch/        # SKILL.md + 36 domain references + uv/Python Lab meter
```

## Verify

```bash
npm test
uv run --with pytest --with pillow --with numpy pytest skills/pixcake-retouch/scripts/test_measure.py
```

## License

MIT
