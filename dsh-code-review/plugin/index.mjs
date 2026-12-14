// DSH plugin: ask the developer before any tool that is not known to be read-only (fail closed),
// and offer code_scan, which runs only scanner/scan.py, outside DSH's shell sandbox.
// Installed layout (made by install.py): <here>/../scanner and <here>/../venv.
import { execFile } from 'node:child_process'
import { mkdtempSync, realpathSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { isAbsolute, join, relative, resolve, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { promisify } from 'node:util'

const run = promisify(execFile)
const at = (rel) => fileURLToPath(new URL(rel, import.meta.url))
const SCAN = at('../scanner/scan.py')
const PYTHON = at(process.platform === 'win32' ? '../venv/Scripts/python.exe' : '../venv/bin/python')

const READ_ONLY = new Set([
  'read', 'read_image', 'glob', 'grep', 'ask_user_question', 'todo_write',
  'skill', 'code_scan', 'job_list', 'job_output', 'get_goal', 'list_agents', 'wait_agent',
])

export const name = 'review-approval-gate'
export const inject = ['tools', 'workingDirectory']

// -I: nothing in the workspace can shadow a Python module. No shell, so arguments are never interpreted.
async function runScanner(cwd, args) {
  const { stdout } = await run(PYTHON, ['-I', SCAN, ...args], { cwd, timeout: 240_000, maxBuffer: 16 * 1024 * 1024, windowsHide: true })
  return stdout
}

export async function scan(root, path) {
  const base = realpathSync(root)
  const target = realpathSync(resolve(base, String(path)))
  const inside = relative(base, target)
  if (inside === '..' || inside.startsWith(`..${sep}`) || isAbsolute(inside)) throw new Error(`outside the workspace: ${path}`)
  return runScanner(base, [target])
}

// Large diff reports go to a temp file so they do not flood the model; the workspace is not written.
export async function scanDiff(root, ref, limit = 30_000) {
  const stdout = await runScanner(realpathSync(root), ['--diff', String(ref)])
  if (stdout.length <= limit) return stdout
  const file = join(mkdtempSync(join(tmpdir(), 'code-review-')), 'diff-report.json')
  writeFileSync(file, stdout)
  const r = JSON.parse(stdout)
  return JSON.stringify({
    mode: r.mode, base: r.base, full_report: file,
    note: 'The report is too large to show. Read full_report in parts with the read tool.',
    changed_files: r.changes.map((c) => c.file), deleted_files: r.deleted_files, errors: r.errors,
    findings: r.findings.map((f) => `${f.status} ${f.file}:${f.line} ${f.rule}`),
    changed_functions: r.functions.map((f) => `${f.file}:${f.lines[0]} ${f.function}`),
  }, null, 2)
}

// The developer must see exactly what they approve: nothing is truncated, every argument is shown
// (e.g. a sandbox escalation next to a command), and control characters cannot hide text.
function preview({ name, arguments: a }) {
  let shown = []
  let body = ''
  if (name === 'edit' && a?.old_string !== undefined) {
    shown = ['file_path', 'old_string', 'new_string', 'replace_all']
    body = `${a.file_path}${a.replace_all ? ' (ALL occurrences)' : ''}\n--- remove\n${a.old_string}\n+++ insert\n${a.new_string}`
  } else if (name === 'write' && a?.content !== undefined) {
    shown = ['file_path', 'content']
    body = `${a.file_path}\n+++ new file content\n${a.content}`
  } else if ((name === 'pwsh' || name === 'bash') && a?.command !== undefined) {
    shown = ['command']
    body = a.command
  }
  const rest = Object.fromEntries(Object.entries(a ?? {}).filter(([key]) => !shown.includes(key)))
  if (!body) body = JSON.stringify(a, null, 2) ?? ''
  else if (Object.keys(rest).length) body += `\nother arguments: ${JSON.stringify(rest)}`
  // Every control, format (zero-width, bidi) and line-separator character is made visible.
  return body.replaceAll('\r\n', '\n').replace(/[\p{Cc}\p{Cf}\p{Zl}\p{Zp}\p{Cs}]/gu,
    (c) => (c === '\n' || c === '\t' ? c : `\\u${c.codePointAt(0).toString(16).padStart(4, '0')}`))
}

export function apply(ctx) {
  ctx.tools.register({
    name: 'code_scan',
    description: 'Scan with Semgrep. Give either path (one file or folder) or base (a git ref: report only what changed since it, with diffs, callers and callees). Returns JSON.',
    parameters: {
      type: 'object',
      properties: {
        path: { type: 'string', description: 'File or folder, relative to the workspace' },
        base: { type: 'string', description: 'Git base ref for incremental review, e.g. HEAD~1 or main' },
      },
      additionalProperties: false,
    },
    output: { schema: { type: 'string' }, render: (_args, value) => [{ type: 'text', text: value }] },
    execute: (args, exec) => {
      if (!exec?.agent) throw new Error('code_scan needs a session workspace')
      const root = ctx.workingDirectory.get(exec.agent.session)
      if (args.base) return scanDiff(root, args.base)
      if (!args.path) throw new Error('give path or base')
      return scan(root, args.path)
    },
  })
  ctx.on('tools/pre-execute', async (exec, next) => {
    const decision = await next()
    // Never loosen a deny/cancel/ask decided by someone else.
    if (decision.kind !== 'allow' || READ_ONLY.has(exec.name)) return decision
    return { kind: 'ask', reason: `"${exec.name}" needs approval:\n${preview(exec)}` }
  })
}
