using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Threading;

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
            cancellation.Set();
        }
        if (closing)
            finished.Wait(4700);
        return true;
    }

    private static string Quote(string value)
    {
        // Windows CommandLineToArgvW escaping, including a trailing backslash.
        string escapedQuotes = Regex.Replace(value, @"(\\*)""", "$1$1\\\"");
        return "\"" + Regex.Replace(escapedQuotes, @"(\\+)$", "$1$1") + "\"";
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
        {
            process.WaitForExit();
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
