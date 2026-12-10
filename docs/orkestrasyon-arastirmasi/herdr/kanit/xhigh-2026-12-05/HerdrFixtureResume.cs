using System;
using System.Diagnostics;
using System.IO;

internal static class HerdrFixtureResume {
    public static int Main(string[] args) {
        Guid session;
        if (args.Length != 2 || args[0] != "resume" || !Guid.TryParse(args[1], out session))
            return 63;
        string executable = Environment.GetEnvironmentVariable("HERDR_FIXTURE_CODEX_BIN");
        if (!File.Exists(executable)) return 64;
        File.WriteAllText("herdr-fixture-resume.txt", session.ToString());
        var start = new ProcessStartInfo(executable, "resume " + session.ToString() + " --no-daemon --no-alt-screen") {
            UseShellExecute = false
        };
        using (var codex = Process.Start(start)) {
            codex.WaitForExit();
            return codex.ExitCode;
        }
    }
}
