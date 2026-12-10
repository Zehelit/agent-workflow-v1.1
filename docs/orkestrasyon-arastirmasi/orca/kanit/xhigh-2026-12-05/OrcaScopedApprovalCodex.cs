using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;

class OrcaFixtureCodex {
    static int Main(string[] args) {
        const string upstream = @"C:\Users\Doruk\AppData\Local\Temp\or-ret-9458cc\official-cli\package\vendor\x86_64-pc-windows-msvc\bin\codex.exe";
        const string fixtureRepo = @"C:\Users\Doruk\AppData\Local\Temp\or-ret-9458cc\orca-goal-settle\fixture-orca-goal-settle";
        const string checkoutParent = @"C:\Users\Doruk\orca\workspaces\fixture-orca-goal-settle";
        var forwarded = new List<string>();
        bool interactive = !args.Any(arg => new[] { "--help", "-h", "--version", "-V",
            "app-server", "exec", "login", "features", "mcp", "doctor" }.Contains(arg));
        if (interactive) {
            var cwd = Path.GetFullPath(Directory.GetCurrentDirectory());
            if (!cwd.StartsWith(checkoutParent + "\\", StringComparison.OrdinalIgnoreCase) ||
                !File.Exists(Path.Combine(cwd, ".git"))) {
                Console.Error.WriteLine("Fixture launcher refused a directory outside the two Orca worktrees.");
                return 64;
            }
            if (!args.Contains("gpt-6.2-sol") || !args.Contains("model_reasoning_effort=xhigh")) {
                Console.Error.WriteLine("Fixture launcher refused a different model or effort.");
                return 65;
            }
            forwarded.AddRange(new[] {
                "--no-daemon", "--no-alt-screen",
                "--disable", "plugins",
                "--sandbox", "workspace-write",
                "--ask-for-approval", "on-request",
                "-c", "sandbox_workspace_write.network_access=true",
                "-c", "windows.sandbox='unelevated'",
                "-c", "features.prefer_mxc=false",
                "-c", "projects={'" + fixtureRepo.ToLowerInvariant() + "'={trust_level='trusted'},'" +
                    cwd.ToLowerInvariant() + "'={trust_level='trusted'}}",
            });
            forwarded.AddRange(args.Where(a => a != "--no-daemon" && a != "--no-alt-screen" &&
                a != "--dangerously-bypass-approvals-and-sandbox"));
            File.WriteAllText(Path.Combine(cwd, ".fixture-codex-launch"),
                "version=0.174.0\nmodel=gpt-6.2-sol\neffort=xhigh\nlaunched_in=" + cwd + "\n");
        } else {
            forwarded.AddRange(args);
        }
        var psi = new ProcessStartInfo(upstream, String.Join(" ", forwarded.Select(Quote)));
        psi.UseShellExecute = false;
        psi.EnvironmentVariables.Remove("CODEX_WINDOWS_REGISTERED_CORE");
        psi.EnvironmentVariables.Remove("CODEX_WINDOWS_SANDBOX_PACKAGE_FAMILY");
        using (var process = Process.Start(psi)) {
            process.WaitForExit();
            return process.ExitCode;
        }
    }

    static string Quote(string value) {
        var result = new StringBuilder("\"");
        int slashes = 0;
        foreach (char c in value) {
            if (c == '\\') { slashes++; continue; }
            result.Append('\\', c == '"' ? slashes * 2 + 1 : slashes);
            result.Append(c);
            slashes = 0;
        }
        return result.Append('\\', slashes * 2).Append('"').ToString();
    }
}

