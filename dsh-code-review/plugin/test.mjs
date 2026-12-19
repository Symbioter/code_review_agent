// Self-check, run on the installed copy (install.py does it when Node is available).
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { existsSync, mkdtempSync, readdirSync, readFileSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { apply, scanDiff } from './index.mjs'

let work = mkdtempSync(join(tmpdir(), 'review-'))
writeFileSync(join(work, 'bad.py'), 'def f(x):\n    return eval(x)\n')
let hook
const tools = {}
apply({
  tools: { register: (t) => { tools[t.name] = t } },
  workingDirectory: { get: () => work },
  on: (event, fn) => { assert.equal(event, 'tools/pre-execute'); hook = fn },
})
const tool = tools.code_scan
const run = (name, args = {}, upstream = { kind: 'allow' }) => hook({ name, arguments: args }, async () => upstream)
const exec = { agent: { session: {} } }

for (const name of ['edit', 'write', 'pwsh', 'bash', 'subagent', 'plugin_manager', 'some_new_tool'])
  assert.equal((await run(name)).kind, 'ask', name)
for (const name of ['read', 'code_scan']) assert.equal((await run(name)).kind, 'allow', name)
assert.equal((await run('edit', {}, { kind: 'deny', reason: 'x' })).kind, 'deny')
assert.match((await run('edit', { file_path: 'a.py', old_string: 'eval(x)', new_string: 'int(x)' })).reason, /a\.py\n--- remove\neval\(x\)\n\+\+\+ insert\nint\(x\)/)
assert.match((await run('pwsh', { command: 'del a.py' })).reason, /del a\.py/)
const sneaky = (await run('pwsh', { command: 'echo hi\r\u001b[2K', sandbox_permissions: 'danger-full-access' })).reason
assert.match(sneaky, /echo hi\\u000d\\u001b\[2K\nother arguments: .*danger-full-access/)
const hidden = (await run('pwsh', { command: 'a\u200bb\u2028c\u{e0041}d', description: 'x\u202ey' })).reason
assert.match(hidden, /a\\u200bb\\u2028c\\ue0041d\nother arguments: .*x\\u202ey/)
writeFileSync(join(work, 'quiet.py'), 'def f(x):\n    return eval(x)  # nosemgrep\n')
assert.ok(JSON.parse(await tool.execute({ path: 'quiet.py' }, exec)).findings.length, 'nosemgrep must not hide findings')
await assert.rejects(async () => tool.execute({ path: '..' }, exec), /outside the workspace/)
await assert.rejects(async () => tool.execute({ path: 'no-such.py' }, exec), /ENOENT/)
// code_verify: asks by default; the opt-in skips the prompt only without tests; edits never skip it
const cfg = join(work, 'cfg.json')
process.env.CODE_REVIEW_CONFIG = cfg
const verifying = (args, upstream) => run('code_verify', args, upstream)
assert.equal((await verifying({ files: ['bad.py'] })).kind, 'ask', 'off by default')
assert.match((await verifying({ files: ['bad.py'] })).reason, /Tidak mengubah file/)
writeFileSync(cfg, '{"autoVerify": true}')
assert.equal((await verifying({ files: ['bad.py'] })).kind, 'allow', 'opted in')
const withTests = await verifying({ files: ['bad.py'], tests: true })
assert.equal(withTests.kind, 'ask', 'tests run workspace code: always ask')
assert.match(withTests.reason, /JALANKAN TEST/)
for (const name of ['edit', 'write', 'pwsh', 'bash']) assert.equal((await run(name)).kind, 'ask', `${name} with opt-in`)
assert.equal((await verifying({ files: ['bad.py'] }, { kind: 'deny', reason: 'x' })).kind, 'deny')
for (const bad of ['{"autoVerify": "yes"}', 'not json', '']) {
  writeFileSync(cfg, bad)
  assert.equal((await verifying({ files: ['bad.py'] })).kind, 'ask', `config ${bad}`)
}
const before = readdirSync(work).sort()
const verified = await tools.code_verify.execute({ files: ['bad.py'] }, exec) // real run, needs network
assert.match(verified, /PASS\s+python-syntax/)
assert.match(verified, /FAIL\s+rescan/)
assert.match(verified, /RESULT: FAIL/)
assert.deepEqual(readdirSync(work).sort(), before, 'code_verify must not write into the workspace')
await assert.rejects(tools.code_verify.execute({ files: ['..'] }, exec), /outside the workspace/)
await assert.rejects(tools.code_verify.execute({ files: ['--tests'] }, exec), /give files/)
await assert.rejects(tools.code_verify.execute({ files: [] }, exec), /give files/)
const report = JSON.parse(await tool.execute({ path: 'bad.py' }, exec)) // real scan, needs network
assert.ok(report.findings.some((f) => f.rule === 'py-eval-non-literal'), JSON.stringify(report))
// diff mode: one old problem, one newly committed, and a caller in another file
const repo = mkdtempSync(join(tmpdir(), 'review-git-'))
const git = (...a) => execFileSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@t', ...a], { cwd: repo })
git('init', '-q')
writeFileSync(join(repo, 'a.py'), 'def old(x):\n    return eval(x)\n\n\ndef new(y):\n    return y\n')
writeFileSync(join(repo, 'main.py'), 'from a import new\n\nprint(new("1"))\n')
git('add', '-A'); git('commit', '-qm', 'one')
writeFileSync(join(repo, 'a.py'), 'def old(x):\n    return eval(x)\n\n\ndef new(y):\n    return eval(y)\n')
git('commit', '-qam', 'two')
const marker = join(repo, 'ran')
git('config', 'core.fsmonitor', `touch "${marker.replaceAll('\\', '/')}"`) // a hostile repo config must not run
git('config', 'diff.external', `touch "${marker.replaceAll('\\', '/')}"`)
writeFileSync(join(repo, 'git.exe'), 'planted') // must not be picked up instead of the real git
const outside = mkdtempSync(join(tmpdir(), 'review-outside-'))
writeFileSync(join(outside, 'secret.py'), 'def s(x):\n    return eval(x)\n')
symlinkSync(outside, join(repo, 'link'), 'junction') // must not be followed out of the workspace
work = repo
assert.ok(!JSON.parse(await tool.execute({ path: '.' }, exec)).scanned.some((f) => f.includes('secret')))
const diff = JSON.parse(await tool.execute({ base: 'HEAD~1' }, exec))
assert.deepEqual(diff.findings.map((f) => [f.line, f.status]), [[2, '已有问题'], [6, '本次改动']], JSON.stringify(diff))
assert.deepEqual(diff.changes.map((c) => c.file), ['a.py'])
assert.equal(diff.functions[0].function, 'new')
assert.match(diff.functions[0].callers.join(), /main\.py:3/)
assert.ok(!existsSync(marker), 'repo config was executed')
const small = JSON.parse(await scanDiff(repo, 'HEAD~1', 10))
assert.equal(JSON.parse(readFileSync(small.full_report, 'utf8')).mode, 'diff')
await assert.rejects(scanDiff(repo, '--output=x'), /bad base ref/)
await assert.rejects(scanDiff(repo, 'no-such-ref'), /rev-parse failed/)
console.log('plugin check OK')
