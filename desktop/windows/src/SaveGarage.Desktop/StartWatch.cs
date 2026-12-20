namespace SaveGarage.Desktop;

/// <summary>What one check of the engine (GET /api/state with the token) got.</summary>
internal enum CheckResult
{
    Answered,           // 200 with Save Garage's state
    Refused,            // nothing listens on the port (yet)
    Blocked,            // the connection was refused by this PC itself (WSAEACCES): a firewall, VPN or network tool
    ConnectTimeout,     // no connection in time
    NoAnswer,           // connected, but no answer in time
    HttpStatus,         // an answer, but not 200
    NotEngine,          // 200, but not Save Garage's state
    Failed,             // anything else (the connection reset, say)
}

internal readonly record struct EngineCheck(CheckResult Result, bool Connected, int Status = 0, string Detail = "")
{
    public string Describe(TimeSpan timeout) => Result switch
    {
        CheckResult.Answered => "answered",
        CheckResult.Refused => "connection refused (nothing listens on the port)",
        CheckResult.Blocked => "connection blocked by this PC (access denied: a firewall, VPN or network tool refuses connections to 127.0.0.1)",
        CheckResult.ConnectTimeout => "no connection within " + Seconds(timeout),
        CheckResult.NoAnswer => "connected, but no answer within " + Seconds(timeout),
        CheckResult.HttpStatus => "HTTP " + Status + (Status == 403 ? " (refused: not this session's engine, or the token didn't match)" : ""),
        CheckResult.NotEngine => "an answer that isn't Save Garage's state",
        _ => "failed: " + (Detail.Length == 0 ? "unknown error" : Detail),
    };

    private static string Seconds(TimeSpan t) => $"{t.TotalSeconds:0} s";
}

/// <summary>How the engine's start is going, as the window sees it.</summary>
internal enum StartVerdict
{
    Waiting,
    Unreachable,        // the engine says its server runs, but this window gets no answer from it
    Stalled,            // the engine hasn't opened its address, nor said what it is doing, for a long time
    TimedOut,           // StartLimit is up
}

/// <summary>
/// The engine's start as the window sees it: what the engine printed ("Save Garage running: http://127.0.0.1:port" once
/// its server listens; "Save Garage: ..." from the update step while it installs) and what each check of /api/state
/// got. It says when waiting longer is pointless, and why, in words for the log (desktop.log), so a start that hangs
/// names the step it hangs at (1.56.0, Discord, 10 Dec 2026: four minutes of "Starting Save Garage…", then a timeout,
/// and a log without a word from the engine). No Windows API in here: it is tested on Linux (desktop/windows/tests).
/// </summary>
internal sealed class StartWatch
{
    /// <summary>An update installed at start-up copies files and waits up to 90 s for the new version (bootstrap.py).</summary>
    public static readonly TimeSpan StartLimit = TimeSpan.FromMinutes(4);

    /// <summary>The engine's server listens, but no check got an answer for this long: something between the window and
    /// the engine (a firewall, VPN or network tool), or an engine stuck while it answers.</summary>
    public static readonly TimeSpan UnreachableAfter = TimeSpan.FromSeconds(30);

    /// <summary>No address and no word from the update step for this long: the engine is stuck before its server.</summary>
    public static readonly TimeSpan StalledAfter = TimeSpan.FromSeconds(90);

    /// <summary>A check before the server listens: a quick one. Afterwards the first answer may take longer (a slow
    /// disk, an antivirus reading every file the first time), so it isn't cut short.</summary>
    public static readonly TimeSpan QuickCheck = TimeSpan.FromSeconds(2);
    public static readonly TimeSpan PatientCheck = TimeSpan.FromSeconds(8);

    private const string Running = "Save Garage running: ";
    private const string Progress = "Save Garage: ";
    private static readonly TimeSpan[] LogTimes = [TimeSpan.FromSeconds(10), TimeSpan.FromSeconds(30), TimeSpan.FromSeconds(60)];

    private readonly object gate = new();
    private readonly int port;
    private readonly Dictionary<CheckResult, int> counts = [];
    private int logged;
    private TimeSpan nextLog = LogTimes[0];

    public StartWatch(int port)
    {
        this.port = port;
    }

    /// <summary>When the engine said its server runs (since the last word from the update step), or null.</summary>
    public TimeSpan? ListeningAt { get; private set; }
    public string? ListeningUrl { get; private set; }

    /// <summary>The engine said it runs on another port than the one it was given (it never should).</summary>
    public bool OtherPort { get; private set; }

    public TimeSpan? ProgressAt { get; private set; }
    public string? ProgressLine { get; private set; }
    public TimeSpan? LastLineAt { get; private set; }
    public EngineCheck? Last { get; private set; }
    public TimeSpan LastTimeout { get; private set; } = QuickCheck;
    public int Checks { get; private set; }

    public TimeSpan CheckTimeout
    {
        get { lock (gate) return ListeningAt is null ? QuickCheck : PatientCheck; }
    }

    /// <summary>A line the engine printed, at `at` since it was started.</summary>
    public void Line(string line, TimeSpan at)
    {
        lock (gate)
        {
            LastLineAt = at;
            if (line.StartsWith(Running, StringComparison.Ordinal))
            {
                ListeningAt = at;
                ListeningUrl = line[Running.Length..].Trim();
                OtherPort = Uri.TryCreate(ListeningUrl, UriKind.Absolute, out var u) && u.Port != port;
            }
            else if (line.StartsWith(Progress, StringComparison.Ordinal))
            {
                // the update step at work (installing, putting the old version back, starting the new one): whatever
                // listened before may be gone, and the new version says so again when it runs
                ProgressAt = at;
                ProgressLine = line[Progress.Length..].Trim();
                ListeningAt = null;
            }
        }
    }

    public void Checked(EngineCheck check, TimeSpan timeout)
    {
        lock (gate)
        {
            Last = check;
            LastTimeout = timeout;
            Checks++;
            counts[check.Result] = counts.GetValueOrDefault(check.Result) + 1;
        }
    }

    /// <summary>What to do at `now` since the start. `shown`: a verdict the window already shows (it keeps waiting
    /// behind it), so only a different one counts.</summary>
    public StartVerdict Verdict(TimeSpan now, StartVerdict shown = StartVerdict.Waiting)
    {
        lock (gate)
        {
            if (now >= StartLimit)
                return StartVerdict.TimedOut;
            var v = StartVerdict.Waiting;
            if (ListeningAt is TimeSpan l && now - l >= UnreachableAfter)
                v = StartVerdict.Unreachable;
            else if (ListeningAt is null && now >= StalledAfter && (ProgressAt is not TimeSpan p || now - p >= StalledAfter))
                v = StartVerdict.Stalled;
            return v == shown ? StartVerdict.Waiting : v;
        }
    }

    /// <summary>Whether to write Describe to the log now: at 10, 30 and 60 s, then every minute.</summary>
    public bool ShouldLog(TimeSpan now)
    {
        lock (gate)
        {
            if (now < nextLog)
                return false;
            logged++;
            nextLog = logged < LogTimes.Length ? LogTimes[logged] : now + TimeSpan.FromSeconds(60);
            return true;
        }
    }

    /// <summary>One line for the log and the details box: how long, what the engine said, what the checks got.</summary>
    public string Describe(TimeSpan now)
    {
        lock (gate)
        {
            string engine;
            if (ListeningAt is TimeSpan l)
                engine = $"the engine says it runs at {ListeningUrl} (for {Secs(now - l)})" +
                         (OtherPort ? $", not on port {port} it was given" : "");
            else if (ProgressAt is TimeSpan p)
                engine = $"the engine hasn't opened its address yet; its update step said \"{Clip(ProgressLine)}\" at {Secs(p)}";
            else if (LastLineAt is TimeSpan t)
                engine = $"the engine hasn't opened its address yet (it last printed something at {Secs(t)})";
            else
                engine = "the engine hasn't printed anything yet";
            string checks = Checks == 0 ? "no check yet" :
                $"{Checks} checks of 127.0.0.1:{port}, the last: {Last!.Value.Describe(LastTimeout)}" +
                (counts.Count > 1 ? " (" + string.Join(", ", counts.OrderByDescending(c => c.Value).Select(c => $"{Name(c.Key)} {c.Value}")) + ")" : "");
            return $"waiting for the engine, {Secs(now)}: {engine}; {checks}";
        }
    }

    private static string Name(CheckResult r) => r switch
    {
        CheckResult.Refused => "refused",
        CheckResult.Blocked => "blocked",
        CheckResult.ConnectTimeout => "no connection",
        CheckResult.NoAnswer => "no answer",
        CheckResult.HttpStatus => "HTTP error",
        CheckResult.NotEngine => "not Save Garage",
        CheckResult.Answered => "answered",
        _ => "failed",
    };

    private static string Secs(TimeSpan t) => $"{t.TotalSeconds:0} s";

    private static string Clip(string? s) => s is null ? "" : s.Length <= 80 ? s : s[..80] + "…";
}
