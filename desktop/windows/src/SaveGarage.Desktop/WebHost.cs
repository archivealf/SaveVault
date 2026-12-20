using System.Diagnostics;
using System.Reflection;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace SaveGarage.Desktop;

/// <summary>
/// The page in the window: a WebView2 (the Edge engine that Windows 10 and 11 carry) showing the engine's UI from
/// 127.0.0.1. Only the engine's own address loads inside it; every other link opens in the default browser. The page's
/// dialogs (confirm before Quit, Restore, Sign out, Restart; the "unsaved edits" check) become native dialogs, and so do
/// its file and folder choosers (FilePick).
/// </summary>
internal sealed class WebHost
{
    private readonly Form owner;
    private readonly bool devTools;
    private WebView2? view;
    private CoreWebView2Environment? env;
    private Uri? origin;
    private TaskCompletionSource<bool>? leaving;
    private bool shown;

    public WebHost(Form owner, bool devTools)
    {
        this.owner = owner;
        this.devTools = devTools;
    }

    /// <summary>The page has shown (its first navigation finished).</summary>
    public event Action? PageShown;

    /// <summary>A navigation to the engine failed (the engine went away, say).</summary>
    public event Action<CoreWebView2WebErrorStatus>? PageFailed;

    /// <summary>The page's Quit went through: the engine is ending, and this program should end with it.</summary>
    public event Action? QuitByPage;

    /// <summary>The page's "Restart now" went through: the engine restarts to install an update.</summary>
    public event Action? RestartByPage;

    /// <summary>The web view itself stopped (its browser process ended).</summary>
    public event Action<string>? Crashed;

    /// <summary>The page asked for itself in the default browser: the start check's Open in browser (ui/boot-check.js,
    /// the link sg-app://browser, as in the Mac app).</summary>
    public event Action? BrowserAsked;

    private const string BrowserLink = "sg-app://browser";

    public WebView2? View => view;
    public bool Ready => view?.CoreWebView2 is not null;

    /// <summary>The installed WebView2 Runtime's version, or null when there is none (then the default browser is used).</summary>
    public static string? RuntimeVersion()
    {
        try
        {
            return CoreWebView2Environment.GetAvailableBrowserVersionString();
        }
        catch (Exception)
        {
            return null;
        }
    }

    /// <summary>Create the web view (hidden until the page shows). Throws when WebView2 can't run here.</summary>
    public async Task InitAsync(Control parent)
    {
        env = await CoreWebView2Environment.CreateAsync(null, AppLayout.WebViewDir,
            new CoreWebView2EnvironmentOptions { AreBrowserExtensionsEnabled = false });
        view = new WebView2
        {
            Dock = DockStyle.Fill,
            DefaultBackgroundColor = Theme.Canvas,      // no white flash before the page paints
            Visible = false,
        };
        parent.Controls.Add(view);
        view.SendToBack();
        await view.EnsureCoreWebView2Async(env);
        Configure(view.CoreWebView2);
        await SetUpChoosersAsync(view.CoreWebView2, env);
    }

    private void Configure(CoreWebView2 core)
    {
        var s = core.Settings;
        s.AreDevToolsEnabled = devTools;
        s.AreDefaultScriptDialogsEnabled = false;      // ScriptDialogOpening shows native ones
        s.IsStatusBarEnabled = false;                  // no "127.0.0.1:port/..." bubble over links
        s.IsGeneralAutofillEnabled = false;
        s.IsPasswordAutosaveEnabled = false;
        s.IsSwipeNavigationEnabled = false;
        s.IsZoomControlEnabled = true;
        // "SaveGarage/<version>" tells the page it is in the Windows app (ui/boot-check.js: its card's Open in browser)
        try { s.UserAgent = s.UserAgent + " SaveGarage/" + Program.ShellVersion; } catch (Exception) { }

        core.NavigationStarting += (_, e) =>
        {
            if (IsOurs(e.Uri) || e.Uri == "about:blank")
                return;
            e.Cancel = true;                            // the GarlicSaves sign-in, GitHub, help links: the default browser
            if (IsBrowserLink(e.Uri))
                owner.BeginInvoke(() => BrowserAsked?.Invoke());     // after the event: it disposes the web view
            else
                OpenExternal(e.Uri);
        };
        try
        {
            // a link to a scheme no program here handles: never Windows' "open with" prompt
            core.LaunchingExternalUriScheme += (_, e) =>
            {
                e.Cancel = true;
                if (IsBrowserLink(e.Uri))
                    owner.BeginInvoke(() => BrowserAsked?.Invoke());
            };
        }
        catch (Exception)
        {
            // a WebView2 Runtime without the event (before 1.0.1722): NavigationStarting above still cancels it
        }
        // show the page as soon as its HTML is in (its scripts have run), not only once every picture and font has
        // loaded: a file that never finishes would otherwise leave "Opening Save Garage…" on screen with the page's own
        // start check (ui/boot-check.js) hidden behind it
        core.DOMContentLoaded += (_, _) =>
        {
            if (!shown && IsOurs(core.Source))
                Show();
        };
        core.NewWindowRequested += (_, e) =>
        {
            e.Handled = true;
            OpenExternal(e.Uri);
        };
        core.NavigationCompleted += (_, e) => OnNavigated(core, e);
        core.ScriptDialogOpening += OnScriptDialog;
        core.PermissionRequested += (_, e) => e.State = CoreWebView2PermissionState.Deny;   // the UI asks for none
        core.ContextMenuRequested += (_, e) =>
        {
            // keep the editing items (copy, paste, ...) and drop the browser's own (back, save as, print, inspect, ...)
            var keep = new HashSet<string> { "copy", "cut", "paste", "pasteAndMatchStyle", "selectAll", "undo", "redo", "emoji", "copyLinkLocation" };
            for (int i = e.MenuItems.Count - 1; i >= 0; i--)
                if (!keep.Contains(e.MenuItems[i].Name) && !(devTools && e.MenuItems[i].Name == "inspectElement"))
                    e.MenuItems.RemoveAt(i);
        };
        core.WebResourceResponseReceived += (_, e) =>
        {
            // the page's own Quit and Restart now, once the engine said yes
            if (e.Request.Method != "POST" || e.Response.StatusCode != 200 || !IsOurs(e.Request.Uri))
                return;
            string path = new Uri(e.Request.Uri).AbsolutePath;
            if (path == "/api/quit")
                owner.BeginInvoke(() => QuitByPage?.Invoke());
            else if (path == "/api/update/restart")
                owner.BeginInvoke(() => RestartByPage?.Invoke());
        };
        core.ProcessFailed += (_, e) =>
        {
            Log.Info($"web view process failed: {e.ProcessFailedKind} ({e.Reason})");
            if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited)
                owner.BeginInvoke(() => Crashed?.Invoke(e.Reason.ToString()));
            else if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited)
                // the page is gone (out of memory, say): load it again. It kept its unsaved edits in Save Garage's data
                // folder before every 3D load and offers them back ("You have N unsaved changes"), and a 3D load it
                // didn't come back from makes it start the 3D views on Simple (ui/quality3d.js, issue #172)
                owner.BeginInvoke(() => { try { core.Reload(); } catch (Exception) { } });
            else if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessUnresponsive)
                // a busy page is not a dead one: a 3D model being unpacked keeps the page busy for a few seconds, and
                // 1.53.1 reloaded it there and then, losing the edits made since the page last kept them (issue #172).
                // Reload only when it still doesn't answer after a while
                owner.BeginInvoke(() => _ = ReloadIfStillHungAsync(core));
            // GpuProcessExited: the page's 3D views lose their WebGL context and switch to Simple by themselves
        };
        core.WindowCloseRequested += (_, _) => owner.BeginInvoke(owner.Close);
    }

    /// <summary>Show the engine's page: the session address, which sets the token cookie and goes on to "/".</summary>
    public void Open(Uri sessionUri, Uri engineOrigin)
    {
        origin = engineOrigin;
        shown = false;
        view!.CoreWebView2.Navigate(sessionUri.ToString());
    }

    public void Reload()
    {
        try { view?.CoreWebView2?.Reload(); } catch (Exception) { }
    }

    private bool hungCheck;

    /// <summary>The page stopped answering: give it time (a script that runs, once it gets its turn, says it is back),
    /// and reload it only when it still hasn't answered after <see cref="HungGrace"/>. Once it answers, it is asked to
    /// keep its unsaved edits, in case it stops again.</summary>
    private async Task ReloadIfStillHungAsync(CoreWebView2 core)
    {
        if (hungCheck)
            return;                                     // the event comes again while it is still busy: one check at a time
        hungCheck = true;
        try
        {
            Task<string> ping;
            try { ping = core.ExecuteScriptAsync("1"); }
            catch (Exception) { return; }               // the page is going away anyway
            var done = await Task.WhenAny(ping, Task.Delay(HungGrace));
            if (done == ping)
            {
                Log.Info("the page answers again: not reloaded");
                try { await core.ExecuteScriptAsync("window.SGKeepDrafts && window.SGKeepDrafts()"); } catch (Exception) { }
                return;
            }
            Log.Info($"the page still doesn't answer after {HungGrace.TotalSeconds:0} s: reloading it");
            try { core.Reload(); } catch (Exception) { }
        }
        finally
        {
            hungCheck = false;
        }
    }

    private static readonly TimeSpan HungGrace = TimeSpan.FromSeconds(45);

    private bool IsOurs(string uri) =>
        origin is not null && Uri.TryCreate(uri, UriKind.Absolute, out var u) && u.Scheme == "http" && u.Host == "127.0.0.1" && u.Port == origin.Port;

    private void OnNavigated(CoreWebView2 core, CoreWebView2NavigationCompletedEventArgs e)
    {
        string uri = core.Source;
        if (uri == "about:blank")
        {
            leaving?.TrySetResult(true);
            return;
        }
        if (!e.IsSuccess)
        {
            if (leaving is not null && e.WebErrorStatus == CoreWebView2WebErrorStatus.OperationCanceled)
            {
                leaving.TrySetResult(false);                // "Stay on the page"
                return;
            }
            Log.Info("the page didn't load: " + e.WebErrorStatus);
            PageFailed?.Invoke(e.WebErrorStatus);
            return;
        }
        if (!shown && IsOurs(uri))
            Show();
    }

    private void Show()
    {
        if (view is null)
            return;
        shown = true;
        view.Visible = true;
        view.BringToFront();
        PageShown?.Invoke();
    }

    private static bool IsBrowserLink(string uri) =>
        uri.TrimEnd('/').Equals(BrowserLink, StringComparison.OrdinalIgnoreCase);

    private void OnScriptDialog(object? sender, CoreWebView2ScriptDialogOpeningEventArgs e)
    {
        var deferral = e.GetDeferral();
        // after the event returns: a modal dialog inside a WebView2 event handler can deadlock it
        owner.BeginInvoke(() =>
        {
            try
            {
                switch (e.Kind)
                {
                    case CoreWebView2ScriptDialogKind.Alert:
                        Dialogs.Info(owner, "Save Garage", e.Message);
                        break;
                    case CoreWebView2ScriptDialogKind.Confirm:
                        if (Dialogs.Confirm(owner, e.Message, "OK", "Cancel"))
                            e.Accept();
                        break;
                    case CoreWebView2ScriptDialogKind.Beforeunload:
                        if (Dialogs.Confirm(owner, "You have edits you haven't saved here. Leave the page and lose them?",
                                            "Leave and lose them", "Stay"))
                            e.Accept();
                        else
                            leaving?.TrySetResult(false);
                        break;
                    default:                                // prompt(): the UI has none
                        break;
                }
            }
            finally
            {
                deferral.Complete();
            }
        });
    }

    // ------------------------------------------------------------------ file and folder choosers
    // WebView2's built-in chooser opens nothing at all in some setups: started with Run as administrator, which the Xbox
    // page suggests when the Xbox app's link keeps failing, is one (WebView2 doesn't support running elevated; Discord
    // thread 1581627112396165261, 1.60.1, "Choose a file" and "Choose a folder" on the Xbox page). So the page's
    // choosers ask this program (Assets/filepick.js), which shows the Windows Open dialog itself and hands what was
    // chosen to the page as read-only file system handles. The page uses that only after it read back the check file
    // through one, each time it loads; until then, on a WebView2 Runtime without these calls, or with
    // SAVEGARAGE_DESKTOP_PICKER=builtin, the built-in chooser opens as before.

    private string? checkFile;
    private bool choosersReady, choosing;

    private async Task SetUpChoosersAsync(CoreWebView2 core, CoreWebView2Environment environment)
    {
        if (Environment.GetEnvironmentVariable("SAVEGARAGE_DESKTOP_PICKER") == "builtin")
        {
            Log.Info("file and folder choosers: WebView2's own (SAVEGARAGE_DESKTOP_PICKER=builtin)");
            return;
        }
        try
        {
            Directory.CreateDirectory(AppLayout.ShellDir);
            string path = Path.Combine(AppLayout.ShellDir, "chooser-check.txt");
            File.WriteAllText(path, FilePick.CheckText);
            // a WebView2 Runtime too old for file system handles throws here, and keeps its own chooser
            _ = environment.CreateWebFileSystemFileHandle(path, CoreWebView2FileSystemHandlePermission.ReadOnly);
            string script;
            using (var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("SaveGarage.filepick.js")
                           ?? throw new InvalidOperationException("filepick.js is missing from the program"))
            using (var r = new StreamReader(s))
                script = r.ReadToEnd();
            core.Settings.IsWebMessageEnabled = true;
            core.WebMessageReceived += OnPageMessage;
            core.DOMContentLoaded += (_, _) => SayHello(core);
            await core.AddScriptToExecuteOnDocumentCreatedAsync(script);
            checkFile = path;
        }
        catch (Exception e)
        {
            Log.Info("file and folder choosers: WebView2's own (" + e.GetType().Name + ": " + e.Message + ")");
        }
    }

    /// <summary>Each time the page loads: hand it the check file, which it reads back before it uses this program's
    /// dialog (it answers ready or notready).</summary>
    private void SayHello(CoreWebView2 core)
    {
        if (checkFile is null || env is null || !IsOurs(core.Source))
            return;
        try
        {
            core.PostWebMessageAsJson(FilePick.Reply("hello"),
                [env.CreateWebFileSystemFileHandle(checkFile, CoreWebView2FileSystemHandlePermission.ReadOnly)]);
        }
        catch (Exception e)
        {
            Log.Info("file and folder choosers: WebView2's own (handing the page a file: " + e.Message + ")");
            checkFile = null;                           // not again: the built-in chooser it is
        }
    }

    private void OnPageMessage(object? sender, CoreWebView2WebMessageReceivedEventArgs e)
    {
        if (sender is not CoreWebView2 core || !IsOurs(e.Source))
            return;
        string json;
        try { json = e.WebMessageAsJson; }
        catch (Exception) { return; }
        var m = FilePick.Parse(json);
        switch (m?.Kind)
        {
            case "ready":
                if (!choosersReady)
                    Log.Info("file and folder choosers: Save Garage's own Windows dialog (the page reads what it hands over)");
                choosersReady = true;
                break;
            case "notready":
                Log.Info("file and folder choosers: WebView2's own (the page couldn't read the check file: " + m.Why + ")");
                break;
            case "broken":
                Log.Info("the page couldn't read what was chosen: " + m.Why);
                break;
            case "open":
                // after the event returns: a modal dialog inside a WebView2 event handler can deadlock it
                owner.BeginInvoke(() => Choose(core, m));
                break;
        }
    }

    /// <summary>The Windows Open dialog (or its folder form) over this window, and what was chosen to the page.</summary>
    private void Choose(CoreWebView2 core, PickMessage m)
    {
        if (choosing || env is null || !IsOurs(core.Source))
        {
            Answer(core, FilePick.Reply("cancel", m.Id));   // one dialog at a time
            return;
        }
        choosing = true;
        try
        {
            string title = FilePick.Title(m);
            if (m.Folder)
            {
                using var d = new FolderBrowserDialog { Description = title, UseDescriptionForTitle = true, ShowNewFolderButton = false };
                if (d.ShowDialog(owner) != DialogResult.OK || string.IsNullOrEmpty(d.SelectedPath))
                {
                    Answer(core, FilePick.Reply("cancel", m.Id));
                    return;
                }
                if (!IsOurs(core.Source))
                    return;                             // the page went elsewhere while the dialog was open
                core.PostWebMessageAsJson(FilePick.Reply("folder", m.Id),
                    [env.CreateWebFileSystemDirectoryHandle(d.SelectedPath, CoreWebView2FileSystemHandlePermission.ReadOnly)]);
                Log.Info("a folder was chosen in Save Garage's own dialog");
            }
            else
            {
                using var d = new OpenFileDialog
                {
                    Title = title,
                    Filter = FilePick.Filter(m.Accept),
                    Multiselect = m.Multiple,
                    CheckFileExists = true,
                    DereferenceLinks = true,
                };
                if (d.ShowDialog(owner) != DialogResult.OK || d.FileNames.Length == 0)
                {
                    Answer(core, FilePick.Reply("cancel", m.Id));
                    return;
                }
                if (!IsOurs(core.Source))
                    return;
                var handles = d.FileNames
                    .Select(p => (object)env.CreateWebFileSystemFileHandle(p, CoreWebView2FileSystemHandlePermission.ReadOnly))
                    .ToList();
                core.PostWebMessageAsJson(FilePick.Reply("files", m.Id), handles);
                Log.Info($"{handles.Count} file(s) chosen in Save Garage's own dialog");
            }
        }
        catch (Exception e)
        {
            // the page tries the built-in chooser for this click instead
            Log.Info("Save Garage's own file dialog failed: " + e.GetType().Name + ": " + e.Message);
            Answer(core, FilePick.Reply("builtin", m.Id));
        }
        finally
        {
            choosing = false;
        }
    }

    private static void Answer(CoreWebView2 core, string json)
    {
        try { core.PostWebMessageAsJson(json); } catch (Exception) { }
    }

    /// <summary>Before quitting: leave the page, which runs its "unsaved edits" check. False when the person chose to
    /// stay. Afterwards the page is gone; Open() brings it back.</summary>
    public async Task<bool> LeavePageAsync()
    {
        if (!Ready || !shown)
            return true;
        leaving = new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
        try
        {
            view!.CoreWebView2.Navigate("about:blank");
            var done = await Task.WhenAny(leaving.Task, Task.Delay(TimeSpan.FromMinutes(10)));
            return done == leaving.Task && leaving.Task.Result;
        }
        catch (Exception e)
        {
            Log.Info("leaving the page: " + e.Message);
            return true;
        }
        finally
        {
            leaving = null;
        }
    }

    public static void OpenExternal(string uri)
    {
        if (!Uri.TryCreate(uri, UriKind.Absolute, out var u) || u.Scheme is not ("http" or "https" or "mailto"))
            return;
        try
        {
            Process.Start(new ProcessStartInfo(u.AbsoluteUri) { UseShellExecute = true });
        }
        catch (Exception e)
        {
            Log.Info("could not open a link in the browser: " + e.Message);
        }
    }

    public void Dispose()
    {
        try { view?.Dispose(); } catch (Exception) { }
        view = null;
    }
}
