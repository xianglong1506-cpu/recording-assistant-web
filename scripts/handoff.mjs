#!/usr/bin/env node
// 双 AI / 多 Agent 接力换手自检与检查点脚本。零外部 npm 依赖，兼容 Node 22/24/26。
// 用法：node scripts/handoff.mjs setup | check | save "一句话状态" [--by Agent名]
// 项目差异写在根目录的 handoff.config.json，不用改本脚本。
import { execFileSync, spawnSync } from 'node:child_process';
import { chmodSync, existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';

const CONFIG = 'handoff.config.json';
const DEFAULTS = {
  protectedBranches: ['main', 'master'],
  jsSyntax: true,
  checks: [],
  allow: [],
  allowPush: false,
  blockDataFiles: false,
  maxFileSizeMB: 10,
  extraSecretPatterns: [],
};

const SECRET = /(\.(sqlite3?|db)(-wal|-shm|-journal|\.(bak|backup|old|copy)[^/]*)?|\.(pem|key|p12)|(^|\/)\.env(?!\.example$)(\.[^/]*)?)$/i;
const DATA_FILE = /\.(xlsx?|xlsm|csv|tsv|parquet)$/i;

const die = (msg) => {
  console.error(`✖ ${msg}`);
  process.exit(2);
};

const run = (args) =>
  execFileSync('git', ['-c', 'core.quotepath=false', ...args], {
    encoding: 'utf8',
    maxBuffer: 2 ** 26,
  });

const git = (...args) => run(args).trim();
const list = (...args) =>
  run(args)
    .split('\0')
    .map((s) => s.replace(/^[\r\n]+|[\r\n]+$/g, ''))
    .filter(Boolean); // 参数里要带 -z
const read = (path) => (existsSync(path) ? readFileSync(path, 'utf8') : '');
const hasCommit = () => spawnSync('git', ['rev-parse', '--verify', '-q', 'HEAD']).status === 0;

try {
  process.chdir(git('rev-parse', '--show-toplevel'));
} catch {
  die('当前目录不是 git 仓库，请先执行 git init -b main');
}

let config = { ...DEFAULTS };
try {
  const raw = read(CONFIG);
  if (raw.trim()) {
    config = { ...DEFAULTS, ...JSON.parse(raw) };
  }
} catch {
  die(`${CONFIG} 不是合法的 JSON`);
}

if (!Array.isArray(config.protectedBranches)) config.protectedBranches = DEFAULTS.protectedBranches;
if (!Array.isArray(config.checks)) config.checks = [];
if (!Array.isArray(config.allow)) config.allow = [];
if (!Array.isArray(config.extraSecretPatterns)) config.extraSecretPatterns = [];

const extraRegexes = config.extraSecretPatterns.map((pattern) => {
  try {
    return new RegExp(pattern, 'i');
  } catch (err) {
    die(`${CONFIG} 的 extraSecretPatterns 存在非法正则 "${pattern}"：${err.message}`);
  }
});

function getBlockReason(file) {
  if (config.allow.includes(file)) return null;
  if (SECRET.test(file)) return '敏感文件/数据库/密钥';
  if (config.blockDataFiles === true && DATA_FILE.test(file)) return '数据表格文件（blockDataFiles 已开启）';
  if (extraRegexes.some((re) => re.test(file))) return '命中自定义拦截规则（extraSecretPatterns）';
  if (typeof config.maxFileSizeMB === 'number' && config.maxFileSizeMB > 0 && existsSync(file)) {
    const size = statSync(file).size;
    const limitBytes = config.maxFileSizeMB * 1024 * 1024;
    if (size > limitBytes) {
      const mb = (size / (1024 * 1024)).toFixed(2);
      return `超大文件 ${mb}MB > ${config.maxFileSizeMB}MB`;
    }
  }
  return null;
}

function findBlocked(files) {
  const hits = [];
  for (const file of files) {
    const reason = getBlockReason(file);
    if (reason) hits.push({ file, reason });
  }
  return hits;
}

function syntaxOk(file) {
  if (!file.endsWith('.js')) return spawnSync(process.execPath, ['--check', file]).status === 0;
  // .js 可能是 ES 模块，也可能是普通脚本：两种解析有一种通过就算通过
  const input = readFileSync(file);
  return ['module', 'commonjs'].some(
    (type) => spawnSync(process.execPath, [`--input-type=${type}`, '--check'], { input }).status === 0
  );
}

function runChecks() {
  const lines = [];
  const output = [];
  let failed = false;
  if (config.jsSyntax) {
    const js = list('ls-files', '-z', '--cached', '--others', '--exclude-standard').filter(
      (f) => /\.[cm]?js$/.test(f) && !f.includes('node_modules/') && existsSync(f)
    );
    const bad = js.filter((f) => !syntaxOk(f));
    if (bad.length) failed = true;
    lines.push(`- JS 语法检查：${js.length} 个文件，${bad.length} 个出错${bad.length ? `（${bad.join('、')}）` : ''}`);
  }
  for (const command of config.checks) {
    const result = spawnSync(command, {
      shell: true,
      encoding: 'utf8',
      timeout: 600_000,
      maxBuffer: 2 ** 26,
    });
    if (result.status !== 0) failed = true;
    lines.push(`- ${command}：退出码 ${result.status ?? '无（超时或被终止）'}`);
    output.push(`$ ${command}`, ...`${result.stdout ?? ''}${result.stderr ?? ''}`.trimEnd().split('\n').slice(-15));
  }
  const verdict = failed ? '未通过' : config.checks.length ? '通过' : '未验证';
  const report = [`- 结论：${verdict}${verdict === '未验证' ? `（${CONFIG} 的 checks 是空的）` : ''}`, ...lines];
  if (output.length) report.push('', '```text', ...output, '```');
  return { verdict, report: report.join('\n') };
}

function writeProgress(body) {
  const block = `<!-- auto:start 脚本写入，勿手改 -->\n${body}\n<!-- auto:end -->`;
  const old = read('PROGRESS.md') || '# PROGRESS.md\n';
  const found = /<!-- auto:start[\s\S]*?<!-- auto:end -->/;
  writeFileSync('PROGRESS.md', found.test(old) ? old.replace(found, () => block) : `${block}\n\n${old}`);
}

function parseSaveArgs(args) {
  let by = '';
  const msgParts = [];
  for (let i = 0; i < args.length; i++) {
    const arg = args[i];
    if (arg === '--by') {
      if (i + 1 >= args.length || !args[i + 1].trim()) die('--by 后面需要提供交接方名称，例如 --by Antigravity');
      by = args[++i].trim();
    } else if (arg.startsWith('--by=')) {
      by = arg.slice(5).trim();
      if (!by) die('--by= 后面需要提供交接方名称，例如 --by=Antigravity');
    } else {
      msgParts.push(arg);
    }
  }
  return { message: msgParts.join(' ').trim(), by };
}

function save(args) {
  const { message, by } = parseSaveArgs(args);
  if (!message) die('缺一句话状态：node scripts/handoff.mjs save "做到哪了" [--by Agent名]');
  if (!hasCommit()) die('仓库还没有任何提交，请先做首次提交');
  const branch = git('branch', '--show-current');
  if (!branch || config.protectedBranches.includes(branch)) {
    die(`当前在 ${branch || '游离 HEAD'}，不提交。先执行 git switch -c feat/名称（未提交的改动会一起带过去）`);
  }
  if (spawnSync('git', ['check-ignore', '-q', 'PROGRESS.md']).status === 0) {
    die('PROGRESS.md 被 .gitignore 忽略，无法记录交接点，请先从 .gitignore 中移除');
  }

  const candidateFiles = [
    ...new Set([
      ...list('diff', '-z', '--name-only', '--diff-filter=d', 'HEAD'),
      ...list('ls-files', '-z', '--others', '--exclude-standard'),
    ]),
  ];
  const risky = findBlocked(candidateFiles);
  if (risky.length) {
    const detail = risky.map(({ file, reason }) => `  ${file}（${reason}）`).join('\n');
    die(`以下文件被拦截，不会进入提交（如确需提交可写入 ${CONFIG} 的 allow）：\n${detail}`);
  }

  const last = git('log', '-1', '--grep=^handoff H', '--format=%H');
  const unchanged = (path) => spawnSync('git', ['diff', '--quiet', last, '--', path]).status === 0;
  if (last && unchanged('PROGRESS.md')) console.warn('⚠ PROGRESS.md 自上次换手后没改过，下家可能接不上');
  if (last && !unchanged(CONFIG)) console.warn(`⚠ ${CONFIG} 自上次换手后改过，请确认验证项没有被放松`);

  // 序号取提交记录和 PROGRESS.md 里最大的那个，再加 1
  const seen = `${git('log', '--all', '--format=%s')}\n${read('PROGRESS.md')}`;
  const used = [...seen.matchAll(/(?:^handoff |序号[:：]\s*)H(\d+)/gm)].map((m) => Number(m[1]));
  const no = `H${String(Math.max(0, ...used) + 1).padStart(3, '0')}`;

  const { verdict, report } = runChecks();
  const time = new Date().toLocaleString('sv-SE').slice(0, 16);
  const metaLines = [`- 序号：${no}`, `- 时间：${time}`, `- 分支：${branch}`];
  if (by) metaLines.push(`- 交接方：${by}`);
  writeProgress(`${metaLines.join('\n')}\n${report}`);

  git('add', '-A');
  if (spawnSync('git', ['diff', '--cached', '--quiet']).status === 0) {
    console.log('工作区与暂存区均无变化，未生成新的提交。');
    process.exitCode = verdict === '未通过' ? 1 : 0;
    return;
  }

  git('commit', '-q', '-m', `handoff ${no}${verdict === '通过' ? '' : ` [${verdict}]`}: ${message}`);
  console.log(report);
  console.log(`\n检查点：${git('log', '-1', '--oneline')}`);
  console.log(`工作区：${git('status', '--porcelain') ? '仍有改动，请看 git status' : '干净'}`);
  process.exitCode = verdict === '未通过' ? 1 : 0;
}

function check() {
  if (!hasCommit()) die('仓库还没有任何提交，请先做首次提交');
  console.log(`分支：${git('branch', '--show-current') || '游离 HEAD'}`);
  const lastHandoffLine = git('log', '-1', '--grep=^handoff H', '--oneline');
  console.log(`上一次换手：${lastHandoffLine || '无'}`);

  const autoMatch = read('PROGRESS.md').match(/<!-- auto:start[\s\S]*?<!-- auto:end -->/);
  const progressNoMatch = autoMatch ? autoMatch[0].match(/序号[:：]\s*(H\d+)/) : null;
  const gitNoMatch = lastHandoffLine.match(/\bhandoff (H\d+)\b/);
  if (progressNoMatch && gitNoMatch && progressNoMatch[1] !== gitNoMatch[1]) {
    console.warn(`⚠ 序号不一致：PROGRESS.md 为 ${progressNoMatch[1]}，最新 git 换手提交为 ${gitNoMatch[1]}`);
  }

  console.log(`最近提交：\n${git('log', '-5', '--oneline')}`);
  const dirty = git('status', '--short');
  console.log(dirty ? `未提交改动：\n${dirty}` : '工作区干净');
  const { verdict, report } = runChecks();
  console.log(report);
  process.exitCode = verdict === '未通过' ? 1 : 0;
}

// 供 pre-commit 钩子调用
function guard() {
  const staged = list('diff', '--cached', '-z', '--name-only', '--diff-filter=d');
  const bad = findBlocked(staged);
  if (bad.length) {
    const detail = bad.map(({ file, reason }) => `  ${file}（${reason}）`).join('\n');
    die(`拒绝提交，暂存区包含被拦截文件（确认可提交的请写进 ${CONFIG} 的 allow）：\n${detail}`);
  }
}

// 供 pre-push 钩子调用
function guardPush() {
  if (config.allowPush === true) return;
  die(`本项目禁止 push（${CONFIG} 中 allowPush 为 false）。如需推送，请将 allowPush 改为 true 后重试`);
}

function setup() {
  if (!existsSync(CONFIG)) {
    writeFileSync(CONFIG, `${JSON.stringify(DEFAULTS, null, 2)}\n`);
    console.log(`已生成 ${CONFIG}：请在 checks 里填本项目的验证命令`);
  }
  const ignore = read('.gitignore');
  const missing = [
    '*.sqlite*',
    '*.db',
    '*.db-*',
    '*.db.bak*',
    '*.pem',
    '*.key',
    '*.p12',
    '.env',
    '.env.*',
    '!.env.example',
    'node_modules/',
    '.DS_Store',
  ].filter((p) => !ignore.split(/\r?\n/).includes(p));
  if (missing.length) {
    writeFileSync('.gitignore', `${ignore}${ignore && !ignore.endsWith('\n') ? '\n' : ''}${missing.join('\n')}\n`);
    console.log(`.gitignore 新增：${missing.join(' ')}`);
  }

  const dir = git('rev-parse', '--git-path', 'hooks');
  mkdirSync(dir, { recursive: true });
  const hooks = {
    'pre-push':
      'if [ -f scripts/handoff.mjs ]; then\n  exec node scripts/handoff.mjs guard-push\nfi\necho "本项目禁止 push，见 AGENTS.md" >&2\nexit 1',
    'pre-commit':
      'if [ -f scripts/handoff.mjs ]; then\n  exec node scripts/handoff.mjs guard\nfi\necho "提醒：当前分支没有 scripts/handoff.mjs，未做敏感文件检查" >&2',
  };
  for (const [name, body] of Object.entries(hooks)) {
    const path = `${dir}/${name}`;
    if (existsSync(path) && !read(path).includes('handoff.mjs')) {
      console.warn(`⚠ 已有 ${path}，没有覆盖，请人工合并`);
      continue;
    }
    writeFileSync(path, `#!/bin/sh\n# 由 scripts/handoff.mjs 安装\n${body}\n`);
    chmodSync(path, 0o755);
    console.log(`已安装钩子：${name}`);
  }

  const tracked = findBlocked(list('ls-files', '-z'));
  const historyFiles = hasCommit() ? [...new Set(list('log', '--all', '-z', '--name-only', '--format='))] : [];
  const history = historyFiles.filter((f) => SECRET.test(f) && !config.allow.includes(f));
  const remotes = git('remote', '-v');
  if (tracked.length) {
    const detail = tracked.map(({ file, reason }) => `  ${file}（${reason}）`).join('\n');
    console.warn(`⚠ 这些被拦截文件正被 git 跟踪（git rm --cached 可停止跟踪，磁盘文件保留）：\n${detail}`);
  }
  if (history.length) {
    console.warn(`⚠ 这些敏感文件进过 git 历史（不要自行改写历史；推到任何远端前必须处理）：\n  ${history.join('\n  ')}`);
  }
  if (remotes) console.warn(`⚠ 仓库配置了远端（allowPush=${config.allowPush}）：\n${remotes}`);
}

const [command, ...rest] = process.argv.slice(2);
if (command === 'setup') setup();
else if (command === 'check') check();
else if (command === 'save') save(rest);
else if (command === 'guard') guard();
else if (command === 'guard-push') guardPush();
else die('用法：node scripts/handoff.mjs setup | check | save "一句话状态" [--by Agent名]');
