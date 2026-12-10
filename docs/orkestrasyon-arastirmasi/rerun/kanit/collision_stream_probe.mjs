import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { setTimeout as delay } from 'node:timers/promises';

const [checkout, output] = process.argv.slice(2).map(value => resolve(value));
await mkdir(output);
Object.assign(process.env, { RERUN_DATA_DIR: join(output, 'data'), RERUN_HUB_BASE_URL: '',
    RERUN_API_KEY: '', RERUN_REMOTE_COMPUTERS: 'off', RERUN_DESKTOP: 'off' });
const load = file => import(pathToFileURL(join(checkout, 'apps/engine/src', file)).href);
const { createServer: engine } = await load('http/server.ts');
const { migrate } = await load('db/migrate.ts');
const { workspaceDir } = await load('config/paths.ts');
const { getRun } = await load('db/repos/runs.ts');
await migrate();
const app = engine();
const event = value => `data: ${JSON.stringify(value)}\n\n`;
const usage = { prompt_tokens: 10, completion_tokens: 5, total_tokens: 15 };
const trace = [];
let workspace;
let request = 0;

function readable(message) {
    if (typeof message?.content === 'string') return message.content;
    return message?.content?.map(part => part.text ?? '').join('') ?? '';
}

function call(name, args) {
    return { call: { name, args } };
}

async function response(body) {
    const user = body.messages.filter(m => m.role === 'user').map(readable).join(' ');
    const last = body.messages.at(-1);
    const tools = (body.tools ?? []).map(t => t.function.name);
    const collision = user.match(/WORKER-(AB|BA)-([AB])/);
    if (collision) {
        const [, order, label] = collision;
        if (last.role === 'tool') return { text: `WROTE-${order}-${label}` };
        assert(tools.includes('fs_write'));
        const filename = `shared-${order}.txt`;
        if (label === order[1]) {
            for (let i = 0; i < 250; i++) {
                if ((await readFile(join(workspace, filename), 'utf8').catch(() => '')).trim() === order[0]) break;
                if (i === 249) throw Error('First file write did not arrive');
                await delay(12);
            }
        }
        return call('fs_write', { path: filename, content: label });
    }
    if (user.includes('CHILD-LATE-ERROR')) return { text: 'PARTIAL-BEFORE-FAILURE', lateError: true };
    if (user.includes('CHILD-EMPTY-ERROR')) return { lateError: true };
    if (last.role === 'tool') {
        const summary = readable(last);
        trace.push({ kind: 'parent_tool_result', label: user.trim(), summary });
        return { text: 'PARENT-SAW-RESULT' };
    }
    if (!tools.includes('delegate_tasks')) return { text: 'Fixture' };
    if (user.includes('PARENT-LATE')) return call('delegate_tasks', { tasks: [{ title: 'Late', task: 'CHILD-LATE-ERROR' }] });
    if (user.includes('PARENT-EMPTY')) return call('delegate_tasks', { tasks: [{ title: 'Empty', task: 'CHILD-EMPTY-ERROR' }] });
    const order = user.match(/PARENT-(AB|BA)/)?.[1];
    assert(order, user);
    return call('delegate_tasks', { tasks: [...'AB'].map(label => ({ title: label, task: `WORKER-${order}-${label}` })) });
}

const provider = createServer((req, res) => {
    let incoming = '';
    req.on('data', bytes => { incoming += bytes; });
    req.on('end', async () => {
        if (req.method === 'GET') {
            res.writeHead(200, { 'content-type': 'application/json' });
            res.end(JSON.stringify({ object: 'list', data: [{ id: 'scripted', object: 'model' }] }));
            return;
        }
        const id = ++request;
        try {
            const body = JSON.parse(incoming);
            const answer = await response(body);
            const chunk = (delta, reason = null, counters = undefined) => event({ id: `fixture-${id}`,
                object: 'chat.completion.chunk', created: 0, model: 'scripted', choices: [{ index: 0, delta, finish_reason: reason }],
                ...(counters ? { usage: counters } : {}) });
            if (!body.stream) {
                res.writeHead(200, { 'content-type': 'application/json' });
                res.end(JSON.stringify({ id: `fixture-${id}`, object: 'chat.completion', created: 0, model: 'scripted', usage,
                    choices: [{ index: 0, finish_reason: 'stop', message: { role: 'assistant', content: answer.text ?? 'Fixture' } }] }));
                return;
            }
            res.writeHead(200, { 'content-type': 'text/event-stream', 'cache-control': 'no-cache' });
            res.write(chunk({ role: 'assistant', content: '' }));
            if (answer.text) res.write(chunk({ content: answer.text }));
            if (answer.lateError) {
                trace.push({ kind: 'provider_stream_error', id, after_text: Boolean(answer.text) });
                res.write(event({ error: { message: 'Streaming response failed: [500] fixture late error', type: 'server_error' } }));
                res.end('data: [DONE]\n\n');
                return;
            }
            if (answer.call) res.write(chunk({ tool_calls: [{ index: 0, id: `call_${id}`, type: 'function',
                function: { name: answer.call.name, arguments: JSON.stringify(answer.call.args) } }] }));
            res.end(chunk({}, answer.call ? 'tool_calls' : 'stop', usage) + 'data: [DONE]\n\n');
        } catch (error) {
            trace.push({ kind: 'harness_error', id, reason: String(error) });
            res.writeHead(500);
            res.end();
        }
    });
});
await new Promise(resolve => provider.listen(0, '127.0.0.1', resolve));

function send(path, body) {
    return app.request(path, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) });
}

try {
    const conn = await send('/connections', { name: 'Isolated loopback', provider: 'custom', models: ['scripted'],
        baseUrl: `http://127.0.0.1:${provider.address().port}/v1` });
    assert.equal(conn.status, 201);
    const { id: connectionId } = await conn.json();
    const res = await send('/agents', { config: { name: 'Isolated synthetic worker', connectionId, provider: 'custom',
        model: 'scripted', tools: { delegate: true } } });
    assert.equal(res.status, 201);
    const { id: parent } = await res.json();
    workspace = workspaceDir(parent);
    await mkdir(workspace, { recursive: true });
    const results = {};
    for (const name of ['AB', 'BA', 'EMPTY', 'LATE']) {
        const turn = await send(`/agents/${parent}/chat`, { message: `PARENT-${name}` });
        assert.equal(turn.status, 200);
        const runId = turn.headers.get('x-run-id');
        const stream = (await turn.text()).split('\n').filter(line => line.startsWith('data: {')).map(line => JSON.parse(line.slice(6)));
        const progress = stream.filter(row => row.type === 'data-delegate').map(row => row.data.tasks.map(task => ({ title: task.title, status: task.status, failures: task.failures })));
        const file = name.length === 2 ? await readFile(join(workspace, `shared-${name}.txt`), 'utf8') : undefined;
        if (file !== undefined) assert.equal(file.trim(), name[1]);
        const row = await getRun(parent, runId);
        results[name] = { runId, run: row, finalChildProgress: progress.at(-1), file: file?.trim(),
            finishedAnswer: stream.some(row => JSON.stringify(row).includes('PARENT-SAW-RESULT')) };
        console.log(name, results[name].finalChildProgress, results[name].file ?? '');
    }
    await writeFile(join(output, 'results.json'), JSON.stringify({ results, trace }, null, 2) + '\n');
} finally {
    provider.closeAllConnections();
    await new Promise(resolve => provider.close(resolve));
}
// The engine owns long-lived timers beyond the lifetime of this executable probe.
process.exit(0);
