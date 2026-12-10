import { existsSync } from "node:fs";
import { mkdir, writeFile } from "node:fs/promises";
import { registerHooks } from "node:module";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const [source, data, evidence, portRaw] = process.argv.slice(2);
const port = Number(portRaw);
if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error("Expected a local test port");
Object.assign(process.env, {
  RERUN_DATA_DIR:data,RERUN_API_KEY:"",RERUN_HUB_BASE_URL:"",RERUN_DESKTOP:"off",
  RERUN_REMOTE_COMPUTERS:"off",RERUN_FOREMAN_CHECKINS:"off",
});
registerHooks({resolve(specifier,context,next) {
  if (specifier.startsWith(".") && context.parentURL?.startsWith("file:")) {
    const candidate = new URL(specifier.replace(/\.js$/,"")+".ts",context.parentURL);
    if (fileURLToPath(candidate).startsWith(source) && existsSync(candidate)) return next(candidate.href,context);
  }
  return next(specifier,context);
}});
const load=(file)=>import(pathToFileURL(join(source,"apps","engine","src",file)).href);
const { migrate }=await load("db/migrate.ts");
await migrate();
const { createConnection }=await load("connections/store.ts");
const { codexHomeDir }=await load("config/paths.ts");
const { id }=await createConnection({
  name:"Programmed localhost test",provider:"codex",models:["gpt-6.2-sol"],
  keys:{CODEX_OAUTH_TOKEN:"local-fixture-not-a-credential",CODEX_OAUTH_EXPIRES_AT:String(Date.now()+3600000)},
});
const home=codexHomeDir(id);
await mkdir(home,{recursive:true});
await writeFile(join(home,"config.toml"),
  'model_provider = "fixture"\ncheck_for_update_on_startup = false\n' +
  '[features]\nplugins = false\nhooks = false\ncode_mode = false\n' +
  '[model_providers.fixture]\nname = "Loopback fixture"\nbase_url = "http://127.0.0.1:' + port + '/v1"\n' +
  'wire_api = "responses"\nexperimental_bearer_token = "fixture"\nsupports_websockets = false\nrequest_max_retries = 0\nstream_max_retries = 0\n');
await writeFile(join(evidence,"auth-result.json"),JSON.stringify({connected:true,connectionId:id,provider:"codex",source:"fixture local only"}));
process.exit(0);
