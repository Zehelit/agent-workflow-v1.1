import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, realpathSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { basename, dirname, join, resolve } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath } from "node:url";

function removeFixture(dir, root) {
  const target = realpathSync(dir);
  const expectedRoot = realpathSync(root);
  if (dirname(target) !== expectedRoot) throw new Error("Unexpected fixture directory: " + target);
  try {
    rmSync(target, { recursive: true, force: true });
    return "ok";
  } catch (error) {
    return { code: error.code, file: basename(error.path ?? "") };
  }
}

const [engine, childRoot] = process.argv.slice(2);
if (process.platform !== "win32") throw new Error("Run on Windows");
const requireFromEngine = createRequire(join(resolve(engine), "package.json"));
const { createClient } = requireFromEngine("@libsql/client");
const variants = ["node-sqlite", "libsql-default", "libsql-drain", "libsql-gc", "libsql-unopened"];
if (!childRoot) {
  const root = mkdtempSync(join(realpathSync(tmpdir()), "rerun-libsql-close-"));
  const child = spawnSync(process.execPath, ["--expose-gc", fileURLToPath(import.meta.url), engine, root],
    { encoding: "utf8", timeout: 30000, maxBuffer: 1048576 });
  if (child.status !== 0) throw new Error(child.error?.message ?? child.stderr);
  const output = JSON.parse(child.stdout);
  output.afterExit = output.cases.filter((item) => item.immediate !== "ok" && item.delayed !== "ok")
    .map(({ name }) => {
      const dir = join(root, name);
      return { name, result: existsSync(dir) ? removeFixture(dir, root) : "already-removed" };
    });
  if (dirname(realpathSync(root)) !== realpathSync(tmpdir())) throw new Error("Unexpected temp root");
  if (output.afterExit.every(({ result }) => result === "ok" || result === "already-removed")) rmSync(root, { force: true, recursive: true });
  console.log(JSON.stringify(output, null, 2));
} else {
  const cases = [];
  for (const variant of variants) {
    for (let i = 0; i < 4; i++) {
      const name = variant + "-" + i;
      const dir = join(childRoot, name);
      mkdirSync(dir);
      const file = join(dir, "fixture.db");
      if (variant === "node-sqlite") {
        const db = new DatabaseSync(file);
        db.exec("PRAGMA journal_mode=WAL; CREATE TABLE sample (n INTEGER); INSERT INTO sample VALUES (1);");
        db.prepare("SELECT n FROM sample").get();
        db.close();
      } else {
        let client = createClient({ url: "file:" + file });
        if (variant !== "libsql-unopened") {
          await client.execute("PRAGMA journal_mode=WAL");
          await client.execute("CREATE TABLE sample (n INTEGER)");
          await client.execute("INSERT INTO sample VALUES (1)");
          await client.execute("SELECT n FROM sample");
          if (variant === "libsql-drain") await client.execute("PRAGMA wal_checkpoint(TRUNCATE)");
        }
        client.close();
        client = undefined;
        if (variant === "libsql-gc") {
          global.gc();
          await delay(25);
          global.gc();
        }
      }
      const immediate = removeFixture(dir, childRoot);
      let delayed;
      if (immediate !== "ok") {
        await delay(250);
        delayed = removeFixture(dir, childRoot);
      }
      cases.push({ name, variant, immediate, delayed });
    }
  }
  console.log(JSON.stringify({ node: process.version, platform: process.platform, cases }));
}
