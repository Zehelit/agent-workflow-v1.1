import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { mkdtemp, writeFile } from "node:fs/promises";
import { registerHooks } from "node:module";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const [source, output] = process.argv.slice(2);
const fixture = await mkdtemp(join(tmpdir(), "rerun-effort-contract-"));
Object.assign(process.env, {
  RERUN_DATA_DIR: fixture, RERUN_API_KEY: "", RERUN_HUB_BASE_URL: "",
  RERUN_DESKTOP: "off", RERUN_REMOTE_COMPUTERS: "off", RERUN_FOREMAN_CHECKINS: "off",
});
registerHooks({ resolve(specifier, context, next) {
  if (specifier.startsWith(".") && context.parentURL?.startsWith("file:")) {
    const candidate = new URL(specifier.replace(/\.js$/, "") + ".ts", context.parentURL);
    if (fileURLToPath(candidate).startsWith(source) && existsSync(candidate)) return next(candidate.href, context);
  }
  return next(specifier, context);
}});
const load = (file) => import(pathToFileURL(join(source, "apps", "engine", "src", file)).href);
const { migrate } = await load("db/migrate.ts");
await migrate();
const { createServer } = await load("http/server.ts");
const { runEffort, effortProviderOptions } = await load("agents/reasoning.ts");
const { REASONING_EFFORTS } = await import(pathToFileURL(join(source, "packages", "contracts", "src", "reasoning-effort.ts")).href);
const app = createServer();
const model = "gpt-6.2-sol";
const post = (url, body) => app.request(url, { method: "POST", headers: {"content-type":"application/json"}, body:JSON.stringify(body) });
const response = await post("/connections", { name: "Test only", provider: "codex", models: [model] });
assert.equal(response.status, 201);
const connection = await response.json();
assert.equal(connection.connected, false);
const config = { name:"Capability probe", provider:"codex", connectionId:connection.id, model, tools:{delegate:true} };
const rows = [];
for (const effort of ["xhigh", "high", null]) {
  const added = await post("/agents", { config: { ...config, effort } });
  const content=await added.json();
  const result = { effort, status:added.status, persisted:content.config?.effort, error:content.error };
  if (added.status === 201) {
    const effective = runEffort({ config:content.config }, undefined, "codex", model);
    result.mappedProviderOptions = effortProviderOptions("codex", effective) ?? null;
  }
  rows.push(result);
}
assert.deepEqual(REASONING_EFFORTS, ["low","medium","high"]);
assert.equal(rows[0].status, 400);
assert.equal(rows[1].status, 201);
assert.equal(rows[1].persisted, "high");
assert.deepEqual(rows[1].mappedProviderOptions, {"codex-app-server":{"effort":"high"}});
assert.equal(rows[2].status, 201);
assert.equal(rows[2].persisted, null);
assert.equal(rows[2].mappedProviderOptions, null);
await writeFile(output, JSON.stringify({ model, effortOptions:REASONING_EFFORTS, connection: "unconnected test record", providerModelCalls:0, rows },null,2)+"\n");
console.log(JSON.stringify(rows));
process.exit(0);
