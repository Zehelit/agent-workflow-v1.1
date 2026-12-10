import { basename, dirname, resolve as resolvePath } from "node:path";
import { setTimeout as pause } from "node:timers/promises";

vi.mock("node:fs/promises", async (loadActual) => {
    const actual = await loadActual<typeof import("node:fs/promises")>();
    return {
        ...actual,
        async rm(path: Parameters<typeof actual.rm>[0], options: Parameters<typeof actual.rm>[1]) {
            const dataDir = process.env.RERUN_DATA_DIR;
            if (!dataDir || typeof path !== "string" || !options?.recursive
                || dirname(resolvePath(path)) !== resolvePath(dataDir, "agents")) {
                return actual.rm(path, options);
            }
            try {
                await actual.rm(path, options);
                console.info(JSON.stringify({ child: basename(path), initial: "ok" }));
            } catch (error) {
                const code = (error as NodeJS.ErrnoException).code;
                console.info(JSON.stringify({ child: basename(path), initial: code, gcAvailable: typeof globalThis.gc === "function" }));
                if (code !== "EBUSY") throw error;
                const collect = globalThis.gc;
                if (typeof collect !== "function") throw new Error("Use Node --expose-gc");
                collect();
                await pause(25);
                collect();
                await actual.rm(path, options);
                console.info(JSON.stringify({ child: basename(path), initial: code, afterGc: "ok" }));
            }
        },
    };
});
