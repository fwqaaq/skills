# chinese-tech-writing

中文技术文档写作规范 skill，适用于 Claude Code 及其他兼容 [skills CLI](https://github.com/vercel-labs/skills) 的 AI Agent。

规范涵盖标题层级、字间距、标点符号和数值格式。每条规则均附有正反示例，便于查阅。

## 安装

```bash
npx skills add fwqaaq/skills --skill chinese-tech-writing -g
```

安装后，在对话中输入 `/chinese-tech-writing` 即可激活。

## 检查脚本

`scripts/lint.mjs` 用于检测 Markdown 文档中违反本规范的写法，支持文件和目录参数，部分机械性问题支持自动修正。

```bash
# 在当前 skill 目录内检测所有 Markdown 文件
node scripts/lint.mjs

# 从仓库根目录运行全仓检测
npm run lint

# 检测并自动修正可修复的问题
node scripts/lint.mjs --fix path/to/dir-or-file.md

# 严格模式（将写作建议也视为失败）
node scripts/lint.mjs --strict path/to/file.md
```

自动修复范围包括全角数字、省略号、感叹号连用，以及中英文和全角括号的空格问题。

标题层级、句子长度、千分位分隔符和文件命名等结构性问题仅报告位置，需人工复核。目录递归扫描会自动跳过 `fixtures` 目录；`README.zh-CN.md` 等多语言标准文档名已纳入豁免。

## 模板

`templates/` 目录提供两份符合本规范的示例文档，可直接复制作为写作起点：

- [`templates/blog-post.md`](./templates/blog-post.md)：技术博客文章模板。
- [`templates/readme.md`](./templates/readme.md)：README / 技术文档模板，结构参考「文档体系」一节。

## 内容

| 章节 | 说明 |
| --- | --- |
| 标题规范 | 层级限制、禁止跳级、孤立编号处理和四级标题替代方案 |
| 文本与字间距 | 中英文空格、句子长度、写作风格和英文词汇处理 |
| 段落规范 | 单主题原则、字数控制和引用标注 |
| 数值规范 | 半角数字、千分号、数值范围和增减表达 |
| 标点符号 | 全角/半角选用、各符号具体用法与示例 |
| 文档体系 | 软件文档推荐结构和文件命名规范 |

## 来源

本 skill 基于 [document-style-guide](https://github.com/ruanyf/document-style-guide) 项目整理。
