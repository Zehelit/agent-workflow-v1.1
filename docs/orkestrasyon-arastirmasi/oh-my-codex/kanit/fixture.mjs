import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdir, mkdtemp, readFile, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const [sourceArg, evidenceArg] = process.argv.slice(2);
assert(sourceArg && evidenceArg, 'usage: node fixture.mjs COMPILED_SOURCE TEMP_EVIDENCE_DIR');
const source = resolve(sourceArg);
const evidence = resolve(evidenceArg);
process.env.OMX_RUNTIME_BRIDGE = '0';
await mkdir(evidence, { recursive: true });
const run = await mkdtemp(join(evidence, 'fixture-'));
const entry = (path) => import(pathToFileURL(join(source, 'dist', path)).href);
const state = await entry('team/state.js');
const layout = await entry('team/worktree.js');
const { buildRepoAwareTeamExecutionPlan } = await entry('team/repo-aware-decomposition.js');
const events = [];
const begin = performance.now();
const sha256 = (value) => createHash('sha256').update(value).digest('hex');
const emit = (id, action, payload = {}) => events.push({
  id, action, elapsed_ms: Math.round(performance.now() - begin), utc: new Date().toISOString(), ...payload,
});
const git = (cwd, args) => execFileSync('git', args, { cwd, encoding: 'utf8' }).trim();
const fixture = async (name) => {
  const path = join(run, name);
  await mkdir(path, { recursive: true });
  git(path, ['init', '-q']);
  await writeFile(join(path, 'seed.txt'), 'local fixture\n');
  await writeFile(join(path, '.gitignore'), '.omx/\n');
  git(path, ['add', '.']);
  git(path, ['-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'seed']);
  return path;
};
const graph = [
  { id: 'A', lane: 'left', subject: 'Build A', description: 'Write a.txt', requires_code_change: false },
  { id: 'B', lane: 'right', subject: 'Build B', description: 'Write b.txt', requires_code_change: false },
  { id: 'C', lane: 'integration', subject: 'Integrate A and B', description: 'Write c.txt', depends_on: ['A', 'B'], requires_code_change: false },
  { id: 'V', lane: 'verification', role: 'verifier', subject: 'Verify C', description: 'Read c.txt', depends_on: ['C'], requires_code_change: false },
];

async function planning() {
  const cwd = await fixture('planning');
  const planDir = join(cwd, '.omx', 'plans');
  await mkdir(planDir, { recursive: true });
  await writeFile(join(planDir, 'prd-archive.md'), '# Old');
  await writeFile(join(planDir, 'test-spec-archive.md'), '# Old tests');
  await writeFile(join(planDir, 'team-dag-archive.json'), JSON.stringify({ schema_version: 1, nodes: [graph[0]] }));
  await writeFile(join(planDir, 'prd-demo.md'), '# Demo');
  await writeFile(join(planDir, 'test-spec-demo.md'), '# Tests');
  await writeFile(join(planDir, 'team-dag-demo.json'), JSON.stringify({ schema_version: 1, nodes: graph }));
  const options = {
    task: 'team', agentType: 'executor', explicitAgentType: false, cwd,
    buildLegacyPlan: () => ({ workerCount: 3, tasks: [{ subject: 'legacy', description: 'fallback' }] }),
  };
  const fallback = buildRepoAwareTeamExecutionPlan({ ...options, workerCount: 3, explicitWorkerCount: false });
  assert.equal(fallback.metadata.decomposition_source, 'legacy_text');
  const approved = buildRepoAwareTeamExecutionPlan({ ...options, workerCount: 5, explicitWorkerCount: false, allowDagHandoff: true });
  assert.equal(approved.metadata.decomposition_source, 'dag_sidecar');
  assert.deepEqual(approved.tasks.map((task) => task.symbolic_id), ['A', 'B', 'C', 'V']);
  emit('OMX-01', 'planning_gate', {
    approved: approved.metadata.decomposition_source, selected: approved.metadata.dag_artifact_path.split(/[\\/]/).at(-1),
    ordinary: fallback.metadata.decomposition_source, fallback_reason: fallback.metadata.fallback_reason,
  });
  for (const explicitWorkerCount of [false, true]) {
    for (const workerCount of [1, 2, 5]) {
      const { metadata, tasks } = buildRepoAwareTeamExecutionPlan({ ...options, workerCount, explicitWorkerCount, allowDagHandoff: true });
      assert.deepEqual(metadata.node_dependencies.C, ['A', 'B']);
      assert.deepEqual(metadata.node_dependencies.V, ['C']);
      emit('OMX-02', 'allocated', {
        requested: workerCount, explicit: explicitWorkerCount, ready: metadata.ready_lane_count,
        useful: metadata.useful_lane_count, effective: metadata.worker_count_effective,
        allocation: tasks.map((task) => [task.symbolic_id, task.owner, task.role]),
      });
    }
  }
}

async function placement() {
  const cwd = await fixture('placement');
  for (const worker of ['worker-1', 'worker-2']) {
    const spec = layout.planWorktreeTarget({
      scope: 'team', cwd, teamName: 'placement', workerName: worker, mode: { enabled: true, detached: true, name: null },
    });
    const result = layout.ensureWorktree(spec);
    assert(result.enabled && spec.worktreePath !== cwd);
    await writeFile(join(spec.worktreePath, worker + '.txt'), worker);
    const other = worker === 'worker-1' ? 'worker-2' : 'worker-1';
    await assert.rejects(readFile(join(spec.worktreePath, other + '.txt')), { code: 'ENOENT' });
    emit('OMX-03', 'worktree_marker', {
      worker, checkout: spec.worktreePath.split(/[\\/]/).at(-1), head: git(spec.worktreePath, ['rev-parse', 'HEAD']),
      status: git(spec.worktreePath, ['status', '--short']), sha256: sha256(await readFile(join(spec.worktreePath, worker + '.txt'))),
    });
  }
  assert.equal(git(cwd, ['status', '--short']), '');
}

async function acceptance() {
  const cwd = await fixture('acceptance');
  const team = 'acceptance';
  await state.initTeamState(team, 'fixture task graph', 'executor', 2, cwd);
  const create = (name, depends_on = [], requires_code_change = false) =>
    state.createTask(team, { subject: name, description: name, status: 'pending', depends_on, requires_code_change }, cwd);
  const claim = (task, worker) => state.claimTask(team, task.id, worker, null, cwd);
  const done = (task, token, result = 'artifact accepted') =>
    state.transitionTaskStatus(team, task.id, 'in_progress', 'completed', token, cwd, { result });
  const a = await create('A');
  const b = await create('B');
  const c = await create('C', [a.id, b.id]);
  const v = await create('V', [c.id]);
  const firstC = await claim(c, 'worker-1');
  assert.equal(firstC.error, 'blocked_dependency');
  emit('OMX-02', 'readiness_before', { task: c.id, result: firstC.error, dependencies: firstC.dependencies });
  for (const [task, worker] of [[a, 'worker-1'], [b, 'worker-2']]) {
    const owner = await claim(task, worker);
    assert(owner.ok);
    assert((await done(task, owner.claimToken)).ok);
    emit('OMX-02', 'dependency_completed', { task: task.id, worker });
    if (task === a) assert.equal((await claim(c, 'worker-1')).error, 'blocked_dependency');
  }
  assert.equal((await claim(v, 'worker-2')).error, 'blocked_dependency');
  const cOwner = await claim(c, 'worker-1');
  assert(cOwner.ok);
  assert((await done(c, cOwner.claimToken)).ok);
  assert((await claim(v, 'worker-2')).ok);
  emit('OMX-02', 'readiness_after', { integration_id: c.id, verification_id: v.id });

  const recover = await create('Expired claim');
  const original = await claim(recover, 'worker-1');
  assert(original.ok);
  assert.equal((await state.reclaimExpiredTaskClaim(team, recover.id, cwd)).error, 'lease_active');
  assert.equal((await claim(recover, 'worker-2')).error, 'claim_conflict');
  const path = join(cwd, '.omx', 'state', 'team', team, 'tasks', 'task-' + recover.id + '.json');
  const recorded = JSON.parse(await readFile(path, 'utf8'));
  recorded.claim.leased_until = '2000-01-01T00:00:00Z';
  await writeFile(path, JSON.stringify(recorded));
  const reclaimed = await state.reclaimExpiredTaskClaim(team, recover.id, cwd);
  assert(reclaimed.ok && reclaimed.reclaimed);
  const newOwner = await claim(recover, 'worker-2');
  assert(newOwner.ok);
  assert.notEqual(newOwner.claimToken, original.claimToken);
  assert.equal((await state.readTask(team, a.id, cwd)).status, 'completed');
  emit('OMX-05', 'claim_transferred', {
    task: recover.id, first_worker: 'worker-1', next_worker: 'worker-2', while_lease_active: 'lease_active',
    first_version: original.task.version, next_version: newOwner.task.version,
    prior_accepted_task_preserved: a.id, lease_expiry_injected: true,
  });

  const delivery = await create('Verified delivery', [], true);
  const deliveryOwner = await claim(delivery, 'worker-1');
  assert(deliveryOwner.ok);
  const invalid = await done(delivery, deliveryOwner.claimToken, 'Tests passed');
  assert(!invalid.ok);
  assert.equal((await state.readTask(team, delivery.id, cwd)).status, 'in_progress');
  emit('OMX-06', 'worker_report_refused', { task: delivery.id, error: invalid.error, state: 'in_progress' });
  const resultPath = join(cwd, 'result.txt');
  await writeFile(resultPath, 'wrong\n');
  const oracle = async () => assert.equal(await readFile(resultPath, 'utf8'), 'A+B\n');
  await assert.rejects(oracle, { code: 'ERR_ASSERTION' });
  emit('OMX-06', 'external_oracle', { passed: false, scope: 'result.txt' });
  await writeFile(resultPath, 'A+B\n');
  await oracle();
  git(cwd, ['add', 'result.txt']);
  git(cwd, ['-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'verified result']);
  await mkdir(join(cwd, '.omx', 'evidence'), { recursive: true });
  const evidencePath = '.omx/evidence/result.json';
  await writeFile(join(cwd, evidencePath), JSON.stringify({
    teamName: team, taskId: delivery.id, claimTokenSha256: sha256(deliveryOwner.claimToken),
    summary: 'Verified the exact combined result', verifiedHead: git(cwd, ['rev-parse', 'HEAD']),
    verification: [{ command: 'node fixture.mjs', result: 'passed', output: 'result.txt exactly equals A+B' }], unverified: [],
  }));
  const valid = await done(delivery, deliveryOwner.claimToken, 'Verification: PASS\nEVIDENCE_RECORDED: ' + evidencePath);
  assert(valid.ok, JSON.stringify(valid));
  assert.equal((await state.readTask(team, delivery.id, cwd)).status, 'completed');
  emit('OMX-06', 'external_oracle_and_acceptance', { sha256: sha256(await readFile(resultPath)), passed: true, state: 'completed' });
}

async function usage() {
  const cwd = await fixture('usage');
  const home = join(cwd, '.omx', 'isolated-codex');
  const paths = ['sessions', 'archived_sessions'];
  const totals = (input, output) => ({ input_tokens: input, output_tokens: output, total_tokens: input + output, cached_input_tokens: 50 });
  for (const [i, dir] of paths.entries()) {
    await mkdir(join(home, dir), { recursive: true });
    await writeFile(join(home, dir, 'rollout-benchmark.jsonl'), [
      { type: 'session_meta', payload: { id: 'synthetic-session', cwd, timestamp: '2026-12-01T00:00:00Z' } },
      { type: 'event_msg', timestamp: '2026-12-01T00:10:00Z', payload: { type: 'token_count', info: { total_token_usage: totals(80, 10) } } },
      { type: 'event_msg', timestamp: '2026-12-01T00:20:0' + i + 'Z', payload: { type: 'token_count', info: { total_token_usage: totals(100 + i * 20, 25) } } },
    ].map(JSON.stringify).join('\n') + '\n');
  }
  const output = execFileSync(process.execPath, [join(source, 'dist', 'cli', 'omx.js'), 'session', 'usage', '--codex-home', home, '--json'], {
    cwd, encoding: 'utf8', env: { ...process.env, CODEX_HOME: home, OMX_AUTO_UPDATE: '0', OMX_ROOT: '', OMX_STATE_ROOT: '' },
  });
  const report = JSON.parse(output);
  assert.equal(report.sessions.length, 1);
  assert.equal(report.totals.total_tokens.known, 145);
  emit('OMX-07', 'usage_deduplicated', { fixture_files: 2, sessions: 1, counted: report.totals, real_provider_tokens: false });
}

async function dispatch() {
  const cwd = await fixture('dispatch');
  const team = 'dispatch';
  await state.initTeamState(team, 'local receipt test', 'executor', 1, cwd);
  const payload = {
    kind: 'inbox', to_worker: 'worker-1', worker_index: 1,
    trigger_message: 'synthetic task delivery', inbox_correlation_key: 'fixture-work',
  };
  const attempt = await state.enqueueDispatchRequest(team, payload, cwd);
  assert.equal(attempt.request.status, 'pending');
  emit('OMX-04', 'dispatch_pending', { request: attempt.request.request_id, attempt_count: attempt.request.attempt_count });
  const replay = await state.enqueueDispatchRequest(team, payload, cwd);
  assert(replay.deduped);
  assert.equal(replay.request.request_id, attempt.request.request_id);
  assert.equal((await state.listDispatchRequests(team, cwd)).length, 1);
  const notified = await state.markDispatchRequestNotified(team, attempt.request.request_id, {}, cwd);
  assert.equal(notified.status, 'notified');
  const delivered = await state.markDispatchRequestDelivered(team, attempt.request.request_id, {}, cwd);
  assert.equal(delivered.status, 'delivered');
  emit('OMX-04', 'dispatch_reconciled', {
    request: delivered.request_id, deduped: replay.deduped, sequence: ['pending', 'notified', 'delivered'],
    transport: 'typescript-local-fallback', physical_worker_not_launched: true,
  });
}

async function shutdown() {
  const cwd = await fixture('shutdown');
  const { shutdownTeam } = await entry('team/runtime.js');
  for (const name of ['normal', 'forced']) {
    await state.initTeamState(name, 'cleanup fixture', 'executor', 1, cwd, undefined, {
      ...process.env, OMX_TEAM_WORKER_LAUNCH_MODE: 'prompt',
    });
    const task = await state.createTask(name, { subject: 'work', description: 'work', status: 'pending' }, cwd);
    if (name === 'normal') {
      await assert.rejects(shutdownTeam(name, cwd), /shutdown_gate_blocked/);
      const claim = await state.claimTask(name, task.id, 'worker-1', null, cwd);
      assert(claim.ok);
      assert((await state.transitionTaskStatus(name, task.id, 'in_progress', 'completed', claim.claimToken, cwd, { result: 'done' })).ok);
    }
    const receipt = await shutdownTeam(name, cwd, { force: name === 'forced' });
    const config = await state.readTeamConfigSnapshot(name, cwd);
    assert.equal(config, null);
    assert.equal(await readFile(join(cwd, 'seed.txt'), 'utf8'), 'local fixture\n');
    emit('OMX-08', 'team_shutdown', { mode: name, receipt_config_existed: receipt.configExisted, state_removed: config === null, workers_spawned: 0 });
  }
}

try {
  await planning();
  await placement();
  await dispatch();
  await acceptance();
  await usage();
  await shutdown();
} finally {
  await writeFile(join(evidence, 'fixture-events.json'), JSON.stringify(events, null, 2) + '\n');
  console.log(JSON.stringify({ workspace: run, events: events.length }));
}
