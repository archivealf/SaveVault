using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace SaveGarage.Desktop;

/// <summary>Why the engine isn't available, worded for the person using the app. Details is the tail of what the
/// engine printed (a Python traceback, say), for the details box and bug reports.</summary>
internal sealed class EngineProblem(string title, string message, string details = "", bool canRetry = true) : Exception(message)
{
    public string Title { get; } = title;
    public string Details { get; } = details;
    public bool CanRetry { get; } = canRetry;

    /// <summary>Unreachable or Stalled: the engine still runs and the window keeps waiting for it behind the message
    /// (Engine.KeepWaitingAsync). Null: the engine has been stopped.</summary>
    public StartVerdict? Slow { get; init; }
}

/// <summary>How a wait for the engine ended.</summary>
internal enum StartOutcome
{
    Ready,
    Exited,
    PortTaken,
    TimedOut,
    Unreachable,
    Stalled,
}

/// <summary>
/// The bundled engine (app\python\python.exe app\engine\main.py), run hidden as a child of this program on 127.0.0.1,
/// on a port kept between runs (random the first time), with a per-session token. Everything it starts lives in a job
/// object, so it all ends with this program. The engine's own updater keeps working: it installs into app\ and
/// restarts the engine, which this class sees as the first process ending while a new one, in the same job, takes over
/// the same port.
/// </summary>
internal sealed class Engine : IDisposable
{
    public const string TokenHeader = EngineHttp.TokenHeader;
    public const int ZipPort = 7283;                    // the port the zip/web version listens on (engine/app.py)

    /// <summary>Said on every message about a start that didn't work: people ask (Discord, 10 Dec 2026).</summary>
    public const string NoPython = "You don't need to install Python: Save Garage has its own.";

    private readonly AppLayout layout;
    private readonly LogFile engineLog = new(Path.Combine(AppLayout.LogDir, "engine.log"));
    private readonly HttpClient http;
    private readonly Queue<string> tail = new();
    private readonly object tailGate = new();
    private JobObject? job;
    private Process? process;
    private bool jobWorks;
    private Stopwatch launched = new();
    private StartWatch watch = new(0);

    public Engine(AppLayout layout, string shellVersion)
    {
        this.layout = layout;
        ShellVersion = shellVersion;
        http = EngineHttp.NewClient();
    }

    public string ShellVersion { get; }
    public int Port { get; private set; }
    public string Token { get; private set; } = NewToken();
    public string? Version { get; private set; }

    /// <summary>Whether the engine refuses requests without the token (an engine with engine-desktop-shell.patch).</summary>
    public bool TokenEnforced { get; private set; }

    /// <summary>Lines the engine prints while it starts ("installing 1.37.0 ..."), for the start-up screen.</summary>
    public event Action<string>? Progress;

    public Uri Origin => new($"http://127.0.0.1:{Port}");

    /// <summary>The address that opens the page with this session's token: the engine sets the session cookie and
    /// sends the page on to "/". Never logged.</summary>
    public Uri SessionUri => new($"http://127.0.0.1:{Port}/?sg_token={Token}");

    /// <summary>The process this program started has ended (for an update restart, another one carries on).</summary>
    public bool FirstProcessExited => process is { HasExited: true };

    public int? FirstExitCode => process is { HasExited: true } p ? p.ExitCode : null;

    /// <summary>Whether any engine process still runs.</summary>
    public bool AnyAlive
    {
        get
        {
            int n = jobWorks && job is not null ? job.ActiveProcesses : -1;
            if (n >= 0)
                return n > 0;
            return process is { HasExited: false };
        }
    }

    /// <summary>True when the job object tracks the engine's processes (false where Windows, or Wine, refuses).</summary>
    public bool Tracked => jobWorks;

    public string Tail(int lines = 40)
    {
        lock (tailGate)
            return string.Join("\r\n", tail.Skip(Math.Max(0, tail.Count - lines)));
    }

    private static string NewToken() =>
        Convert.ToBase64String(RandomNumberGenerator.GetBytes(32)).TrimEnd('=').Replace('+', '-').Replace('/', '_');

    private static int FreePort()
    {
        var l = new TcpListener(IPAddress.Loopback, 0);
        l.Start();
        int port = ((IPEndPoint)l.LocalEndpoint).Port;
        l.Stop();
        return port;
    }

    /// <summary>The engine's port: the one from last time while it's free, so the page keeps its address and with it
    /// what it saved (localStorage belongs to the address, port included: the language, the Support question's "asked
    /// for this version"); otherwise a new free one, kept from then on. Never 7283 (the zip version's), nor avoid (a
    /// port that was taken before the engine could use it).</summary>
    private static int ChoosePort(int? avoid)
    {
        int saved = SavedPort();
        if (saved is > 1024 and < 65536 && saved != ZipPort && saved != avoid && PortFree(saved))
        {
            Log.Info($"port {saved}, as last time");
            return saved;
        }
        int port, tries = 0;
        do
            port = FreePort();
        while ((port == ZipPort || port == avoid) && ++tries < 5);
        Log.Info(saved == 0 ? $"port {port}, new" : $"port {port}, new: the one from last time ({saved}) isn't free");
        try
        {
            Directory.CreateDirectory(AppLayout.ShellDir);
            File.WriteAllText(AppLayout.PortFile, JsonSerializer.Serialize(new { port }));
        }
        catch (Exception e)
        {
            Log.Info("could not keep the port for next time: " + e.Message);
        }
        return port;
    }

    private static int SavedPort()
    {
        try
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(AppLayout.PortFile));
            return doc.RootElement.ValueKind == JsonValueKind.Object && doc.RootElement.TryGetProperty("port", out var p) &&
                   p.ValueKind == JsonValueKind.Number && p.TryGetInt32(out int n) ? n : 0;
        }
        catch (Exception)
        {
            return 0;                                   // none yet (the first run), or unreadable: a new one
        }
    }

    /// <summary>Whether nothing holds 127.0.0.1:port: a plain bind, without SO_REUSEADDR. The engine's server binds
    /// with SO_REUSEADDR, which on Windows also succeeds on a port another program of the same user listens on, so
    /// the engine starting proves nothing. Old connections from the last run winding down (TIME_WAIT) don't stop a
    /// plain bind on Windows (nor under Wine).</summary>
    private static bool PortFree(int port)
    {
        try
        {
            var l = new TcpListener(IPAddress.Loopback, port);
            l.Start();
            l.Stop();
            return true;
        }
        catch (SocketException)
        {
            return false;                               // in use (10048), or a port Windows keeps back (10013: Hyper-V's excluded ranges)
        }
    }

    // ------------------------------------------------------------------ start
    public async Task StartAsync(CancellationToken ct)
    {
        layout.RepairInterruptedUpdate();
        if (layout.Missing() is string missing)
            throw new EngineProblem("Save Garage is incomplete",
                "A file the engine needs isn't there, so Save Garage can't start. Install Save Garage again " +
                "(your saves and settings are kept).", "Missing: " + missing, canRetry: false);
        for (int attempt = 1; ; attempt++)
        {
            Port = ChoosePort(attempt == 1 ? null : Port);
            Token = NewToken();
            Launch();
            var outcome = await WaitReadyAsync(StartVerdict.Waiting, ct);
            if (outcome == StartOutcome.Ready)
            {
                await ReadyAsync(ct);
                return;
            }
            if (outcome is StartOutcome.Unreachable or StartOutcome.Stalled)
                throw SlowProblem(outcome);             // the engine keeps running: the window keeps waiting behind the message
            KillAll();
            if (outcome == StartOutcome.PortTaken && attempt < 3)
            {
                Log.Info($"port {Port} was taken before the engine could use it; trying another");
                continue;
            }
            throw FailProblem(outcome);
        }
    }

    /// <summary>After a Slow problem: wait on for the same engine, until it answers (returns), ends or times out
    /// (EngineProblem, and it is stopped), or gets slow another way (EngineProblem with Slow, still running).</summary>
    public async Task KeepWaitingAsync(StartVerdict shown, CancellationToken ct)
    {
        var outcome = await WaitReadyAsync(shown, ct);
        if (outcome == StartOutcome.Ready)
        {
            Log.Info("the engine answers after all");
            await ReadyAsync(ct);
            return;
        }
        if (outcome is StartOutcome.Unreachable or StartOutcome.Stalled)
            throw SlowProblem(outcome);
        KillAll();
        throw FailProblem(outcome);
    }

    private async Task ReadyAsync(CancellationToken ct)
    {
        await CheckTokenAsync(ct);
        Log.Info($"engine {Version} ready on port {Port} after {launched.Elapsed.TotalSeconds:0.0} s (token {(TokenEnforced ? "enforced" : "not enforced: an engine without the desktop patch")}, " +
                 $"processes {(jobWorks ? "tracked in a job object" : "not tracked: no job object")})");
    }

    /// <summary>What the start is doing now, for the details box and the log.</summary>
    public string StartDiagnosis => watch.Describe(launched.Elapsed);

    private EngineProblem SlowProblem(StartOutcome outcome)
    {
        string diagnosis = StartDiagnosis;
        Log.Info(diagnosis);
        LogTail();
        string details = diagnosis + "\r\n\r\n" + Tail();
        if (outcome == StartOutcome.Unreachable)
        {
            string why = watch.Last?.Result == CheckResult.Blocked
                ? "Windows refuses this window's connection to it, so a firewall, VPN or network tool on this PC is blocking connections inside the computer. "
                : "Something on this PC may be blocking connections inside the computer (often a VPN, a firewall or a network booster such as ExitLag, NoPing, or a Killer or GameFirst network app), or the engine is stuck. ";
            return new EngineProblem("Save Garage can't reach its engine",
                $"Its engine started and runs at 127.0.0.1:{Port}, but this window gets no answer from it. " + why +
                "Click Open in your browser to try Save Garage there, or turn that program off and click Try again. " + NoPython, details)
            { Slow = StartVerdict.Unreachable };
        }
        return new EngineProblem("Save Garage is taking long to start",
            $"Its engine has been starting for {launched.Elapsed.TotalSeconds:0} seconds and hasn't opened its page yet. Keep waiting, " +
            "or click Try again. If it keeps happening, restart your computer; if that doesn't help, click Open the log folder and share " +
            "desktop.log and engine.log in Save Garage's Discord. " + NoPython, details)
        { Slow = StartVerdict.Stalled };
    }

    private EngineProblem FailProblem(StartOutcome outcome)
    {
        if (outcome != StartOutcome.TimedOut)
        {
            LogTail();
            return ExitProblem();
        }
        string diagnosis = StartDiagnosis;
        Log.Info(diagnosis);
        LogTail();
        return new EngineProblem("Save Garage didn't start",
            "Its engine didn't answer within 4 minutes. Try again; if it keeps happening, restart your computer. If that doesn't " +
            "help, click Open the log folder and share desktop.log and engine.log in Save Garage's Discord. " + NoPython,
            diagnosis + "\r\n\r\n" + Tail());
    }

    /// <summary>The engine's last lines into desktop.log too: the log people share is that one, and until 1.57.0 it held
    /// no word from the engine (that is in engine.log).</summary>
    private void LogTail()
    {
        string t = Tail(15);
        Log.Info(t.Length == 0 ? "the engine printed nothing" : "the engine's last lines:\r\n    " + t.Replace("\r\n", "\r\n    "));
    }

    private EngineProblem ExitProblem()
    {
        int code = FirstExitCode ?? -1;
        string log = Tail();
        string message = $"Its engine stopped while starting (exit code {code}).";
        if (log.Contains("still installing an update"))
            message = "Another start of Save Garage is still installing an update. Wait a minute, then try again.";
        else if (log.Contains("Close it, then start this again") || log.Contains("another Save Garage still runs"))
            message = "An update didn't finish and another copy of Save Garage still runs. Close it, then try again.";
        else if ((uint)code == 0xC0000135)
            message = "Windows couldn't load a part the engine needs (a missing DLL). Install the latest Windows updates, then try again.";
        else if ((uint)code == 0xC0000005)
            message = "Its engine crashed while starting. Try again; your antivirus may be blocking Save Garage's files.";
        return new EngineProblem("Save Garage couldn't start", message, log);
    }

    private void Launch()
    {
        var psi = new ProcessStartInfo(layout.Python)
        {
            UseShellExecute = false,
            CreateNoWindow = true,                      // no console window
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8,
            StandardErrorEncoding = Encoding.UTF8,
            // not inside app\: the updater moves app\engine aside while it installs, and Windows can't move the
            // folder a process is working in
            WorkingDirectory = layout.InstallDir,
        };
        psi.ArgumentList.Add("-u");
        psi.ArgumentList.Add(layout.MainPy);
        var env = psi.Environment;
        foreach (var key in env.Keys.ToList())
            if (key.StartsWith("PYTHON", StringComparison.OrdinalIgnoreCase))
                env.Remove(key);                        // a PYTHONHOME or PYTHONPATH of another Python must not leak in
        env.Remove("SAVEGARAGE_HOST");                  // always this computer only
        env.Remove("SAVEGARAGE_ALLOW");
        env.Remove("SAVEGARAGE_UPDATE_TRIAL");
        env["SAVEGARAGE_DESKTOP"] = "1";                // the per-user data folder, Quit, the in-app updater
        env["SAVEGARAGE_NO_BROWSER"] = "1";             // this program shows the page
        env["SAVEGARAGE_PORT"] = Port.ToString();
        env["SAVEGARAGE_TOKEN"] = Token;
        env["SAVEGARAGE_SHELL"] = "windows/" + ShellVersion;
        env["PYTHONIOENCODING"] = "utf-8";
        env["PYTHONUNBUFFERED"] = "1";

        lock (tailGate)
            tail.Clear();
        watch = new StartWatch(Port);
        launched = Stopwatch.StartNew();
        job?.Dispose();
        job = null;
        jobWorks = false;
        try
        {
            job = new JobObject();
        }
        catch (Exception e)
        {
            Log.Info("no job object: " + e.Message);
        }
        var p = new Process { StartInfo = psi, EnableRaisingEvents = true };
        p.OutputDataReceived += (_, e) => OnLine(e.Data);
        p.ErrorDataReceived += (_, e) => OnLine(e.Data);
        Log.Info($"starting the engine: {layout.Python} -u {layout.MainPy} (port {Port})");
        try
        {
            p.Start();
        }
        catch (Exception e)
        {
            throw new EngineProblem("Save Garage couldn't start",
                "Windows didn't let Save Garage start its engine. If your antivirus blocked it, allow Save Garage and try again.",
                e.Message + "\r\n" + layout.Python);
        }
        process = p;
        if (job is not null)
        {
            try
            {
                job.Add(p);
                jobWorks = job.ActiveProcesses >= 0;
            }
            catch (Exception e)
            {
                Log.Info("the engine is not in the job object: " + e.Message);
            }
        }
        p.BeginOutputReadLine();
        p.BeginErrorReadLine();
    }

    private void OnLine(string? line)
    {
        if (line is null)
            return;
        engineLog.Write(line);
        watch.Line(line, launched.Elapsed);
        lock (tailGate)
        {
            tail.Enqueue(line);
            while (tail.Count > 300)
                tail.Dequeue();
        }
        if (line.StartsWith("Save Garage: ", StringComparison.Ordinal))
            Progress?.Invoke(line["Save Garage: ".Length..]);
    }

    /// <summary>Check /api/state until it answers (Ready), the engine ends (Exited, or PortTaken when the port was taken),
    /// StartWatch.StartLimit is up (TimedOut), or the start is slow in a way other than `shown` (Unreachable, Stalled).</summary>
    private async Task<StartOutcome> WaitReadyAsync(StartVerdict shown, CancellationToken ct)
    {
        TimeSpan? firstGone = null;
        while (true)
        {
            ct.ThrowIfCancellationRequested();
            var timeout = watch.CheckTimeout;
            var (snap, check) = await CheckAsync(timeout, fresh: true, ct);
            watch.Checked(check, timeout);
            if (snap is not null)
                return StartOutcome.Ready;
            var now = launched.Elapsed;
            if (FirstProcessExited)
            {
                firstGone ??= now;
                // the bootstrap can start the engine again in a new process and end the first one (a cut-short update
                // put back, or another start that installed one): the job says whether one carries on. Without the job
                // object, give a process that ended cleanly a minute to show up on the port.
                bool carriesOn = jobWorks ? AnyAlive : FirstExitCode == 0 && now - firstGone < TimeSpan.FromSeconds(60);
                if (!carriesOn)
                {
                    await Task.Delay(300, CancellationToken.None);       // the last lines of output
                    string t = Tail(80);
                    bool portTaken = t.Contains("10048") || t.Contains("Address already in use") || t.Contains("10013");
                    return portTaken ? StartOutcome.PortTaken : StartOutcome.Exited;
                }
            }
            switch (watch.Verdict(now, shown))
            {
                case StartVerdict.TimedOut:
                    return StartOutcome.TimedOut;
                case StartVerdict.Unreachable:
                    return StartOutcome.Unreachable;
                case StartVerdict.Stalled:
                    return StartOutcome.Stalled;
            }
            if (watch.ShouldLog(now))
                Log.Info(watch.Describe(now));             // what it waits for, at 10, 30, 60 s, then every minute
            await Task.Delay(250, ct);
        }
    }

    private async Task CheckTokenAsync(CancellationToken ct)
    {
        try
        {
            using var req = new HttpRequestMessage(HttpMethod.Get, new Uri(Origin, "/api/state"));
            using var cts = CancellationTokenSource.CreateLinkedTokenSource(ct);
            cts.CancelAfter(TimeSpan.FromSeconds(3));
            using var r = await http.SendAsync(req, cts.Token);
            TokenEnforced = r.StatusCode == HttpStatusCode.Forbidden;
        }
        catch (Exception)
        {
            TokenEnforced = false;
        }
    }

    // ------------------------------------------------------------------ talking to it
    /// <summary>GET /api/state with the token, or null when it doesn't answer (in time).</summary>
    public async Task<EngineSnapshot?> PollAsync(TimeSpan timeout, CancellationToken ct = default) =>
        (await CheckAsync(timeout, fresh: false, ct)).Snapshot;

    private Task<(EngineSnapshot? Snapshot, EngineCheck Check)> CheckAsync(TimeSpan timeout, bool fresh, CancellationToken ct) =>
        EngineHttp.CheckAsync(http, Origin, Token, timeout, fresh, snap => Version = snap.Version, ct);

    private async Task<HttpStatusCode?> PostAsync(string path, TimeSpan timeout)
    {
        try
        {
            using var req = new HttpRequestMessage(HttpMethod.Post, new Uri(Origin, path))
            {
                Content = new StringContent("{}", Encoding.UTF8, "application/json"),
            };
            req.Headers.Add(TokenHeader, Token);
            using var cts = new CancellationTokenSource(timeout);
            using var r = await http.SendAsync(req, cts.Token);
            return r.StatusCode;
        }
        catch (Exception)
        {
            return null;
        }
    }

    // ------------------------------------------------------------------ stopping
    /// <summary>Ask the engine to quit (POST /api/quit), wait for every process to end, and end what is left.
    /// Returns false, and leaves it running, when the engine refuses because it is talking to the PS5.</summary>
    public async Task<bool> StopAsync(TimeSpan grace)
    {
        if (process is null || !AnyAlive)
            return true;
        var status = await PostAsync("/api/quit", TimeSpan.FromSeconds(5));
        if (status == HttpStatusCode.Conflict)
            return false;
        var clock = Stopwatch.StartNew();
        while (AnyAlive && clock.Elapsed < grace)
            await Task.Delay(100);
        if (AnyAlive)
        {
            Log.Info($"the engine didn't stop within {grace.TotalSeconds:0} s of /api/quit ({status?.ToString() ?? "no answer"}); ending it");
            KillAll();
        }
        else
        {
            Log.Info("the engine stopped");
        }
        return true;
    }

    /// <summary>End every engine process now.</summary>
    public void KillAll()
    {
        try
        {
            if (jobWorks && job is not null)
                job.Terminate(1);
            if (process is { HasExited: false } p)
                p.Kill(entireProcessTree: true);
        }
        catch (Exception e)
        {
            Log.Info("ending the engine: " + e.Message);
        }
    }

    /// <summary>Is the zip/web version of Save Garage (port 7283, started with Start Save Garage.bat) running?</summary>
    public async Task<bool> ZipVersionRunningAsync()
    {
        try
        {
            using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(1.5));
            using var r = await http.GetAsync($"http://127.0.0.1:{ZipPort}/api/state", cts.Token);
            return r.StatusCode == HttpStatusCode.OK && EngineSnapshot.Parse(await r.Content.ReadAsStringAsync(cts.Token)) is not null;
        }
        catch (Exception)
        {
            return false;
        }
    }

    /// <summary>Ask the zip version to quit, as its Quit button does. False when it refuses (talking to the PS5) or stays.</summary>
    public async Task<bool> StopZipVersionAsync()
    {
        try
        {
            using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(5));
            using var r = await http.PostAsync($"http://127.0.0.1:{ZipPort}/api/quit",
                                               new StringContent("{}", Encoding.UTF8, "application/json"), cts.Token);
            if (r.StatusCode != HttpStatusCode.OK)
                return false;
        }
        catch (Exception)
        {
            return false;
        }
        for (int i = 0; i < 50; i++)
        {
            await Task.Delay(200);
            if (!await ZipVersionRunningAsync())
                return true;
        }
        return false;
    }

    public void Dispose()
    {
        KillAll();
        job?.Dispose();
        http.Dispose();
    }
}
