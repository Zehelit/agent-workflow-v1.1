import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { mkdir, readdir, readFile, writeFile } from 'node:fs/promises';
import { createRequire, syncBuiltinESMExports } from 'node:module';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { setTimeout as delay } from 'node:timers/promises';

const [checkout, root] = process.argv.slice(2).map(value => resolve(value));
assert(!existsSync(root), 'Use an unused output directory');
await mkdir(root, { recursive: true });
Object.assign(process.env, {
    RERUN_DATA_DIR: join(root, 'data'), RERUN_HUB_BASE_URL: '', RERUN_API_KEY: '',
    RERUN_REMOTE_COMPUTERS: 'off', RERUN_DESKTOP: 'off',
});
const cleanupErrors = [];
const fs = createRequire(import.meta.url)('node:fs/promises');
const originalRm = fs.rm;
fs.rm = async (target, ...args) => {
    try {
        return await originalRm(target, ...args);
    } catch (error) {
        const targetPath = String(target);
        if (targetPath.startsWith(join(root, 'data', 'agents'))) cleanupErrors.push({
            target: targetPath.replace(root, '<fixture>'),
            code: error.code, path: String(error.path).replace(root, '<fixture>'), syscall: error.syscall,
        });
        throw error;
    }
};
syncBuiltinESMExports();
const load = path => import(pathToFileURL(join(checkout, 'apps/engine/src', path)).href);
const { createServer } = await load('http/server.ts');
const { migrate } = await load('db/migrate.ts');
const { workspaceDir } = await load('config/paths.ts');
const { getRun, listRunsByAgent } = await load('db/repos/runs.ts');
const { listAgentIndex } = await load('db/repos/agents.ts');
const { getSession, listSessions } = await load('db/repos/sessions.ts');
const { startScriptedModel } = await load('remote/__fixtures__/scripted-model.mjs');
const { serializeApprovalDecisions } = await import(pathToFileURL(join(checkout, 'packages/contracts/dist/index.js')).href);

await migrate();
const app = createServer();
const started = performance.now();
const trace = [];
const record = {};
const send = (method, path, body) => app.request(path, {
    method, headers: { 'content-type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
});
async function json(method, path, body, status) {
    const response = await send(method, path, body);
    const text = await response.text();
    assert.equal(response.status, status, `${method} ${path}: ${text}`);
    return JSON.parse(text);
}
async function waitFor(check, label, timeout = 15000) {
    const end = performance.now() + timeout;
    while (performance.now() < end) {
        const result = await check();
        if (result) return result;
        await delay(30);
    }
    throw Error(`Timed out: ${label}`);
}
const handle = (name, args) => ({ toolCalls: [{ name, arguments: args }] });
const marker = name => ({ text: `FIXTURE-ANSWER-${name}` });
const marks = values => values.map(value => ({ task: `FIXTURE-TASK-${value}`, title: `Fixture ${value}` }));
const approvalAction = 'Create the inert Rerun fixture marker';
let coworker;
const provider = await startScriptedModel(async ({ tools, lastText, last, messages }) => {
    const hit = lastText.match(/FIXTURE-(?:TASK|CALL|ROUTINE|WEBHOOK)-[A-Z]+/)?.[0];
    const approvalReply = lastText.includes('**APPROVED**') && lastText.includes(approvalAction);
    if (!hit && !approvalReply && !lastText.includes('FIXTURE-PARENT-') && last?.role !== 'tool') return marker('AUX');
    const event = { role: last?.role, marker: hit, start_ms: Math.round(performance.now() - started),
        hasDelegate: tools.includes('delegate_tasks'), hasCall: tools.includes('call_agent'),
        parentMarker: messages.some(item => JSON.stringify(item.content ?? '').includes('FIXTURE-PRIVATE-PARENT')) };
    trace.push(event);
    let answer;
    if (approvalReply && tools.includes('fs_write')) {
        answer = handle('fs_write', { path: 'approved-fixture.txt', content: 'FIXTURE-USER-APPROVED' });
    } else if (hit === 'FIXTURE-ROUTINE-APPROVAL' && tools.includes('request_approval')) {
        answer = handle('request_approval', { approvals: [{ action: approvalAction }] });
    } else if (hit?.startsWith('FIXTURE-TASK-') && last?.role !== 'tool') {
        const id = hit.split('-').at(-1);
        await delay(id === 'A' ? 650 : id === 'HOLD' || id === 'LATE' ? 2300 : 370);
        if (id === 'FILE' && tools.includes('fs_read')) answer = handle('fs_read', { path: 'fixture-input.txt' });
        else answer = marker(id);
    } else if (hit?.startsWith('FIXTURE-CALL-') && last?.role !== 'tool') {
        await delay(750);
        answer = marker(hit.split('-').at(-1));
    } else if (last?.role === 'tool') {
        event.toolResult = lastText.slice(0, 2500);
        const childFile = !tools.includes('delegate_tasks') && JSON.stringify(messages).includes('FIXTURE-TASK-FILE');
        if (!tools.includes('delegate_tasks') && tools.includes('fs_write') && lastText.includes('FIXTURE-INPUT-384')) {
            answer = handle('fs_write', { path: 'fixture-output.txt', content: 'FIXTURE-OUTPUT-528' });
        } else answer = marker(childFile ? 'FILE' : 'PARENT');
    } else if (lastText.includes('FIXTURE-PARENT-SINGLE')) answer = handle('delegate_tasks', { tasks: marks(['FILE']) });
    else if (lastText.includes('FIXTURE-PARENT-FIVE')) answer = handle('delegate_tasks', { tasks: marks(['A', 'B', 'C', 'D', 'E']) });
    else if (lastText.includes('FIXTURE-PARENT-CANCEL')) answer = handle('delegate_tasks', { tasks: marks(['DONE', 'HOLD', 'LATE']) });
    else if (lastText.includes('FIXTURE-PARENT-NOWAIT')) answer = handle('call_agent', { agent: coworker, message: 'FIXTURE-CALL-ASYNC', wait: false });
    else if (lastText.includes('FIXTURE-PARENT-WAIT')) answer = handle('call_agent', { agent: coworker, message: 'FIXTURE-CALL-SYNC', wait: true });
    else answer = marker(hit?.split('-').at(-1) ?? 'PARENT');
    event.end_ms = Math.round(performance.now() - started);
    return answer;
});

try {
    const connection = await json('POST', '/connections', { name: 'Scripted', provider: 'custom', baseUrl: provider.url, models: ['scripted'] }, 201);
    const agent = name => json('POST', '/agents', { config: { name, connectionId: connection.id, provider: 'custom', model: 'scripted', tools: { delegate: true, callAgent: true } } }, 201);
    const parent = (await agent('Fixture parent')).id;
    coworker = (await agent('Fixture coworker')).id;
    const routine = (await agent('Fixture routine')).id;
    const dir = workspaceDir(parent);
    await mkdir(dir, { recursive: true });
    await writeFile(join(dir, 'fixture-input.txt'), 'FIXTURE-INPUT-384');
    async function settle(agentId, runId) {
        return waitFor(async () => {
            const row = await getRun(agentId, runId);
            return row?.finishedAt ? row : null;
        }, runId);
    }
    async function chat(message, label) {
        const response = await send('POST', `/agents/${parent}/chat`, { message, callableAgentIds: [coworker] });
        assert.equal(response.status, 200);
        const sessionId = response.headers.get('x-session-id');
        const runId = response.headers.get('x-run-id');
        const text = await response.text();
        const row = await settle(parent, runId);
        record[label] = { sessionId, runId, row, stream: text.slice(-6000) };
        assert(text.includes('FIXTURE-ANSWER-PARENT'), `${label} missing acceptance marker`);
    }
    await chat('FIXTURE-PARENT-SINGLE FIXTURE-PRIVATE-PARENT', 'single');
    record.file = { content: await readFile(join(dir, 'fixture-output.txt'), 'utf8'), agent_ids: (await listAgentIndex()).map(x => x.id),
        agent_directories: await readdir(join(root, 'data', 'agents')) };
    assert.equal(record.file.content, 'FIXTURE-OUTPUT-528');
    assert.equal(record.file.agent_ids.length, 3);
    await chat('FIXTURE-PARENT-FIVE FIXTURE-PRIVATE-PARENT', 'five');
    await chat('FIXTURE-PARENT-NOWAIT', 'nowait');
    await chat('FIXTURE-PARENT-WAIT', 'wait');
    record.coworker_runs = await waitFor(async () => {
        const rows = await listRunsByAgent(coworker);
        return rows.length === 2 && rows.every(row => row.finishedAt) ? rows : null;
    }, 'two persistent coworker runs');
    if (typeof listSessions === 'function') record.coworker_sessions = await listSessions(coworker);

    const schedule = await json('POST', `/agents/${routine}/schedules`, { name: 'Fixture cron', body: 'FIXTURE-ROUTINE-CRON', cron: '0 * * * *', timezone: 'UTC' }, 201);
    const due = await json('POST', `/agents/${routine}/schedules/${schedule.slug}/run`, {}, 202);
    record.cron = { configuration: schedule, result: await settle(routine, due.runId) };
    const once = await json('POST', `/agents/${routine}/schedules`, { name: 'Fixture once', body: 'FIXTURE-ROUTINE-ONCE', runAt: '2034-12-01T10:00:00.000Z' }, 201);
    const onceRun = await json('POST', `/agents/${routine}/schedules/${once.slug}/run`, {}, 202);
    record.once = { configuration: once, result: await settle(routine, onceRun.runId) };
    const trigger = await json('POST', `/agents/${routine}/triggers`, { name: 'Fixture webhook', body: 'FIXTURE-WEBHOOK-FIRE', methods: ['POST'] }, 201);
    const payload = { token: trigger.token, method: 'POST', query: '', contentType: 'application/json', body: '{"fixture":42}', bodyBytes: 14 };
    const fired = await json('POST', `/agents/${routine}/triggers/${trigger.slug}/fire`, payload, 202);
    record.webhook = { slug: trigger.slug, result: await settle(routine, fired.runId) };
    const repeated = await json('POST', `/agents/${routine}/triggers/${trigger.slug}/fire`, payload, 202);
    record.webhook.repeated = await settle(routine, repeated.runId);
    assert.notEqual(record.webhook.repeated.id, record.webhook.result.id);

    const stopStream = await send('POST', `/agents/${parent}/chat`, { message: 'FIXTURE-PARENT-CANCEL' });
    assert.equal(stopStream.status, 200);
    const stoppedId = stopStream.headers.get('x-run-id');
    const stoppedSession = stopStream.headers.get('x-session-id');
    const reader = stopStream.body.getReader();
    const decoder = new TextDecoder();
    let traceText = '';
    let cancel;
    while (true) {
        const next = await reader.read();
        if (next.done) break;
        traceText += decoder.decode(next.value, { stream: true });
        if (!cancel && traceText.includes('"title":"Fixture DONE","status":"done"')) {
            cancel = json('POST', `/agents/${parent}/runs/${stoppedId}/cancel`, {}, 200);
        }
    }
    assert(cancel, 'No terminal child progress was seen for the completed fixture');
    const cancellation = await cancel;
    const stoppedRun = await settle(parent, stoppedId);
    const persisted = await json('GET', `/agents/${parent}/sessions/${stoppedSession}/messages`, undefined, 200);
    record.cancel = { response: cancellation, result: stoppedRun,
        saw_child_marker_in_progress: traceText.includes('FIXTURE-ANSWER-DONE'),
        saw_child_marker_in_history: JSON.stringify(persisted).includes('FIXTURE-ANSWER-DONE'),
        saw_late_marker_in_history: JSON.stringify(persisted).includes('FIXTURE-ANSWER-LATE') };

    const approvalSchedule = await json('POST', `/agents/${routine}/schedules`, { name: 'Fixture approval', body: 'FIXTURE-ROUTINE-APPROVAL', cron: '0 * * * *', timezone: 'UTC' }, 201);
    const needsApproval = await json('POST', `/agents/${routine}/schedules/${approvalSchedule.slug}/run`, {}, 202);
    const firstRun = await settle(routine, needsApproval.runId);
    const beforeReply = await getSession(routine, needsApproval.sessionId);
    const approvalPath = join(workspaceDir(routine), 'approved-fixture.txt');
    assert(!existsSync(approvalPath));
    const approvalMessage = serializeApprovalDecisions([{ action: approvalAction, decision: 'approved' }]);
    const reply = await send('POST', `/agents/${routine}/chat`, { sessionId: needsApproval.sessionId,
        message: approvalMessage, author: { id: 'fixture-approver', name: 'Fixture approver' }, source: 'api' });
    assert.equal(reply.status, 200);
    await reply.text();
    const approvalRun = await settle(routine, reply.headers.get('x-run-id'));
    assert.equal(reply.headers.get('x-session-id'), needsApproval.sessionId);
    const approvedFile = await readFile(approvalPath, 'utf8');
    assert.equal(approvedFile, 'FIXTURE-USER-APPROVED');
    record.approval = { original: firstRun, session_before_reply: beforeReply, accepted: approvalRun,
        same_session: true, no_file_before_approval: true, file_after_approval: approvedFile };

    record.usage = await json('GET', '/usage/runs?' + new URLSearchParams({ from: new Date(Date.now() - 3600_000).toISOString(), to: new Date(Date.now() + 1000).toISOString() }), undefined, 200);
    assert.equal(new Set([record.once.result.sessionId, record.cron.result.sessionId, record.webhook.result.sessionId]).size, 3);
} finally {
    record.trace = trace;
    record.cleanup_errors = cleanupErrors;
    await writeFile(join(root, 'observations.json'), JSON.stringify(record, null, 2) + '\n');
    await provider.close();
}
console.log(JSON.stringify(Object.keys(record)));
