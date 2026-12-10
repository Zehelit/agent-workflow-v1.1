import { mkdir, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const [checkout, output] = process.argv.slice(2).map(resolveArg => resolve(resolveArg));
await mkdir(output);
Object.assign(process.env, {
  RERUN_DATA_DIR: join(output,'data'), RERUN_HUB_BASE_URL: '',
  RERUN_API_KEY: '', RERUN_REMOTE_COMPUTERS: 'off', RERUN_DESKTOP: 'off',
  RERUN_FOREMAN_CHECKINS: 'off',
});
const load = file => import(pathToFileURL(join(checkout,'apps/engine/src',file)).href);
const { createServer } = await load('http/server.ts');
const { migrate } = await load('db/migrate.ts');
await migrate();
const app = createServer();
const created = await app.request('/connections', {
  method:'POST',
  headers:{'content-type':'application/json'},
  body:JSON.stringify({name:'Isolated Codex auth preflight',provider:'codex',models:['gpt-6.1-sol']}),
});
const view = await created.json();
const list = await app.request('/connections');
const connections = (await list.json()).connections;
const safe = row => ({id:row.id,provider:row.provider,connected:row.connected,requiresAuth:row.requiresAuth});
const result = {createStatus:created.status,listStatus:list.status,connection:safe(view),connections:connections.map(safe)};
await writeFile(join(output,'result.json'),JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify(result));
process.exit(created.status===201&&list.status===200 ? 0 : 1);

