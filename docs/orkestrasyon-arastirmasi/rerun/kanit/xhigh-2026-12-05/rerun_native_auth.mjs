import { existsSync } from "node:fs";
import { registerHooks } from "node:module";
import { fileURLToPath, pathToFileURL } from "node:url";
import { join } from "node:path";
const checkout = process.argv[2];
const ui = join(checkout, "apps", "ui");
registerHooks({ resolve(specifier, context, next) {
  if (specifier.startsWith("@/")) return next(pathToFileURL(join(ui, specifier.slice(2) + ".ts")).href, context);
  if (specifier.startsWith(".") && context.parentURL?.startsWith("file:")) {
    const candidate = new URL(specifier.replace(/\.js$/, "") + ".ts", context.parentURL);
    if (fileURLToPath(candidate).startsWith(checkout) && existsSync(candidate)) return next(candidate.href, context);
  }
  if (specifier.endsWith(".json") && context.parentURL?.includes("/packages/i18n/")) {
    const importAttributes = { type: "json" };
    return { ...next(specifier, { ...context, importAttributes }), importAttributes };
  }
  return next(specifier, context);
}});
const mod = await import(pathToFileURL(join(ui, "lib", "engine", "codex-oauth.ts")).href);
const data = process.argv[3], binary = process.argv[4], output = process.argv[5];
const { createServer: web } = await import("node:http");
const { writeFile } = await import("node:fs/promises");
const { setTimeout: pause } = await import("node:timers/promises");

Object.assign(process.env, {
  RERUN_DATA_DIR: data,
  RERUN_API_KEY: "",
  RERUN_HUB_BASE_URL: "",
  RERUN_DESKTOP: "off",
  RERUN_REMOTE_COMPUTERS: "off",
  RERUN_FOREMAN_CHECKINS: "off",
  RERUN_CODEX_PATH: binary,
});
function report(name, record) {
  return writeFile(join(output, name), JSON.stringify(record, null, 2) + "\n", "utf8");
}
const load = (file) => import(pathToFileURL(join(checkout, "apps", "engine", "src", file)).href);
const { migrate } = await load("db/migrate.ts");
await migrate();
const { createServer } = await load("http/server.ts");
const app = createServer();
const preflight = await app.request("/connections");
if (preflight.status !== 200) throw new Error("Rerun connection API failed preflight");
if (process.argv.includes("--preflight-only")) {
  console.log("Rerun connection API preflight passed");
  process.exit(0);
}
const challenge = await mod.startCodexDeviceAuth().catch(async (error) => {
  await report("auth-result.json", { connected: false, code: error.code || error.name });
  console.error("Rerun device sign-in could not start:", error.code || error.name);
  process.exit(1);
});
const verify = new URL(challenge.verificationUrl);
if (verify.protocol !== "https:" || !["auth.openai.com", "openai.com"].includes(verify.hostname))
  throw new Error("Unexpected authorization host");
const escape = (text) => String(text).replace(/[&<>"']/g, (c) => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" })[c]);
let done = false;
const page = web((req, res) => {
  if (req.method !== "GET" || req.url !== "/rerun-sign-in") {
    res.writeHead(404).end();
    return;
  }
  res.writeHead(200, {
    "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'",
  });
  res.end("<!doctype html><html lang='tr'><title>Rerun cihaz girişi</title>" +
    "<style>body{font:20px system-ui;max-width:46rem;margin:5rem auto;padding:1rem}code{font-size:2rem}a{display:block;margin-top:1rem}</style>" +
    "<h1>Rerun cihaz girişi</h1>" +
    (done ? "<p>Yetkilendirme alındı.</p>" :
      "<p>Aşağıdaki tek kullanımlık kodu resmi OpenAI sayfasında gir ve Rerun test bağlantısını onayla.</p><code>" +
      escape(challenge.userCode) + "</code><a target='_blank' rel='noopener noreferrer' href='" +
      escape(verify.href) + "'>OpenAI yetkilendirme sayfasını aç</a>") + "</html>");
});
await new Promise((ok, reject) => {
  page.once("error", reject);
  page.listen(0, "127.0.0.1", ok);
});
console.log("Rerun login panel: http://127.0.0.1:" + page.address().port + "/rerun-sign-in");
try {
  const deadline = Math.min(challenge.expiresAt, Date.now() + 600000);
  let tokens;
  while (!tokens && Date.now() < deadline) {
    await pause(Math.max(1000, challenge.pollIntervalMs));
    tokens = await mod.pollCodexDeviceAuth(challenge.deviceAuthId, challenge.userCode);
  }
  if (!tokens) {
    await report("auth-result.json", { connected: false, code: "authorization_expired" });
    console.error("Rerun authorization expired");
    process.exitCode = 2;
  } else {
    done = true;
    const response = await app.request("/connections", {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ name: "Native delegate benchmark", provider: "codex", models: ["gpt-6.2-sol"], keys: mod.codexKeysFrom(tokens) }),
    });
    tokens = undefined;
    const result = await response.json();
    const receipt = { status: response.status, connectionId: result.id, provider: result.provider, connected: result.connected === true, model: "gpt-6.2-sol" };
    await report("auth-result.json", receipt);
    console.log(JSON.stringify(receipt));
    if (response.status !== 201 || !receipt.connected) process.exitCode = 3;
  }
} finally {
  await new Promise((resolve) => page.close(resolve));
}
