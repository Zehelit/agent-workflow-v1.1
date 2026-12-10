import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdtemp, mkdir, writeFile, access } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const { validateCompletionEvidence } = await import(pathToFileURL(join(process.argv[2], 'dist/team/completion-evidence.js')).href);
const repo = await mkdtemp(join(tmpdir(), 'omx-evidence-audit-'));
const git = (args) => execFileSync('git', args, { cwd: repo, encoding: 'utf8' }).trim();
git(['init', '-q']);
await writeFile(join(repo, '.gitignore'), '.omx/\n');
await writeFile(join(repo, 'answer.txt'), 'incorrect fixture answer\n');
git(['add', '.']);
git(['-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.test', '-c', 'commit.gpgsign=false', 'commit', '-qm', 'fixture']);
await mkdir(join(repo, '.omx', 'evidence'), { recursive: true });
const task = { id: '1', claim: { token: 'fixture-token', claimed_at: new Date().toISOString() } };
const head = git(['rev-parse', 'HEAD']);
await writeFile(join(repo, '.omx', 'evidence', 'receipt.json'), JSON.stringify({
  teamName: 'fixture', taskId: '1', claimTokenSha256: createHash('sha256').update(task.claim.token).digest('hex'),
  verifiedHead: head, summary: 'Synthetic receipt with no executed test',
  verification: [{ command: 'fixture-check-that-does-not-exist', result: 'passed', output: 'scripted PASS' }], unverified: [],
}));
const returned = await validateCompletionEvidence(repo, 'fixture', task,
  'Verification:\n- PASS: fixture-check-that-does-not-exist\nEVIDENCE_RECORDED: .omx/evidence/receipt.json');
assert.equal(returned, head);
await assert.rejects(access(join(repo, 'fixture-check-that-does-not-exist')));
console.log(JSON.stringify({ valid_receipt_returned_committed_head: returned === head, command_fixture_absent: true,
  task_answer_is_intentionally_incorrect: true, tested_layer: 'compiled receipt validation' }));
