using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Threading;

public static class LocalDartsConsoleProcess
{
    private delegate bool ConsoleHandler(uint control);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool SetConsoleCtrlHandler(ConsoleHandler handler, bool add);

    private static string Quote(string value)
    {
        // Windows CommandLineToArgvW escaping, including a trailing backslash.
        string escapedQuotes = Regex.Replace(value, @"(\\*)""", "$1$1\\\"");
        return "\"" + Regex.Replace(escapedQuotes, @"(\\+)$", "$1$1") + "\"";
    }

    public static int Run(string python, string venvLauncher, string[] arguments)
    {
        var start = new ProcessStartInfo(python, String.Join(" ", Array.ConvertAll(arguments, Quote)));
        start.UseShellExecute = false;
        start.EnvironmentVariables["__PYVENV_LAUNCHER__"] = venvLauncher;
        start.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
        start.EnvironmentVariables["PYTHONUNBUFFERED"] = "1";
        var finished = new ManualResetEventSlim();
        ConsoleHandler handler = delegate(uint control)
        {
            // Python receives the same event in this console. Keep PowerShell
            // from cancelling the command or entering its debugger while we wait.
            if (control == 2 || control == 5 || control == 6)
                finished.Wait(4700);
            return control == 0 || control == 1 || control == 2 || control == 5 || control == 6;
        };
        if (!SetConsoleCtrlHandler(handler, true))
            throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
        try
        {
            using (var process = Process.Start(start))
            {
                process.WaitForExit();
                return process.ExitCode;
            }
        }
        finally
        {
            finished.Set();
            SetConsoleCtrlHandler(handler, false);
            GC.KeepAlive(handler);
        }
    }
}
