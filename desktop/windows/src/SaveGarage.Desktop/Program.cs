using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Security.Principal;
using System.Text;

namespace SaveGarage.Desktop;

/// <summary>Command line: --quit asks the running copy to quit (installers and uninstallers use it), --browser shows the
/// page in the default browser instead of the window, --devtools turns on the web view's developer tools.</summary>
internal sealed record Options(bool Quit, bool Browser, bool DevTools);

internal static class Program
{
    public const string AppId = "NotHGM.SaveGarage";

    public static string ShellVersion => typeof(Program).Assembly.GetName().Version?.ToString(3) ?? "0.0.0";

    [STAThread]
    private static int Main(string[] args)
    {
        bool Has(string flag) => args.Any(a => string.Equals(a, flag, StringComparison.OrdinalIgnoreCase));
        var options = new Options(Has("--quit"), Has("--browser"),
                                  Has("--devtools") || Environment.GetEnvironmentVariable("SAVEGARAGE_DESKTOP_DEVTOOLS") == "1");
        using var instance = new SingleInstance();
        if (!instance.IsFirst)
        {
            var r = instance.HandOver(options.Quit);
            Log.Info($"another start ({(options.Quit ? "--quit" : "show")}): {r}");
            if (r != HandOver.BecameFirst)
                return r == HandOver.NoAnswer && options.Quit ? 1 : 0;
        }
        if (options.Quit)
            return 0;                                   // nothing was running, so nothing to quit

        Native.SetAppId(AppId);
        ApplicationConfiguration.Initialize();
        Application.SetDefaultFont(Fonts.System(9f));   // Segoe UI on Windows; whatever the system has elsewhere (Wine)
        Application.SetUnhandledExceptionMode(UnhandledExceptionMode.CatchException);
        Application.ThreadException += (_, e) => Fatal(e.Exception);
        AppDomain.CurrentDomain.UnhandledException += (_, e) => Fatal(e.ExceptionObject as Exception);
        Log.Info($"Save Garage for Windows {ShellVersion} starting on {RuntimeInformation.OSDescription} ({RuntimeInformation.FrameworkDescription})" +
                 (Elevated() ? ", run as administrator" : ""));

        using var form = new MainForm(options);
        instance.Listen(command => form.BeginInvoke(() => form.OnOtherStart(command)));
        Application.Run(form);
        Log.Info("Save Garage for Windows closed");
        return 0;
    }

    /// <summary>Started with Run as administrator: WebView2 doesn't support that, and its own file chooser can open nothing
    /// then (WebHost shows Save Garage's own instead). Said in the log.</summary>
    private static bool Elevated()
    {
        try
        {
            using var id = WindowsIdentity.GetCurrent();
            return new WindowsPrincipal(id).IsInRole(WindowsBuiltInRole.Administrator);
        }
        catch (Exception)
        {
            return false;
        }
    }

    private static void Fatal(Exception? e)
    {
        Log.Info("unexpected error: " + e);
        try
        {
            MessageBox.Show("Save Garage ran into a problem it can't recover from and has to close.\n\n" + (e?.Message ?? "Unknown error") +
                            "\n\nThe details are in the log folder: " + AppLayout.LogDir, "Save Garage", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
        catch (Exception)
        {
        }
        Environment.Exit(1);                            // the job object ends the engine with this process
    }
}

internal enum HandOver { Done, BecameFirst, NoAnswer }

/// <summary>
/// One copy per Windows user: a named mutex held for the program's lifetime. A second start tells the running copy to
/// show its window (or, with --quit, to quit) through named events, and ends. A running copy that is closing lets go of
/// the mutex instead of answering, and then the second start carries on as the only copy.
/// </summary>
internal sealed class SingleInstance : IDisposable
{
    private readonly Mutex mutex;
    private readonly EventWaitHandle show, quit, ack;
    private readonly ManualResetEvent stop = new(false);
    private bool owned;

    public SingleInstance()
    {
        // per user and session: "Local\" is the session; the user's SID keeps "run as another user" apart
        string sid = WindowsIdentity.GetCurrent().User?.Value ?? Environment.UserName;
        string id = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(sid)))[..16];
        string name = @"Local\SaveGarage.Desktop." + id;
        mutex = new Mutex(false, name);
        try
        {
            owned = mutex.WaitOne(0);
        }
        catch (AbandonedMutexException)
        {
            owned = true;                               // the last copy ended without letting go (a crash): ours now
        }
        show = new EventWaitHandle(false, EventResetMode.AutoReset, name + ".show");
        quit = new EventWaitHandle(false, EventResetMode.AutoReset, name + ".quit");
        ack = new EventWaitHandle(false, EventResetMode.AutoReset, name + ".ack");
    }

    public bool IsFirst => owned;

    public HandOver HandOver(bool quitIt)
    {
        Native.AllowAnyForeground();                    // so the running copy may bring its window to the front
        (quitIt ? quit : show).Set();
        try
        {
            if (quitIt)
            {
                // the running copy quits (it may ask its user first): wait until it has gone
                if (mutex.WaitOne(TimeSpan.FromSeconds(90)))
                {
                    mutex.ReleaseMutex();
                    return SaveGarage.Desktop.HandOver.Done;
                }
                return SaveGarage.Desktop.HandOver.NoAnswer;
            }
            int i = WaitHandle.WaitAny([ack, mutex], TimeSpan.FromSeconds(8));
            if (i == 1)
            {
                owned = true;
                return SaveGarage.Desktop.HandOver.BecameFirst;
            }
            return i == 0 ? SaveGarage.Desktop.HandOver.Done : SaveGarage.Desktop.HandOver.NoAnswer;
        }
        catch (AbandonedMutexException)
        {
            if (quitIt)
            {
                mutex.ReleaseMutex();
                return SaveGarage.Desktop.HandOver.Done;
            }
            owned = true;
            return SaveGarage.Desktop.HandOver.BecameFirst;
        }
    }

    /// <summary>In the running copy: answer later starts ("show" or "quit") on a background thread.</summary>
    public void Listen(Action<string> onCommand)
    {
        var t = new Thread(() =>
        {
            var handles = new WaitHandle[] { show, quit, stop };
            while (true)
            {
                int i = WaitHandle.WaitAny(handles);
                if (i == 2)
                    return;
                if (i == 0)
                    ack.Set();
                try
                {
                    onCommand(i == 0 ? "show" : "quit");
                }
                catch (Exception e)
                {
                    Log.Info("could not answer another start: " + e.Message);
                }
            }
        }) { IsBackground = true, Name = "single instance" };
        t.Start();
    }

    public void Dispose()
    {
        stop.Set();
        if (owned)
        {
            try { mutex.ReleaseMutex(); } catch (Exception) { }
            owned = false;
        }
        mutex.Dispose();
        show.Dispose();
        quit.Dispose();
        ack.Dispose();
    }
}

/// <summary>Progress on the taskbar button while the engine works with the PS5 or GarlicSaves (ITaskbarList3).</summary>
internal sealed class Taskbar
{
    private ITaskbarList3? list;
    private bool unavailable;
    private int last = -2;

    private ITaskbarList3? List
    {
        get
        {
            if (list is null && !unavailable)
            {
                try
                {
                    list = (ITaskbarList3)new TaskbarListClass();
                    list.HrInit();
                }
                catch (Exception)
                {
                    unavailable = true;
                    list = null;
                }
            }
            return list;
        }
    }

    /// <summary>done of total; total 0 for "working, no number"; done -1 for nothing.</summary>
    public void Show(IntPtr hwnd, int done, int total)
    {
        int key = done < 0 ? -1 : total <= 0 ? -3 : done * 10000 / Math.Max(1, total);
        if (key == last)
            return;
        last = key;
        try
        {
            if (done < 0)
                List?.SetProgressState(hwnd, 0);        // TBPF_NOPROGRESS
            else if (total <= 0)
                List?.SetProgressState(hwnd, 1);        // TBPF_INDETERMINATE
            else
            {
                List?.SetProgressState(hwnd, 2);        // TBPF_NORMAL
                List?.SetProgressValue(hwnd, (ulong)Math.Clamp(done, 0, total), (ulong)total);
            }
        }
        catch (Exception)
        {
            unavailable = true;
            list = null;
        }
    }

    [ComImport, Guid("56FDF344-FD6D-11d0-958A-006097C9A090"), ClassInterface(ClassInterfaceType.None)]
    private class TaskbarListClass
    {
    }

    [ComImport, Guid("ea1afb91-9e28-4b86-90e9-9e9f8a5eefaf"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface ITaskbarList3
    {
        // ITaskbarList
        void HrInit();
        void AddTab(IntPtr hwnd);
        void DeleteTab(IntPtr hwnd);
        void ActivateTab(IntPtr hwnd);
        void SetActiveAlt(IntPtr hwnd);
        // ITaskbarList2
        void MarkFullscreenWindow(IntPtr hwnd, [MarshalAs(UnmanagedType.Bool)] bool fullscreen);
        // ITaskbarList3 (only the first two are used; the rest of the table isn't declared)
        void SetProgressValue(IntPtr hwnd, ulong completed, ulong total);
        void SetProgressState(IntPtr hwnd, int flags);
    }
}
