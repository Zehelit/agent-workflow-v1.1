import { createRequire } from "node:module";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
const [engine, binary, home, work, mode] = process.argv.slice(2);
const local = createRequire(join(engine,"package.json"));
const { createCodexAppServer, createSdkMcpServer, tool } = await import(pathToFileURL(local.resolve("ai-sdk-provider-codex-cli")).href);
const { generateText, streamText } = await import(pathToFileURL(local.resolve("ai")).href);
const { z } = await import(pathToFileURL(local.resolve("zod")).href);
const bridge = mode === "with-bridge" || mode === "stream-with-bridge" ? {
  rmcpClient: true, mcpServers: {rerun:createSdkMcpServer({name:"rerun",tools:[
    tool({name:"fixture_delegate_tasks",description:"Synthetic local tool",parameters:z.object({}),execute:async()=>({value:2})}),
  ]})},
} : {};
const provider = createCodexAppServer({ defaultSettings: {
  codexPath: binary, cwd: work, env: {CODEX_HOME: home, RERUN_LOOPBACK_KEY: "fixture"},
  approvalPolicy:"never",sandboxPolicy:"read-only",threadMode:"persistent",
  configOverrides: {"features.plugins":false,"features.hooks":false},
  ...bridge,
}});
try {
  const providerOptions = mode === "explicit-high" ? {"codex-app-server": {effort:"high"}} : undefined;
  const options={model:provider.languageModel("gpt-6.2-sol"),prompt:"Return the fixture answer.",providerOptions};
  if (mode.startsWith("stream-")) {
    const generated = streamText(options);
    console.log(JSON.stringify({ text:await generated.text }));
  } else {
    const generated = await generateText(options);
    console.log(JSON.stringify({ text:generated.text }));
  }
} finally {
  await provider.close();
}
