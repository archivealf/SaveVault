using System.Diagnostics;
using System.Reflection;
using Microsoft.Web.WebView2.Core;

namespace SaveGarage.Desktop;

/// <summary>
/// The window. It starts the engine, shows the page when the engine answers (or the problem, in plain words, when it
/// doesn't), keeps an eye on the engine while it runs, and stops it when the window closes. Closing asks first when
/// the engine is in the middle of a transfer with the PS5 or the page has edits that weren't saved.
/// </summary>
internal sealed class MainForm : Form
{
    private const string Releases = "https://github.com/NotHGM/save-garage/releases";
    private const string OpenBrowser = "Open in your browser", LogFolder = "Open the log folder", TryAgain = "Try again";

    /// <summary>How long "Opening Save Garage…" may show before the window offers the browser and a reload.</summary>
    private static readonly TimeSpan PageGrace = TimeSpan.FromSeconds(30);
    private readonly Options options;
    private readonly AppLayout layout = AppLayout.Find();
    private readonly Engine engine;
    private readonly WebHost web;
    private readonly StatusView status = new();
    private readonly NotifyIcon tray;
    private readonly Taskbar taskbar = new();
    private CancellationTokenSource? heartbeat, slowWait;
    private Task<bool>? webInit;
    private TaskCompletionSource<int>? asking;
    private EngineSnapshot? last;
    private bool browserMode, engineUp, pageUp, allowClose, quitting, quitByPage, restartByPage, closeWhenIdle, starting;
    private bool unreachable;                           // the page is in the browser because this window can't reach the engine
    private int opening;                                // counts web.Open calls, for the "Opening" watchdog

    public MainForm(Options options)
    {
        this.options = options;
        engine = new Engine(layout, Program.ShellVersion);
        web = new WebHost(this, options.DevTools);

        Text = "Save Garage";
        Icon = LoadIcon(null);
        BackColor = Theme.Canvas;
        AutoScaleMode = AutoScaleMode.None;            // StatusView lays itself out per DPI
        MinimumSize = new Size(LogicalToDeviceUnits(820), LogicalToDeviceUnits(560));
        var saved = WindowPlacement.Load();
        var area = Screen.FromPoint(Cursor.Position).WorkingArea;
        if (saved is not null)
        {
            StartPosition = FormStartPosition.Manual;
            Bounds = new Rectangle(saved.X, saved.Y, saved.Width, saved.Height);
            if (saved.Maximized)
                WindowState = FormWindowState.Maximized;
        }
        else
        {
            StartPosition = FormStartPosition.CenterScreen;
            Size = new Size(Math.Min(LogicalToDeviceUnits(1320), area.Width - 40), Math.Min(LogicalToDeviceUnits(900), area.Height - 40));
        }
        Controls.Add(status);

        tray = new NotifyIcon
        {
            Icon = LoadIcon(SystemInformation.SmallIconSize),
            Text = "Save Garage",
            ContextMenuStrip = TrayMenu(),
            Visible = true,
        };
        tray.MouseClick += (_, e) => { if (e.Button == MouseButtons.Left) ShowWindow(); };

        engine.Progress += line => BeginInvoke(() => { if (!engineUp && starting) status.ShowProgress(Friendly(line)); });
        web.PageShown += () =>
        {
            pageUp = true;
            status.Visible = false;
            Log.Info("the page is showing");
        };
        web.BrowserAsked += () =>
        {
            // the page's own start check (ui/boot-check.js) offers Open in browser when the page can't start here
            Log.Info("Open in browser in the page");
            ToBrowser();
        };
        web.PageFailed += error =>
        {
            pageUp = false;
            if (!engine.AnyAlive)
                return;                                 // the heartbeat says what happened
            _ = ProblemAsync(new EngineProblem("Save Garage's page didn't load",
                "The engine runs, but its page didn't load in this window (" + error + "). Try again, or open it in your browser.",
                engine.Tail(20)), TryAgain, browse: true);
        };
        web.QuitByPage += () => { quitByPage = true; Log.Info("Quit in the page"); };
        web.RestartByPage += () => { restartByPage = true; Log.Info("Restart now in the page: the engine restarts to install an update"); };
        web.Crashed += reason => _ = ProblemAsync(new EngineProblem("The window's display stopped",
            "The part of Windows that draws Save Garage's page (WebView2) stopped (" + reason + "). Save Garage still runs; " +
            "reload the page, or open it in your browser.", ""), "Reload the page");
    }

    // ------------------------------------------------------------------ start-up
    protected override void OnHandleCreated(EventArgs e)
    {
        base.OnHandleCreated(e);
        Native.DarkTitleBar(Handle, Theme.Canvas, Theme.Shell);
    }

    protected override async void OnShown(EventArgs e)
    {
        base.OnShown(e);
        await StartAsync();
    }

    private async Task StartAsync()
    {
        if (starting)
            return;
        starting = true;
        try
        {
            status.ShowProgress("Starting Save Garage…");
            if (!await OnlyCopyAsync())
                return;
            webInit ??= InitWebAsync();
            status.ShowProgress("Starting Save Garage…");
            try
            {
                await engine.StartAsync(CancellationToken.None);
            }
            catch (EngineProblem p) when (p.Slow is not null)
            {
                _ = SlowStartAsync(p);
                return;
            }
            catch (EngineProblem p)
            {
                Log.Info($"the engine didn't start: {p.Title}: {p.Message}");
                _ = ProblemAsync(p, TryAgain);
                return;
            }
            await EngineReadyAsync();
        }
        finally
        {
            starting = false;
        }
    }

    /// <summary>The engine answers: show its page (in the window, or the browser without WebView2).</summary>
    private async Task EngineReadyAsync()
    {
        engineUp = true;
        unreachable = false;
        quitByPage = restartByPage = false;
        StartHeartbeat();
        if (webInit is not null && await webInit)
            OpenPage();
        else
        {
            browserMode = true;
            OpenInBrowser();
            BrowserNotice();
        }
    }

    /// <summary>The page in the window, with a watchdog: if it hasn't shown after PageGrace, say so and offer the
    /// browser instead of "Opening Save Garage…" for ever (Discord, 10 Dec 2026: "stuck on opening savegarage").</summary>
    private void OpenPage()
    {
        status.ShowProgress("Opening Save Garage…");
        int mine = ++opening;
        web.Open(engine.SessionUri, engine.Origin);
        _ = WatchOpeningAsync(mine);
    }

    private async Task WatchOpeningAsync(int mine)
    {
        await Task.Delay(PageGrace);
        if (mine != opening || pageUp || !engineUp || browserMode || quitting || allowClose)
            return;
        Log.Info($"the page hasn't shown {PageGrace.TotalSeconds:0} s after it was opened");
        _ = ProblemAsync(new EngineProblem("Save Garage's page is taking long to open",
            $"The engine runs, but its page hasn't appeared in this window after {PageGrace.TotalSeconds:0} seconds. Open it in your " +
            "browser, or reload it here.", engine.Tail(20)), "Reload the page", browse: true);
    }

    /// <summary>The engine runs but is slow to answer (StartVerdict.Unreachable or Stalled): say so at once instead of
    /// after 4 minutes, and keep waiting behind the message. It answering after all opens the page as usual.</summary>
    private async Task SlowStartAsync(EngineProblem p)
    {
        Log.Info($"the engine is slow to start: {p.Title}");
        slowWait?.Cancel();
        var cts = slowWait = new CancellationTokenSource();
        var waiting = engine.KeepWaitingAsync(p.Slow!.Value, cts.Token);
        bool browse = p.Slow == StartVerdict.Unreachable;
        string[] choices = browse ? [OpenBrowser, TryAgain, LogFolder, "Quit"] : ["Keep waiting", TryAgain, LogFolder, "Quit"];
        string details = Details(p);
        bool ask = true;
        while (true)
        {
            Task<int>? asked = ask ? AskAsync(p.Title, p.Message, details, true, choices) : null;
            var done = asked is null ? await Task.WhenAny(waiting) : await Task.WhenAny(asked, waiting);
            if (done == waiting)
            {
                if (asked is { IsCompleted: false })
                    asking?.TrySetResult(-2);
                if (cts.IsCancellationRequested)
                    return;
                try
                {
                    await waiting;
                }
                catch (EngineProblem q) when (q.Slow is not null)
                {
                    _ = SlowStartAsync(q);              // stalled, then reachable but not answering: say the new thing
                    return;
                }
                catch (EngineProblem q)
                {
                    Log.Info($"the engine didn't start: {q.Title}: {q.Message}");
                    _ = ProblemAsync(q, TryAgain);
                    return;
                }
                catch (OperationCanceledException)
                {
                    return;
                }
                await EngineReadyAsync();
                return;
            }
            int pick = asked!.Result;
            string c = pick >= 0 ? choices[pick] : "";
            if (c == LogFolder)
            {
                OpenFolder(AppLayout.LogDir);
                continue;
            }
            if (c == "Keep waiting")
            {
                Log.Info("Keep waiting");
                status.ShowProgress("Still starting Save Garage…");
                ask = false;
                continue;
            }
            cts.Cancel();
            Observe(waiting);
            if (pick == -2)
                return;                                 // replaced by another message
            if (c == OpenBrowser)
            {
                // the browser may reach the engine where this window can't: the engine runs, this window keeps it running
                Log.Info("Open in your browser: the window can't reach the engine");
                engineUp = true;
                unreachable = true;
                quitByPage = restartByPage = false;
                StartHeartbeat();
                ToBrowser();
                return;
            }
            if (c == TryAgain)
            {
                await RestartEngineAsync();
                return;
            }
            engine.KillAll();
            CloseNow();
            return;
        }
    }

    private static void Observe(Task t) => t.ContinueWith(x => _ = x.Exception, TaskContinuationOptions.OnlyOnFaulted);

    /// <summary>From here on the page is in the default browser and this window keeps Save Garage running.</summary>
    private void ToBrowser()
    {
        if (!engineUp)
            return;
        browserMode = true;
        pageUp = false;
        opening++;                                      // the "Opening" watchdog has nothing to watch now
        web.Dispose();
        webInit = Task.FromResult(false);
        OpenInBrowser();
        BrowserNotice(offerWebView: false);
    }

    /// <summary>WebView2 for the window, unless it isn't installed or doesn't start (then the default browser).</summary>
    private async Task<bool> InitWebAsync()
    {
        if (options.Browser)
        {
            Log.Info("--browser: the page opens in the default browser");
            return false;
        }
        var version = WebHost.RuntimeVersion();
        if (version is null)
        {
            Log.Info("no WebView2 Runtime here: the page opens in the default browser");
            return false;
        }
        try
        {
            await web.InitAsync(this);
            Log.Info("WebView2 Runtime " + version);
            return true;
        }
        catch (Exception e)
        {
            Log.Info("WebView2 didn't start (" + e.Message + "): the page opens in the default browser");
            web.Dispose();
            return false;
        }
    }

    /// <summary>The zip version (Start Save Garage.bat) uses the same data folder: only one should run.</summary>
    private async Task<bool> OnlyCopyAsync()
    {
        while (await engine.ZipVersionRunningAsync())
        {
            Log.Info("the zip version of Save Garage runs on port 7283");
            int pick = await AskAsync("Save Garage is already running",
                "The version you start with \"Start Save Garage.bat\" is open, usually in your browser. Both use the same saves " +
                "and settings, so only one should run at a time.", null, false, "Close the other one", "Quit");
            if (pick != 0)
            {
                CloseNow();
                return false;
            }
            status.ShowProgress("Closing the other Save Garage…");
            if (!await engine.StopZipVersionAsync())
            {
                int again = await AskAsync("The other Save Garage didn't close",
                    "It may be working with your PS5. When it's done, click Quit at the bottom of its page, then try again here.",
                    null, true, "Try again", "Quit");
                if (again != 0)
                {
                    CloseNow();
                    return false;
                }
            }
        }
        return true;
    }

    // ------------------------------------------------------------------ while it runs
    private void StartHeartbeat()
    {
        heartbeat?.Cancel();
        heartbeat = new CancellationTokenSource();
        _ = HeartbeatAsync(heartbeat.Token);
    }

    /// <summary>Every second or two: is the engine there? It also keeps the engine's "page closed for 10 minutes"
    /// exit from ever firing while this window is open (in the tray, or with the page in a browser tab).</summary>
    private async Task HeartbeatAsync(CancellationToken ct)
    {
        int misses = 0;
        DateTime? restarting = null, untracked = null;
        bool warned = false;
        while (!ct.IsCancellationRequested)
        {
            try
            {
                await Task.Delay(restarting is null && last?.JobRunning != true ? 2000 : 1000, ct);
            }
            catch (OperationCanceledException)
            {
                return;
            }
            if (quitting && !closeWhenIdle)
                continue;
            var snap = await engine.PollAsync(TimeSpan.FromSeconds(3), ct);
            if (ct.IsCancellationRequested)
                return;
            if (snap is not null)
            {
                misses = 0;
                untracked = null;
                unreachable = false;
                if (restarting is not null)
                {
                    Log.Info($"the engine answers again after restarting: {snap.Version}");
                    restarting = null;
                    restartByPage = false;
                }
                if (warned)
                {
                    warned = false;
                    if (!browserMode)
                        OpenPage();
                    else
                        BrowserNotice();
                }
                OnSnapshot(snap);
                continue;
            }
            misses++;
            bool alive = engine.AnyAlive;
            if (!alive && !engine.Tracked && engine.FirstExitCode == 0 && !quitByPage)
            {
                // without the job object an update restart looks like the engine ending: give the port a while
                untracked ??= DateTime.UtcNow;
                alive = DateTime.UtcNow - untracked < TimeSpan.FromSeconds(90);
            }
            if (!alive)
            {
                OnEngineGone();
                return;
            }
            if (restarting is null && (restartByPage || last?.UpdateRestarting == true || engine.FirstProcessExited))
            {
                restarting = DateTime.UtcNow;
                Log.Info("the engine is restarting (to install an update)");
            }
            if (!warned && restarting is not null && DateTime.UtcNow - restarting > TimeSpan.FromMinutes(5))
            {
                warned = true;
                _ = ProblemAsync(new EngineProblem("Save Garage didn't come back",
                    "Its engine restarted to install an update but hasn't answered for 5 minutes.", engine.Tail()), "Start it again");
            }
            else if (!warned && restarting is null && misses == 20 && !unreachable)
            {
                warned = true;
                _ = ProblemAsync(new EngineProblem("Save Garage isn't answering",
                    "Its engine still runs but hasn't answered for 40 seconds. It may be busy; wait a little, or start it again.",
                    engine.Tail()), "Start it again");
            }
        }
    }

    private void OnSnapshot(EngineSnapshot snap)
    {
        var before = last;
        last = snap;
        if (snap.JobRunning)
            taskbar.Show(Handle, snap.Files, snap.Total);
        else
            taskbar.Show(Handle, -1, 0);
        // a task that finished while the window was in the back: flash the taskbar button
        if (before is not null && before.JobId == snap.JobId && before.JobRunning && !snap.JobRunning && !ContainsFocus)
            Native.Flash(Handle);
        if (closeWhenIdle && !snap.TalkingToConsole)
        {
            closeWhenIdle = false;
            quitting = false;
            Log.Info("the transfer is done: closing as asked");
            ShowWindow();
            _ = QuitAsync();
        }
    }

    private void OnEngineGone()
    {
        engineUp = false;
        pageUp = false;
        int? code = engine.FirstExitCode;
        Log.Info($"the engine ended (exit code {code?.ToString() ?? "unknown"}; Quit in the page: {quitByPage})");
        taskbar.Show(Handle, -1, 0);
        if (quitByPage || quitting || (browserMode && code == 0))
        {
            CloseNow();                                 // Quit in the page (or in the browser tab): the app ends with it
            return;
        }
        _ = ProblemAsync(new EngineProblem("Save Garage stopped",
            code is null or 0 ? "Its engine stopped." : $"Its engine stopped unexpectedly (exit code {code}).", engine.Tail()),
            "Start it again");
    }

    /// <summary>Show a problem and wait for the person's choice: try again (start the engine afresh, or reload), open
    /// the log folder, or quit.</summary>
    private string Details(EngineProblem p) => p.Details.Length == 0 ? "" :
        p.Details + "\r\n\r\n(Save Garage for Windows " + Program.ShellVersion + (engine.Version is null ? "" : ", engine " + engine.Version) +
        ". The full log is in " + AppLayout.LogDir + ")";

    /// <summary>browse: also offer Open in your browser (the engine runs, only the window's page has trouble).</summary>
    private async Task ProblemAsync(EngineProblem p, string retry, bool browse = false)
    {
        taskbar.Show(Handle, -1, 0);
        string details = Details(p);
        const string reinstall = "Get Save Garage again";
        var choices = !p.CanRetry ? new[] { reinstall, LogFolder, "Quit" }
                    : browse ? new[] { retry, OpenBrowser, LogFolder, "Quit" }
                    : new[] { retry, LogFolder, "Quit" };
        while (true)
        {
            int pick = await AskAsync(p.Title, p.Message, details, true, choices);
            string c = pick >= 0 ? choices[pick] : "";
            if (c == LogFolder)
            {
                OpenFolder(AppLayout.LogDir);
                continue;
            }
            if (c == OpenBrowser)
            {
                if (engineUp)
                {
                    ToBrowser();
                    return;
                }
                continue;
            }
            if (c == reinstall)
            {
                WebHost.OpenExternal(Releases);
                continue;
            }
            if (c == retry)
            {
                if (retry == "Reload the page" && engineUp)
                {
                    web.Dispose();
                    webInit = InitWebAsync();
                    if (await webInit)
                        OpenPage();
                    else
                    {
                        browserMode = true;
                        OpenInBrowser();
                        BrowserNotice();
                    }
                    return;
                }
                await RestartEngineAsync();
                return;
            }
            if (pick == -2)
                return;                                 // replaced by another message
            engine.KillAll();
            CloseNow();
            return;
        }
    }

    private async Task RestartEngineAsync()
    {
        heartbeat?.Cancel();
        slowWait?.Cancel();
        unreachable = false;
        engineUp = false;
        pageUp = false;
        engine.KillAll();
        await Task.Delay(300);
        await StartAsync();
    }

    /// <summary>The start-up screen shows a message with buttons; this waits for the click (the index), or -2 when another
    /// message replaced it.</summary>
    private Task<int> AskAsync(string heading, string text, string? details, bool problem, params string[] choices)
    {
        asking?.TrySetResult(-2);
        var tcs = new TaskCompletionSource<int>();
        asking = tcs;
        var actions = choices.Select((c, i) => (c, (Action)(() => tcs.TrySetResult(i)), i == 0)).ToArray();
        status.SetLink(null, null);
        status.ShowMessage(heading, text, details, problem, actions);
        if (web.View is not null)
            web.View.Visible = false;
        pageUp = false;
        ShowWindow();
        return tcs.Task;
    }

    private void BrowserNotice(bool offerWebView = true)
    {
        asking?.TrySetResult(-2);
        status.ShowMessage("Save Garage is open in your browser",
            "This window keeps Save Garage running. When you're done, close it, or click Quit at the bottom of the page.", null, false,
            ("Open it again", OpenInBrowser, true), ("Quit Save Garage", () => _ = QuitAsync(), false));
        if (!options.Browser && offerWebView)
            status.SetLink("To use Save Garage in this window instead, install the Microsoft Edge WebView2 Runtime",
                           () => WebHost.OpenExternal("https://developer.microsoft.com/microsoft-edge/webview2/"));
    }

    private void OpenInBrowser()
    {
        if (!engineUp)
            return;
        Log.Info("opening the page in the default browser");
        WebHost.OpenExternal(engine.SessionUri.ToString());
    }

    // ------------------------------------------------------------------ another start, the tray
    /// <summary>A second start of the program: "show" brings this window to the front (and, in browser mode, opens the
    /// page again); "quit" quits as the window's close button does.</summary>
    public void OnOtherStart(string command)
    {
        Log.Info("another start asked: " + command);
        if (command == "quit")
        {
            _ = QuitAsync();
            return;
        }
        ShowWindow();
        if (browserMode && engineUp)
            OpenInBrowser();
    }

    private void ShowWindow()
    {
        if (!Visible)
            Show();
        if (WindowState == FormWindowState.Minimized)
            WindowState = FormWindowState.Normal;
        Activate();
        Native.Restore(Handle);
    }

    private ContextMenuStrip TrayMenu()
    {
        var menu = new ContextMenuStrip();
        var open = new ToolStripMenuItem("Open Save Garage", null, (_, _) => ShowWindow()) { Font = new Font(menu.Font, FontStyle.Bold) };
        menu.Items.Add(open);
        menu.Items.Add(new ToolStripMenuItem("Open in your browser", null, (_, _) => OpenInBrowser()));
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add(new ToolStripMenuItem("Open the log folder", null, (_, _) => OpenFolder(AppLayout.LogDir)));
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add(new ToolStripMenuItem("Quit Save Garage", null, (_, _) => _ = QuitAsync()));
        menu.Opening += (_, _) => menu.Items[1].Enabled = engineUp;
        return menu;
    }

    // ------------------------------------------------------------------ closing
    protected override void OnFormClosing(FormClosingEventArgs e)
    {
        if (allowClose)
        {
            WindowPlacement.Save(this);
            base.OnFormClosing(e);
            return;
        }
        if (e.CloseReason is CloseReason.WindowsShutDown or CloseReason.TaskManagerClosing)
        {
            // Windows is shutting down or signing out: no questions, a quick stop
            Log.Info("closing: " + e.CloseReason);
            WindowPlacement.Save(this);
            quitting = true;
            StopEngineQuickly();
            base.OnFormClosing(e);
            return;
        }
        e.Cancel = true;
        _ = QuitAsync();
    }

    /// <summary>Quit: ask first when the engine is talking to the PS5 or the page has unsaved edits, then stop the
    /// engine (POST /api/quit, then end whatever is left) and close.</summary>
    private async Task QuitAsync()
    {
        if (quitting)
            return;
        quitting = true;
        try
        {
            if (engineUp)
            {
                var snap = await engine.PollAsync(TimeSpan.FromSeconds(3));
                if (snap?.TalkingToConsole == true)
                {
                    ShowWindow();
                    int pick = Dialogs.Choose(this, "Save Garage is working with your PS5",
                        "It is in the middle of a transfer with your PS5. Closing now would stop it halfway, so Save Garage " +
                        "can close by itself as soon as it's done.", "Close when it's done", "Keep Save Garage open");
                    if (pick == 0)
                    {
                        closeWhenIdle = true;
                        tray.ShowBalloonTip(6000, "Save Garage", "Save Garage closes when the transfer with your PS5 is done.", ToolTipIcon.Info);
                    }
                    return;
                }
                if (!browserMode && pageUp && !await web.LeavePageAsync())
                    return;                             // "Stay" on the page's unsaved-edits question
                pageUp = false;
                status.ShowProgress("Closing Save Garage…");
                heartbeat?.Cancel();
                if (!await engine.StopAsync(TimeSpan.FromSeconds(8)))
                {
                    // a transfer started in the meantime: the engine refused to quit
                    StartHeartbeat();
                    if (!browserMode)
                        web.Open(engine.SessionUri, engine.Origin);
                    else
                        BrowserNotice();
                    Dialogs.Info(this, "Save Garage is working with your PS5", "A transfer with your PS5 just started. Close Save Garage when it's done.");
                    return;
                }
                engineUp = false;
            }
            CloseNow();
        }
        finally
        {
            if (!allowClose)
                quitting = false;
        }
    }

    private void StopEngineQuickly()
    {
        heartbeat?.Cancel();
        try
        {
            // off the window's thread, so the engine's replies don't wait for it
            Task.Run(() => engine.StopAsync(TimeSpan.FromSeconds(3))).Wait(TimeSpan.FromSeconds(5));
        }
        catch (Exception)
        {
        }
        engine.KillAll();
    }

    private void CloseNow()
    {
        allowClose = true;
        BeginInvoke(Close);
    }

    protected override void OnFormClosed(FormClosedEventArgs e)
    {
        heartbeat?.Cancel();
        slowWait?.Cancel();
        tray.Visible = false;
        tray.Dispose();
        web.Dispose();
        engine.Dispose();                               // ends anything still running (the job object)
        base.OnFormClosed(e);
    }

    // ------------------------------------------------------------------ helpers
    private static string Friendly(string line)
    {
        // the bootstrap's own words, e.g. "installing 1.37.0 (this is 1.36.2)..."
        line = line.Trim();
        return line.Length == 0 ? "Starting Save Garage…" : char.ToUpperInvariant(line[0]) + line[1..];
    }

    private static void OpenFolder(string folder)
    {
        try
        {
            Directory.CreateDirectory(folder);
            Process.Start(new ProcessStartInfo(folder) { UseShellExecute = true });
        }
        catch (Exception e)
        {
            Log.Info("could not open " + folder + ": " + e.Message);
        }
    }

    private static Icon LoadIcon(Size? size)
    {
        using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("SaveGarage.app.ico");
        if (s is null)
            return SystemIcons.Application;
        return size is Size z ? new Icon(s, z) : new Icon(s);
    }
}
