using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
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
        int holder = LaunchHolder(mode == "inherit");
        File.WriteAllText("holder-pid.txt", holder.ToString());
        Console.WriteLine("{\"type\":\"thread.started\",\"thread_id\":\"" + Guid.NewGuid().ToString() + "\"}");
        Console.WriteLine("{\"type\":\"item.completed\",\"item\":{\"type\":\"agent_message\",\"text\":\"2\"}}");
        Console.WriteLine("{\"type\":\"turn.completed\"}");
        Console.Out.Flush();
        Stamp("cli-finished");
        return 0;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct Startup {
        public uint cb;
        public string reserved, desktop, title;
        public uint x, y, xSize, ySize, xChars, yChars, fill, flags;
        public ushort showWindow, reservedSize;
        public IntPtr reservedPointer, stdin, stdout, stderr;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct ProcessInfo {
        public IntPtr process, thread;
        public int pid, tid;
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern bool CreateProcess(
        string application, System.Text.StringBuilder args, IntPtr processSecurity,
        IntPtr threadSecurity, bool inherit, uint flags, IntPtr environment,
        string directory, ref Startup startup, out ProcessInfo info);

    [DllImport("kernel32.dll")]
    static extern IntPtr GetStdHandle(int which);

    [DllImport("kernel32.dll")]
    static extern bool CloseHandle(IntPtr handle);

    static int LaunchHolder(bool inherit) {
        var location = Assembly.GetExecutingAssembly().Location;
        var args = new System.Text.StringBuilder("\"" + location + "\" --hold");
        var startup = new Startup { cb = (uint)Marshal.SizeOf(typeof(Startup)) };
        if (inherit) {
            startup.flags = 0x100;
            startup.stdin = GetStdHandle(-10);
            startup.stdout = GetStdHandle(-11);
            startup.stderr = GetStdHandle(-12);
        }
        ProcessInfo child;
        if (!CreateProcess(location, args, IntPtr.Zero, IntPtr.Zero, inherit, 0x08000000,
                           IntPtr.Zero, null, ref startup, out child))
            throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
        CloseHandle(child.thread);
        CloseHandle(child.process);
        return child.pid;
    }
    private static void Stamp(string name) {
        File.WriteAllText(name + ".txt", DateTime.UtcNow.ToString("o"));
    }
}
