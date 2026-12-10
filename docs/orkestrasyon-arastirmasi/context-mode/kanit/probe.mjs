import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { access, mkdir, mkdtemp, readFile, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const [checkout, bundle, output] = process.argv.slice(2).map((x) => resolve(x));
await mkdir(output, { recursive: true });
const { spawnBundle } = await import(pathToFileURL(join(checkout, 'e2e/harness/mcp-client.mjs')));
const cases = [];
const targets = ['begin-marker-U57', 'middle-marker-N64', 'end-marker-Z81'];
const expected = ['RESULT_84217', 'RESULT_58931', 'RESULT_22741'];
const rows = Array.from({ length: 3000 }, (_, i) => 'record ' + i + ' diagnostic=' + (i * 59117 % 17942557) + ' alphabet lorem ipsum multiword');
for (let i = 0; i < targets.length; i++) rows[[0, 1499, 2999][i]] = targets[i] + ' api/path Örnek Çağrı ' + expected[i];
const contents = rows.join('\n') + '\n';
const encoder = (data) => Buffer.byteLength(data, 'utf8');
const hash = (data) => createHash('sha256').update(data).digest('hex');
const text = (r) => (r.content ?? []).map(c => c.text ?? '').join('\n');
const now = () => new Date().toISOString();

async function profile() {
  const stage = await mkdtemp(join(output, 'fixture-'));
  const repo = join(stage, 'repo');
  await mkdir(repo);
  execFileSync('git', ['init', '-q', repo]);
  const file = join(repo, 'fixture.log');
  await writeFile(file, contents, 'utf8');
  return { stage, repo, file };
}

async function test(n) {
  const { stage, repo, file } = await profile();
  const code = 'process.stdout.write(require("node:fs").readFileSync(' + JSON.stringify(file) + ', "utf8"))';
  const raw = execFileSync(process.execPath, ['-e', code], { cwd: repo, encoding: 'utf8' });
  assert.equal(raw, contents);
  const client = spawnBundle(join(bundle, 'server.mjs'), {
    ...process.env, CONTEXT_MODE_DATA_DIR: join(stage, 'data'), CLAUDE_PROJECT_DIR: repo,
  }, ['--agent', 'codex'], { cwd: repo });
  const call = (name, args) => client.request('tools/call', { name, arguments: args });
  try {
    const server = await client.request('initialize', { protocolVersion: '2025-06-18', capabilities: {},
      clientInfo: { name: 'fixture-context', version: '0.0.1' } });
    client.notify('notifications/initialized');
    const tools = (await client.request('tools/list')).tools.map(x => x.name);
    const processed = await call('ctx_execute', { language: 'javascript', code });
    assert(!processed.isError, text(processed));
    const findings = [];
    const visible = [text(processed)];
    for (let i = 0; i < targets.length; i++) {
      const before = performance.now();
      const reply = await call('ctx_search', { queries: [targets[i]], scope: 'project' });
      visible.push(text(reply));
      findings.push({ query: targets[i], found: text(reply).includes(expected[i]),
        reply_bytes: encoder(text(reply)), ms: Math.round(performance.now() - before) });
    }
    const missing = await call('ctx_search', { queries: ['not-present-sentinel-63Q'], scope: 'project' });
    for (const value of expected) assert(!text(missing).includes(value), text(missing));
    const stats = await call('ctx_stats', {});
    const batch = await call('ctx_batch', {
      commands: [
        'echo CM_BATCH_FIRST > fixture-first.txt; echo CM_BATCH_FIRST',
        'echo CM_BATCH_FAIL > fixture-fail.txt; echo CM_BATCH_FAIL; exit 17',
        'echo CM_BATCH_AFTER > fixture-after.txt; echo CM_BATCH_AFTER',
      ],
      queries: ['CM_BATCH_FIRST', 'CM_BATCH_FAIL', 'CM_BATCH_AFTER'],
    });
    const batchText = text(batch);
    const batchMarkers = await Promise.all(['first', 'fail', 'after'].map(async marker => ({
      marker, exists: await access(join(repo, `fixture-${marker}.txt`)).then(() => true, () => false),
    })));
    const replyBytes = encoder(text(processed));
    assert(replyBytes < encoder(raw));
    for (const item of findings) assert(item.found, JSON.stringify(findings));
    await writeFile(join(stage, 'visible-text.json'), JSON.stringify(visible), 'utf8');
    cases.push({ run: n, utc: now(), server: server.serverInfo, tools, corpus_sha256: hash(await readFile(file)),
      raw_bytes: encoder(raw), execute_visible_bytes: replyBytes, search_visible_bytes: findings.reduce((a,b) => a + b.reply_bytes, 0),
      batch: { isError: Boolean(batch.isError), visible_bytes: encoder(batchText), reply: batchText,
        markers: batchMarkers },
      findings, absent_query_returned_no_fixture_values: true, stats_visible_bytes: encoder(text(stats)) });
  } finally {
    await client.close();
  }
}

async function boundaryTest() {
  const { stage, repo } = await profile();
  const data = join(stage, 'data');
  const branch = join(stage, 'branch');
  execFileSync('git', ['-C', repo, '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.test',
    '-c', 'commit.gpgsign=false', 'commit', '-q', '--allow-empty', '-m', 'Fixture root']);
  execFileSync('git', ['-C', repo, 'worktree', 'add', '-q', '-b', 'scope-fixture', branch]);
  const env = { ...process.env, CONTEXT_MODE_DATA_DIR: data };
  const client = spawnBundle(join(bundle, 'server.mjs'), env, ['--agent', 'codex'], { cwd: repo });
  const caller = (sessionId, cwd) => (name, args) => client.request('tools/call', {
    name, arguments: args,
    _meta: { sessionId, 'codex/sandbox-state-meta': { sandboxCwd: pathToFileURL(cwd).href } },
  });
  const query = 'isolated scope query';
  const value = 'FIXTURE_KEY_049651';
  const matrix = [];
  try {
    await client.request('initialize', { protocolVersion: '2025-06-18', capabilities: {},
      clientInfo: { name: 'fixture-scope', version: '0.0.1' } });
    client.notify('notifications/initialized');
    const indexed = await caller('main', repo)('ctx_index', { content: query + ' ' + value, source: 'scope-fixture' });
    assert(!indexed.isError, text(indexed));
    for (const [label, session, cwd, wanted] of [
      ['origin', 'main', repo, [true, true, true]],
      ['another-session-same-worktree', 'worker-same', repo, [false, true, true]],
      ['another-session-another-worktree', 'worker-other', branch, [false, false, true]],
    ]) {
      let i = 0;
      for (const scope of ['session', 'worktree', 'project']) {
        const reply = await caller(session, cwd)('ctx_search', { queries: [query], scope });
        const found = text(reply).includes(value);
        assert.equal(found, wanted[i++], `${label} ${scope}: ${text(reply)}`);
        matrix.push({ label, scope, found });
      }
    }
  } finally {
    await client.close();
  }

  const obstructed = join(stage, 'blocked-data-root');
  await writeFile(obstructed, 'fixture occupies this path');
  const hook = (tool_name, tool_input, fault, hook_event_name = 'PreToolUse') => {
    const input = { hook_event_name, session_id: 'main', cwd: repo, tool_name, tool_input };
    const result = spawnSync(process.execPath, [join(bundle, 'hook.mjs'), '--agent', 'codex'], {
      input: JSON.stringify(input), encoding: 'utf8', env: { ...env, CONTEXT_MODE_DATA_DIR: obstructed, CM_HOOK_FAULT: fault },
    });
    const encoded = result.stdout.trim().replaceAll(JSON.stringify(stage).slice(1, -1), '<fixture>');
    const decision = encoded ? JSON.parse(encoded) : {};
    return { tool_name, hook_event_name, fault, status: result.status, decision, stderr: result.stderr.replaceAll(stage, '<fixture>') };
  };
  const hooks = [hook('Bash', { command: 'cat fixture.log' }, ''),
    hook('apply_patch', {}, 'policy'), hook('Bash', { command: 'cat fixture.log' }, 'policy'),
    hook('mcp__context_mode__ctx_search', { queries: [query] }, 'policy'),
    hook('Bash', { command: 'cat fixture.log' }, 'policy', 'PostToolUse')];
  assert(hooks.every(h => h.status === 0));
  assert.equal(hooks[2].decision.hookSpecificOutput.permissionDecision, 'deny');
  assert.equal(hooks[4].decision.hookSpecificOutput?.permissionDecision, undefined);
  assert(hooks.slice(1).every(h => h.stderr.includes('injected fault at policy')));
  const unavailable = spawnBundle(join(bundle, 'server.mjs'), { ...env, CONTEXT_MODE_DATA_DIR: obstructed },
    ['--agent', 'codex'], { cwd: repo });
  let error;
  try {
    await unavailable.request('initialize', { protocolVersion: '2025-06-18', capabilities: {},
      clientInfo: { name: 'fixture-unavailable-index', version: '0.0.1' } });
    unavailable.notify('notifications/initialized');
    const reply = await unavailable.request('tools/call', { name: 'ctx_search', arguments: { queries: [query] } });
    assert(reply.isError, text(reply));
    error = text(reply).replaceAll(stage, '<fixture>');
  } finally {
    await unavailable.close();
  }
  const local = spawnSync(process.execPath, ['-e', 'process.stdout.write("fixture-ok")'], { encoding: 'utf8', cwd: repo });
  assert.equal(local.stdout, 'fixture-ok');
  await writeFile(join(output, 'boundary-results.json'), JSON.stringify({ matrix, hooks, unavailable_index: error,
    fixture_control: local.stdout }, null, 2) + '\n');
}

try {
  for (let i = 1; i <= 3; i++) await test(i);
  await boundaryTest();
} finally {
  await writeFile(join(output, 'probe-results.json'), JSON.stringify(cases, null, 2) + '\n');
  console.log(JSON.stringify(cases.map(({run,raw_bytes,execute_visible_bytes,search_visible_bytes,findings}) =>
    ({run,raw_bytes,execute_visible_bytes,search_visible_bytes,found:findings.filter(i=>i.found).length}))));
}
