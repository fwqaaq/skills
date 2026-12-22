#!/usr/bin/env node
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import { spawnSync } from 'node:child_process';

const repoRoot = process.cwd();
const skillsDir = join(repoRoot, 'skills');
const errors = [];

function fail(message) {
  errors.push(message);
}

function parseFrontmatter(content) {
  const match = content.match(/^---\r?\n([\s\S]*?)\r?\n---\r?\n/);
  if (!match) return null;
  const fm = match[1];
  const nameMatch = fm.match(/^name:\s*["']?([^"'\r\n]+)["']?\s*$/m);
  const descMatch = fm.match(/^description:\s*(.+)$/m);
  return {
    name: nameMatch ? nameMatch[1].trim() : null,
    description: descMatch ? descMatch[1].trim() : null,
  };
}

function collectFiles(dir, predicate = () => true) {
  const results = [];
  if (!existsSync(dir)) return results;
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    if (entry.name.startsWith('.') || entry.name === '__pycache__' || entry.name === 'node_modules') {
      continue;
    }
    const full = join(dir, entry.name);
    if (entry.isDirectory()) {
      results.push(...collectFiles(full, predicate));
    } else if (entry.isFile() && predicate(full)) {
      results.push(full);
    }
  }
  return results;
}

if (!existsSync(skillsDir) || !statSync(skillsDir).isDirectory()) {
  console.error('✖ 缺少 skills/ 目录');
  process.exit(1);
}

const skillEntries = readdirSync(skillsDir, { withFileTypes: true })
  .filter((entry) => entry.isDirectory() && !entry.name.startsWith('.'))
  .map((entry) => entry.name)
  .sort();

if (skillEntries.length === 0) {
  fail('skills/ 下未发现任何 skill 目录');
}

const refPattern = /(?:references|scripts|templates|evals)\/[A-Za-z0-9_./-]+\.(?:md|py|mjs|sh|json)/g;

for (const skillName of skillEntries) {
  const skillRoot = join(skillsDir, skillName);
  const skillMdPath = join(skillRoot, 'SKILL.md');
  const label = relative(repoRoot, skillRoot);

  if (!existsSync(skillMdPath)) {
    fail(`${label}: 缺少 SKILL.md`);
    continue;
  }

  const content = readFileSync(skillMdPath, 'utf8');
  const lineCount = content.split(/\r?\n/).length;
  if (lineCount > 600) {
    fail(`${label}/SKILL.md: 行数为 ${lineCount}，超过上限 600`);
  }

  const fm = parseFrontmatter(content);
  if (!fm) {
    fail(`${label}/SKILL.md: 缺少合法的 YAML frontmatter`);
  } else {
    if (!fm.name) fail(`${label}/SKILL.md: frontmatter 缺少 name`);
    else if (fm.name !== skillName) {
      fail(`${label}/SKILL.md: name "${fm.name}" 与目录名 "${skillName}" 不一致`);
    }
    if (!fm.description) fail(`${label}/SKILL.md: frontmatter 缺少 description`);
  }

  // 检查 skill 内所有 Markdown 文件的相对路径引用是否真实存在
  const mdFiles = collectFiles(skillRoot, (f) => f.endsWith('.md') && !f.includes('/fixtures/'));
  const refsInSkillMd = new Set();

  for (const mdFile of mdFiles) {
    const mdText = readFileSync(mdFile, 'utf8');
    const matches = mdText.match(refPattern) ?? [];
    for (const ref of matches) {
      if (ref.includes('path/to/')) continue;
      if (mdFile === skillMdPath) refsInSkillMd.add(ref);
      if (!existsSync(join(skillRoot, ref))) {
        fail(`${relative(repoRoot, mdFile)}: 引用不存在的文件 "${ref}"`);
      }
    }
  }

  // 若存在 references/，确保 SKILL.md 双向对齐无孤儿文档
  const refsDir = join(skillRoot, 'references');
  if (existsSync(refsDir)) {
    const actualRefMds = collectFiles(refsDir, (f) => f.endsWith('.md')).map((f) => relative(skillRoot, f));
    for (const refMd of actualRefMds) {
      if (!refsInSkillMd.has(refMd)) {
        fail(`${label}/SKILL.md: 未索引 references 文件 "${refMd}"`);
      }
    }
  }

  // 若存在 evals/evals.json，校验 JSON 格式与基本字段
  const evalsPath = join(skillRoot, 'evals', 'evals.json');
  if (existsSync(evalsPath)) {
    try {
      const data = JSON.parse(readFileSync(evalsPath, 'utf8'));
      if (!Array.isArray(data.evals) || data.evals.length === 0) {
        fail(`${label}/evals/evals.json: evals 数组为空`);
      } else {
        for (const item of data.evals) {
          for (const key of ['id', 'name', 'prompt', 'expected_output', 'files', 'assertions']) {
            if (!(key in item)) {
              fail(`${label}/evals/evals.json: 用例 ${item.id ?? '?'} 缺少字段 "${key}"`);
            }
          }
        }
      }
    } catch (error) {
      fail(`${label}/evals/evals.json: JSON 解析失败（${error.message}）`);
    }
  }
}

// 运行仓库内 chinese-tech-writing Markdown lint（仅阻断 Error）
const lintScript = join(repoRoot, 'skills', 'chinese-tech-writing', 'scripts', 'lint.mjs');
if (existsSync(lintScript)) {
  const lint = spawnSync(process.execPath, [lintScript, '--no-warnings', '.'], {
    cwd: repoRoot,
    stdio: 'inherit',
  });
  if (lint.status !== 0) {
    fail('Markdown 规范检查未通过（chinese-tech-writing lint.mjs）');
  }
}

if (errors.length > 0) {
  console.error('\n✖ 仓库校验失败：');
  for (const err of errors) console.error(`  - ${err}`);
  process.exit(1);
}

console.log(`\n✓ 仓库校验通过：已检查 ${skillEntries.length} 个 skill（${skillEntries.join('、')}）。`);
