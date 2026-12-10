using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Text;
class FixtureCodex {
    static int Main(string[] args) {
        var prepared = new List<string>();
        bool interactive = !args.Contains("--version") && !args.Contains("-V") &&
            !args.Contains("--help") && !args.Contains("app-server") &&
            !args.Contains("exec") && !args.Contains("login") && !args.Contains("features");
        if (interactive) {
            prepared.Add("--no-daemon");
            prepared.Add("--no-alt-screen");
            prepared.Add("--disable"); prepared.Add("hooks");
            prepared.Add("--disable"); prepared.Add("plugins");
        }
        prepared.AddRange(args);
        var launch = new ProcessStartInfo(@"C:\Users\Doruk\AppData\Local\Temp\or-ret-9458cc\official-cli\package\vendor\x86_64-pc-windows-msvc\bin\codex.exe", String.Join(" ", prepared.Select(Quote)));
        launch.UseShellExecute = false;
        using (var child = Process.Start(launch)) { child.WaitForExit(); return child.ExitCode; }
    }
    static string Quote(string value) {
        var result = new StringBuilder("\"");
        int slashes = 0;
        foreach (char ch in value) {
            if (ch == '\\') { slashes++; continue; }
            result.Append('\\', ch == '"' ? slashes * 2 + 1 : slashes);
            result.Append(ch);
            slashes = 0;
        }
        result.Append('\\', slashes * 2);
        return result.Append('"').ToString();
    }
}

