import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { mkdir, readdir, readFile, realpath, writeFile } from "node:fs/promises";
import { registerHooks } from "node:module";
import { isAbsolute, join, relative, sep } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const [checkout, data, binary, evidence] = process.argv.slice(2);
registerHooks({ resolve(specifier, context, next) {
  if (specifier.startsWith(".") && context.parentURL?.startsWith("file:")) {
    const candidate = new URL(specifier.replace(/\.js$/, "") + ".ts", context.parentURL);
    if (fileURLToPath(candidate).startsWith(checkout) && existsSync(candidate)) return next(candidate.href, context);
  }
  return next(specifier, context);
}});
Object.assign(process.env, {
  RERUN_DATA_DIR: data, RERUN_CODEX_PATH: binary, RERUN_API_KEY: "", RERUN_HUB_BASE_URL: "",
  RERUN_DESKTOP: "off", RERUN_REMOTE_COMPUTERS: "off", RERUN_FOREMAN_CHECKINS: "off",
});
const load = (file) => import(pathToFileURL(join(checkout, "apps", "engine", "src", file)).href);
const { migrate } = await load("db/migrate.ts");
await migrate();
const { createServer } = await load("http/server.ts");
const { getRun } = await load("db/repos/runs.ts");
const { codexHomeDir } = await load("config/paths.ts");
const app = createServer();
const auth = JSON.parse(await readFile(join(evidence, "auth-result.json"), "utf8"));
assert.equal(auth.connected, true);
const connections = (await (await app.request("/connections")).json()).connections;
assert(connections.some((c) => c.id === auth.connectionId && c.connected));
const post = (path, body) => app.request(path, {
  method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
});
const model = "gpt-6.2-sol";
const effort = "xhigh";
// Rerun accepts low, medium and high. Null delegates effort to the isolated Codex connection.
const codexHome = codexHomeDir(auth.connectionId);
await mkdir(codexHome, { recursive: true });
const connectionPath = relative(await realpath(data), await realpath(codexHome));
assert(connectionPath && connectionPath !== ".." && !isAbsolute(connectionPath) && !connectionPath.startsWith(".." + sep),
  "Only the benchmark's own Codex connection can be configured");
const codexConfig = join(codexHome, "config.toml");
const configText = await readFile(codexConfig, "utf8").catch((error) => {
  if (error.code === "ENOENT") return "";
  throw error;
});
const existingEffort = configText.match(/^model_reasoning_effort\s*=.*$/m)?.[0];
const expectedEffort = 'model_reasoning_effort = "xhigh"';
if (existingEffort) assert.equal(existingEffort, expectedEffort, "Unexpected test connection effort");
else await writeFile(codexConfig, expectedEffort + "\n" + configText, "utf8");
const startAt = Date.now();
const withWindowsEnv = process.argv.includes("--windows-env-control");
if (withWindowsEnv) assert.equal(auth.source, "fixture local only");
const onlyWindowsEnv = process.argv.find((argument) => argument.startsWith("--windows-env-only="))?.split("=")[1]?.split(",");
const windowsEnvNames = withWindowsEnv ? [
  "SystemRoot", "WINDIR", "ComSpec", "TEMP", "TMP", "LOCALAPPDATA", "APPDATA", "USERPROFILE",
].filter((name) => !onlyWindowsEnv || onlyWindowsEnv.includes(name))
  : process.platform === "win32" && auth.source !== "fixture local only" ? ["SystemRoot"] : [];
const windowsEnv = Object.fromEntries(windowsEnvNames.flatMap((name) => {
  const value = process.env[name];
  return value ? [[name, value]] : [];
}));
const created = await post("/agents", { config: {
  name: "Native arithmetic fixture", connectionId: auth.connectionId, provider: "codex",
  model, effort: null,
  tools: { delegate: true, shell: false, web: false, brain: false, mcp: false, hub: false, notify: false,
           trigger: false, schedule: false, paidData: false, callAgent: false, cards: false, askUser: false },
}, keys: windowsEnv });
assert.equal(created.status, 201, "Agent creation failed");
const { id: parent } = await created.json();
const prompt = "RRN-AUDIT-PARENT. Use delegate_tasks exactly once, with two tasks at the same time. Give each child only its assigned goal and no context. Use title Validation for the first task and tell it: RRN-CHILD-VALIDATION. Count positive values of [-2,0,4,7]. Return only the integer. Use title Pricing for the other and tell it: RRN-CHILD-PRICING. Compute 4*4+7*7. Return only the integer. Use no other tools or files. Once your two workers finish, return only a JSON object with the keys validation, pricing and total. Total is the sum.";
const turn = await post("/agents/" + parent + "/chat", { message: prompt });
assert.equal(turn.status, 200, "Chat did not start");
const runId = turn.headers.get("x-run-id");
console.log("Rerun native parent opened:", runId);
const raw = await turn.text();
const events = raw.split("\n").filter((line) => line.startsWith("data: {")).map((line) => JSON.parse(line.slice(6)));
const delegateFrames = events.filter((event) => event.type === "data-delegate").map((event) =>
  event.data.tasks.map(({ id, title, status, startedAt, finishedAt, failures }) => ({ id, title, status, startedAt, finishedAt, failures })));
const parentAnswer = events.filter((event) => event.type === "text-delta").map((event) => event.delta).join("").trim();
let accepted = false;
try {
  const value = JSON.parse(parentAnswer);
  accepted = value.validation === 2 && value.pricing === 65 && value.total === 67;
} catch {}
const run = await getRun(parent, runId);
const native = [];
const sessionRoot = join(codexHomeDir(auth.connectionId), "sessions");
async function inspect(directory) {
  let all;
  try { all = await readdir(directory, { withFileTypes: true }); }
  catch (error) { if (error.code === "ENOENT") return; throw error; }
  for (const entry of all) {
    const file = join(directory, entry.name);
    if (entry.isDirectory()) { await inspect(file); continue; }
    if (!entry.isFile() || !entry.name.startsWith("rollout-") || !entry.name.endsWith(".jsonl")) continue;
    const contents = await readFile(file, "utf8");
    const events = contents.trim().split("\n").map((line) => {
      try { return JSON.parse(line); } catch { return null; }
    }).filter(Boolean);
    const meta = events.find((event) => event.type === "session_meta")?.payload;
    if (!meta || Date.parse(meta.timestamp) < startAt - 1000) continue;
    const userMessages = events.filter((event) => (event.type === "event_msg" && event.payload.type === "user_message") ||
      (event.type === "response_item" && event.payload.type === "message" && event.payload.role === "user"));
    const user = JSON.stringify(userMessages.map((event) => event.payload));
    const markers = ["RRN-AUDIT-PARENT", "RRN-CHILD-VALIDATION", "RRN-CHILD-PRICING"];
    const marker = markers.find((candidate) => user.includes(candidate));
    const role = marker ? ({ "RRN-AUDIT-PARENT": "parent", "RRN-CHILD-VALIDATION": "validation", "RRN-CHILD-PRICING": "pricing" })[marker] : null;
    const contexts = events.filter((event) => event.type === "turn_context").map(({ timestamp, payload: p }) =>
      ({ timestamp, turnId: p.turn_id, model: p.model, effort: p.effort }));
    const usage = events.filter((event) => event.type === "token_usage_record").map(({ timestamp, payload: p }) =>
      ({ timestamp, responseId: p.response_id, threadId: p.thread_id, usage: p.usage }));
    const terminal = events.filter((event) => event.type === "event_msg" && ["task_started","task_complete","turn_aborted"].includes(event.payload.type))
      .map(({ timestamp, payload: p }) => ({ timestamp, type: p.type, turnId: p.turn_id }));
    if (contexts.length || usage.length) native.push({ role, threadId: meta.id, contexts, usage, terminal });
  }
}
await inspect(sessionRoot);
const report = {
  parentAnswer, accepted, delegateFrames, native, runId, effortOrigin: "isolated Codex connection config",
  windowsEnvKeys: Object.keys(windowsEnv),
  parentRun: run && {
    status: run.status, provider: run.provider, model: run.model,
    inputTokens: run.inputTokens, outputTokens: run.outputTokens, cachedInputTokens: run.cachedInputTokens,
    reasoningTokens: run.reasoningTokens, totalTokens: run.totalTokens,
  },
  streamErrors: events.filter((event) => event.type === "error").map((event) => event.errorText),
};
await writeFile(join(evidence, "live-result.json"), JSON.stringify(report, null, 2) + "\n", "utf8");
const children = delegateFrames.at(-1) ?? [];
const nativeRoles = native.filter((item) => item.role && item.contexts.some((v) => v.model === model && v.effort === effort));
console.log(JSON.stringify({ accepted, status: run?.status, childStates: children.map((v) => v.status), nativeRoles: nativeRoles.map((item) => item.role) }));
const roles = new Set(nativeRoles.map(({ role }) => role));
const nativeAccepted = nativeRoles.length === 3 && ["parent", "pricing", "validation"].every((role) => roles.has(role));
process.exit(accepted && nativeAccepted && run?.status === "done" && children.length === 2 && children.every((item) => item.status === "done") ? 0 : 1);
