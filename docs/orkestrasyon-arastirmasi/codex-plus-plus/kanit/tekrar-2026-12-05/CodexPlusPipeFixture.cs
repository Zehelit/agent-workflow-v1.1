using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Threading;

public class Fixture {
    public static int Main(string[] args) {
        if (args.Length == 1 && args[0] == "--version") {
            Console.WriteLine("codex-cli 0.174.0");
            return 0;
        }
        if (args.Length == 1 && args[0] == "--hold") {
            Thread.Sleep(4200);
            Stamp("holder-finished");
            return 0;
        }
        var mode = File.ReadAllText("pipe-mode.txt").Trim();
        var launch = new ProcessStartInfo(Assembly.GetExecutingAssembly().Location, "--hold");
        launch.UseShellExecute = false;
        launch.CreateNoWindow = true;
        launch.RedirectStandardOutput = mode != "inherit";
        launch.RedirectStandardError = mode != "inherit";
        var holder = Process.Start(launch);
        File.WriteAllText("holder-pid.txt", holder.Id.ToString());
        Console.WriteLine("{\"type\":\"thread.started\",\"thread_id\":\"" + Guid.NewGuid().ToString() + "\"}");
        Console.WriteLine("{\"type\":\"item.completed\",\"item\":{\"type\":\"agent_message\",\"text\":\"2\"}}");
        Console.WriteLine("{\"type\":\"turn.completed\"}");
        Console.Out.Flush();
        Stamp("cli-finished");
        return 0;
    }

    private static void Stamp(string name) {
        File.WriteAllText(name + ".txt", DateTime.UtcNow.ToString("o"));
    }
}
