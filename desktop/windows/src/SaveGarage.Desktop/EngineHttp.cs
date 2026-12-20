using System.Net;
using System.Net.Sockets;
using System.Text.Json;

namespace SaveGarage.Desktop;

/// <summary>The parts of GET /api/state the app uses.</summary>
internal sealed record EngineSnapshot(string Version, int JobId, string? JobKind, string? JobStatus, string? JobStage,
                                      int Files, int Total, bool UpdateRestarting, string? Shell)
{
    public bool JobRunning => JobStatus == "running";

    /// <summary>The engine is talking to the PS5 (it refuses to quit then: engine/app.py, /api/quit).</summary>
    public bool TalkingToConsole => JobRunning && JobStage is "console_connected" or "transferring";

    public static EngineSnapshot? Parse(string json)
    {
        try
        {
            using var doc = JsonDocument.Parse(json);
            var r = doc.RootElement;
            if (r.ValueKind != JsonValueKind.Object || !r.TryGetProperty("titles", out _) ||
                !r.TryGetProperty("version", out var v) || v.ValueKind != JsonValueKind.String)
                return null;
            string? Str(JsonElement e, string name) =>
                e.ValueKind == JsonValueKind.Object && e.TryGetProperty(name, out var x) && x.ValueKind == JsonValueKind.String ? x.GetString() : null;
            int Int(JsonElement e, string name) =>
                e.ValueKind == JsonValueKind.Object && e.TryGetProperty(name, out var x) && x.ValueKind == JsonValueKind.Number && x.TryGetInt32(out int i) ? i : 0;
            var job = r.TryGetProperty("job", out var j) ? j : default;
            var progress = job.ValueKind == JsonValueKind.Object && job.TryGetProperty("progress", out var p) ? p : default;
            var update = r.TryGetProperty("update", out var u) ? u : default;
            bool restarting = update.ValueKind == JsonValueKind.Object && update.TryGetProperty("restarting", out var rs) &&
                              rs.ValueKind == JsonValueKind.True;
            return new EngineSnapshot(v.GetString()!, Int(job, "id"), Str(job, "kind"), Str(job, "status"), Str(job, "stage"),
                                      Int(progress, "files"), Int(progress, "total"), restarting, Str(r, "shell"));
        }
        catch (JsonException)
        {
            return null;
        }
    }
}

/// <summary>
/// The window's HTTP to the engine: always straight to 127.0.0.1 (never through a proxy, never "localhost", which can
/// mean ::1 first), and for each check of GET /api/state what it got, so a start that waits can say why
/// (<see cref="StartWatch"/>). No Windows API in here: tested on Linux (desktop/windows/tests).
/// </summary>
internal static class EngineHttp
{
    public const string TokenHeader = "X-SaveGarage-Token";

    private static readonly HttpRequestOptionsKey<bool> ConnectedKey = new("SaveGarage.Connected");

    public static HttpClient NewClient() => new(new SocketsHttpHandler
    {
        UseProxy = false,                               // 127.0.0.1 only, never through a proxy (nor HTTP_PROXY)
        UseCookies = false,
        AllowAutoRedirect = false,
        ConnectTimeout = TimeSpan.FromSeconds(2),
        PooledConnectionLifetime = TimeSpan.FromSeconds(30),
        ConnectCallback = ConnectAsync,
    })
    { Timeout = Timeout.InfiniteTimeSpan };

    /// <summary>The connection for every request: to exactly the address in the request (127.0.0.1, where the engine
    /// listens), and it marks the request that made it as connected, so a check that times out says whether it got a
    /// connection at all.</summary>
    private static async ValueTask<Stream> ConnectAsync(SocketsHttpConnectionContext context, CancellationToken ct)
    {
        var address = IPAddress.TryParse(context.DnsEndPoint.Host, out var a) ? a : IPAddress.Loopback;
        var socket = new Socket(address.AddressFamily, SocketType.Stream, ProtocolType.Tcp) { NoDelay = true };
        try
        {
            await socket.ConnectAsync(new IPEndPoint(address, context.DnsEndPoint.Port), ct);
            context.InitialRequestMessage.Options.Set(ConnectedKey, true);
            return new NetworkStream(socket, ownsSocket: true);
        }
        catch
        {
            socket.Dispose();
            throw;
        }
    }

    /// <summary>GET /api/state with the token: the state, or null and what went wrong. fresh: on a new connection, so a
    /// timeout says whether it connected at all (the start-up checks). seen: called with a state that answered.</summary>
    public static async Task<(EngineSnapshot? Snapshot, EngineCheck Check)> CheckAsync(HttpClient http, Uri origin, string token,
        TimeSpan timeout, bool fresh, Action<EngineSnapshot>? seen = null, CancellationToken ct = default)
    {
        using var req = new HttpRequestMessage(HttpMethod.Get, new Uri(origin, "/api/state"));
        req.Headers.Add(TokenHeader, token);
        if (fresh)
            req.Headers.ConnectionClose = true;
        try
        {
            using var cts = CancellationTokenSource.CreateLinkedTokenSource(ct);
            cts.CancelAfter(timeout);
            using var r = await http.SendAsync(req, cts.Token);
            if (r.StatusCode != HttpStatusCode.OK)
                return (null, new EngineCheck(CheckResult.HttpStatus, true, (int)r.StatusCode));
            var snap = EngineSnapshot.Parse(await r.Content.ReadAsStringAsync(cts.Token));
            if (snap is null)
                return (null, new EngineCheck(CheckResult.NotEngine, true));
            seen?.Invoke(snap);
            return (snap, new EngineCheck(CheckResult.Answered, true));
        }
        catch (Exception e) when (!ct.IsCancellationRequested)
        {
            return (null, Classify(e, req.Options.TryGetValue(ConnectedKey, out bool c) && c));
        }
    }

    /// <summary>What a failed check ran into, from its exception.</summary>
    public static EngineCheck Classify(Exception e, bool connected)
    {
        // the check's own time limit, or ConnectTimeout (its inner exception can be the socket's "operation aborted")
        if (e is OperationCanceledException)
            return new EngineCheck(connected ? CheckResult.NoAnswer : CheckResult.ConnectTimeout, connected);
        for (var x = e; x is not null; x = x.InnerException)
        {
            if (x is SocketException se)
                return se.SocketErrorCode switch
                {
                    SocketError.ConnectionRefused => new EngineCheck(CheckResult.Refused, false),
                    SocketError.AccessDenied => new EngineCheck(CheckResult.Blocked, false),
                    SocketError.TimedOut => new EngineCheck(connected ? CheckResult.NoAnswer : CheckResult.ConnectTimeout, connected),
                    _ => new EngineCheck(CheckResult.Failed, connected, 0, $"{se.SocketErrorCode} ({se.ErrorCode})"),
                };
        }
        return new EngineCheck(CheckResult.Failed, connected, 0, e.GetBaseException().Message);
    }
}
