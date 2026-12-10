import { spawn, spawnSync } from 'node:child_process';
import { writeFileSync } from 'node:fs';
import { createInterface } from 'node:readline';
import { setTimeout as delay } from 'node:timers/promises';

const [output] = process.argv.slice(2);
const pane = process.env.HERDR_PANE_ID;
const herdr = process.env.HERDR_BIN_PATH;
let seq = Date.now();
function report(state) {
    const operation = spawnSync(herdr, ['pane', 'report-agent', pane, '--source', 'fixture-native',
        '--agent', 'codex', '--state', state, '--seq', String(++seq)], { encoding: 'utf8', windowsHide: true });
    if (operation.status) console.log('FIXTURE-REPORT-FAIL ' + operation.stderr);
}
function write(path, value) {
    writeFileSync(path, JSON.stringify(value));
}
report('idle');
write(output, { pid: process.pid, pane, cwd: process.cwd() });
console.log('FIXTURE-REPORTER-READY');
const lines = createInterface({ input: process.stdin, terminal: false });
for await (const line of lines) {
    const command = line.match(/HDR-[A-Z]+/)?.[0];
    if (command === 'HDR-START') {
        report('working');
        await delay(900);
        console.log('FIXTURE-ANSWER-1648');
        report('idle');
    } else if (command === 'HDR-BACKGROUND') {
        report('working');
        const child = spawn(process.execPath, ['-e', 'setTimeout(() => {}, 9000)'], { stdio: 'ignore', windowsHide: true });
        write(output.replace(/\.json$/, '.background.json'), { pid: child.pid });
        await delay(350);
        report('idle');
    } else if (command === 'HDR-BLOCK') {
        report('working');
        await delay(450);
        report('blocked');
    }
}
