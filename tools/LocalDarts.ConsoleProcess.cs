using System;
using System.Diagnostics;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Threading;
using Microsoft.Win32.SafeHandles;

public sealed class LocalDartsConsoleProcess : IDisposable
{
    private delegate bool ConsoleHandler(uint control);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool SetConsoleCtrlHandler(ConsoleHandler handler, bool add);

    private readonly string cancellationName = @"Local\LocalDarts-" + Guid.NewGuid().ToString("N");
    private readonly EventWaitHandle cancellation;
    private readonly ManualResetEventSlim finished = new ManualResetEventSlim();
    private readonly ConsoleHandler handler;
    private readonly object gate = new object();
    private bool disposed;
    private int explicitAbort;
    private long cancelledAt;

    // Leave time for taskkill and for the calling PowerShell script to exit within five seconds.
    private const int ForceTreeAtMs = 4450;
    private const int ExitByMs = 4750;

    private sealed class ProcessExit : WaitHandle
    {
        public ProcessExit(Process process)
        {
            SafeWaitHandle = new SafeWaitHandle(process.Handle, false);
        }
    }

    public LocalDartsConsoleProcess()
    {
        cancellation = new EventWaitHandle(false, EventResetMode.ManualReset, cancellationName);
        handler = Handle;
        if (!SetConsoleCtrlHandler(handler, true))
        {
            int error = Marshal.GetLastWin32Error();
            cancellation.Dispose();
            throw new System.ComponentModel.Win32Exception(error);
        }
    }

    public bool CancellationRequested { get { return cancellation.WaitOne(0); } }

    private bool Handle(uint control)
    {
        bool closing = control == 2 || control == 5 || control == 6;
        if (!closing && control != 0 && control != 1)
            return false;
        lock (gate)
        {
            if (disposed)
                return false;
            if (!closing)
                Interlocked.Exchange(ref explicitAbort, 1);
            Interlocked.CompareExchange(ref cancelledAt, Stopwatch.GetTimestamp(), 0);
            cancellation.Set();
        }
        if (closing)
            finished.Wait(ExitByMs);
        return true;
    }

    private static string Quote(string value)
    {
        // Windows CommandLineToArgvW escaping, including a trailing backslash.
        string escapedQuotes = Regex.Replace(value, @"(\\*)""", "$1$1\\\"");
        return "\"" + Regex.Replace(escapedQuotes, @"(\\+)$", "$1$1") + "\"";
    }

    private int Remaining(int limitMs)
    {
        long elapsed = Stopwatch.GetTimestamp() - Interlocked.Read(ref cancelledAt);
        return Math.Max(0, limitMs - (int)(elapsed * 1000 / Stopwatch.Frequency));
    }

    private void KillTree(Process process)
    {
        if (process.HasExited)
            return;
        var command = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "taskkill.exe"),
                                           "/T /F /PID " + process.Id);
        command.UseShellExecute = false;
        command.CreateNoWindow = true;
        command.RedirectStandardOutput = true;
        command.RedirectStandardError = true;
        try
        {
            using (var killer = Process.Start(command))
            {
                if (!killer.WaitForExit(Remaining(ExitByMs)))
                    killer.Kill();
            }
        }
        catch (Win32Exception) { }
        catch (InvalidOperationException) { }
        if (!process.HasExited)
        {
            try { process.Kill(); }
            catch (Win32Exception) { }
            catch (InvalidOperationException) { }
            process.WaitForExit(Remaining(ExitByMs));
        }
    }

    public int Run(string python, string venvLauncher, string[] arguments)
    {
        var start = new ProcessStartInfo(python, String.Join(" ", Array.ConvertAll(arguments, Quote)));
        start.UseShellExecute = false;
        start.EnvironmentVariables["__PYVENV_LAUNCHER__"] = venvLauncher;
        start.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
        start.EnvironmentVariables["PYTHONUNBUFFERED"] = "1";
        start.EnvironmentVariables["LOCALDARTS_CONSOLE_CANCEL"] = cancellationName;
        if (CancellationRequested)
            return 130;
        // The event remains set even if the console signal arrived before Python attached.
        using (var process = Process.Start(start))
        using (var exited = new ProcessExit(process))
        {
            WaitHandle.WaitAny(new WaitHandle[] { exited, cancellation });
            if (CancellationRequested && !process.WaitForExit(Remaining(ForceTreeAtMs)))
            {
                KillTree(process);
                return 130;
            }
            return Volatile.Read(ref explicitAbort) == 0 ? process.ExitCode : 130;
        }
    }

    public void Dispose()
    {
        finished.Set();
        SetConsoleCtrlHandler(handler, false);
        lock (gate)
        {
            disposed = true;
            cancellation.Dispose();
        }
        GC.KeepAlive(handler);
    }
}
