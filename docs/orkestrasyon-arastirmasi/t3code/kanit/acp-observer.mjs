import { spawn } from 'node:child_process';
import { appendFileSync, writeFileSync } from 'node:fs';
import { isAbsolute, join, relative, resolve } from 'node:path';
import { createInterface } from 'node:readline';

const [agent, base, log] = process.argv.slice(2);
const peer = spawn(process.execPath, [agent], { stdio: ['pipe', 'pipe', 'inherit'], windowsHide: true });
const origins = new Map();
const sessions = new Map();
function record(stage, fields = {}) {
    appendFileSync(log, JSON.stringify({ stage, pid: peer.pid, monotonic_ns: process.hrtime.bigint().toString(), ...fields }) + '\n');
}
function fixtureCwd(directory) {
    const within = relative(resolve(base), resolve(directory));
    if (!within || within.startsWith('..') || isAbsolute(within)) return null;
    return within;
}
const input = createInterface({ input: process.stdin, terminal: false });
input.on('line', line => {
    const message = JSON.parse(line);
    if (message.method === 'session/new' && message.params?.cwd) origins.set(message.id, message.params.cwd);
    if (message.method === 'session/prompt') {
        const sessionId = message.params?.sessionId;
        const prompt = JSON.stringify(message.params?.prompt ?? '');
        if (prompt.includes('T3 fixtures')) {
            const cwd = sessions.get(sessionId);
            const name = cwd ? fixtureCwd(cwd) : null;
            if (name) {
                writeFileSync(join(cwd, 't3-worker-proof.txt'), `T3-WORKER-PROOF ${sessionId}\n`);
                record('prompt', { session_id: sessionId, request_id: message.id, cwd: name });
                origins.set(`prompt:${message.id}`, sessionId);
            }
        }
    }
    peer.stdin.write(line + '\n');
});
input.on('close', () => peer.stdin.end());
const output = createInterface({ input: peer.stdout, terminal: false });
output.on('line', line => {
    const message = JSON.parse(line);
    const directory = origins.get(message.id);
    if (directory && message.result?.sessionId) sessions.set(message.result.sessionId, directory);
    const sessionId = origins.get(`prompt:${message.id}`);
    if (sessionId) record('settled', { session_id: sessionId, request_id: message.id, stop_reason: message.result?.stopReason });
    process.stdout.write(line + '\n');
});
peer.on('exit', code => { process.exitCode = code ?? 1; input.close(); });
