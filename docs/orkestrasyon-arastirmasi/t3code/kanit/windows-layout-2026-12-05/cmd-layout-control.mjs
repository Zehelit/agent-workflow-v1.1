import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

if (process.platform !== "win32") throw new Error("Run this diagnostic on Windows.");

const out = resolve(process.argv[2]);
const root = mkdtempSync(join(tmpdir(), "t3-layout-quote-control-"));
const cmd = join(process.env.SystemRoot, "System32", "cmd.exe");

const cases = [
  { name: "quoted-default", spaces: true, quote: true, verbatim: false },
  { name: "quoted-verbatim", spaces: true, quote: true, verbatim: true },
  { name: "plain-default", spaces: false, quote: false, verbatim: false },
];

const observations = cases.map(({ name, spaces, quote, verbatim }) => {
  const cwd = join(root, spaces ? name + " with space" : name);
  mkdirSync(cwd);
  const marker = join(cwd, "ran");
  const quoted = quote ? '"' + marker + '"' : marker;
  const shellText = "echo create>>" + quoted + " && echo marker";
  const lastArg = verbatim ? '"' + shellText + '"' : shellText;
  const result = spawnSync(cmd, ["/d", "/s", "/c", lastArg], {
    cwd,
    encoding: "utf8",
    windowsVerbatimArguments: verbatim,
    timeout: 10000,
  });
  return {
    name,
    args: ["/d", "/s", "/c", lastArg],
    exit: result.status,
    stdout: result.stdout,
    stderr: result.stderr,
    error: result.error?.message,
    marker: existsSync(marker) ? readFileSync(marker, "utf8") : null,
  };
});

writeFileSync(out, JSON.stringify({ node: process.version, root, observations }, null, 2) + "\n");
console.log(JSON.stringify(observations));
