using System;
using System.Diagnostics;
using System.IO;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;

public static class SyntheticCli
{
    static readonly JavaScriptSerializer Json = new JavaScriptSerializer();

    static void Write(object value)
    {
        Console.WriteLine(Json.Serialize(value));
        Console.Out.Flush();
    }

    public static int Main(string[] args)
    {
        string prompt = Console.In.ReadToEnd();
        var match = Regex.Match(prompt, @"^fixture:([A-Za-z0-9_-]+):(hold|quick|fail)\s*$");
        if (!match.Success) return 64;
        string label = match.Groups[1].Value;
        string mode = match.Groups[2].Value;
        int pid = Process.GetCurrentProcess().Id;
        string session = "fixture-" + label;
        string provider = Array.IndexOf(args, "exec") >= 0 ? "codex" : "claude";
        File.WriteAllText("start-" + label + ".json", Json.Serialize(new {
            label = label, pid = pid, utc = DateTime.UtcNow.ToString("o"),
            argv = args, cwd = Environment.CurrentDirectory, provider = provider
        }));
        if (provider == "codex") Write(new { type = "thread.started", thread_id = session });
        if (mode == "hold")
        {
            var clock = Stopwatch.StartNew();
            while (!File.Exists("release-" + label) && clock.Elapsed.TotalSeconds < 90) Thread.Sleep(25);
            if (!File.Exists("release-" + label)) return 65;
        }
        if (mode == "fail") return 66;
        File.WriteAllText("finish-" + label + ".json", Json.Serialize(new {
            label = label, pid = pid, utc = DateTime.UtcNow.ToString("o")
        }));
        if (provider == "codex")
        {
            Write(new { type = "item.completed", item = new { type = "agent_message", text = "fixture-result-" + label } });
            Write(new { type = "turn.completed", usage = new { input_tokens = 11, cached_input_tokens = 3, output_tokens = 7 } });
        }
        else Write(new { type = "result", subtype = "success", is_error = false, session_id = session, result = "fixture-result-" + label });
        return 0;
    }
}
