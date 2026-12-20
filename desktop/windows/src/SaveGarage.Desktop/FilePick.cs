using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace SaveGarage.Desktop;

/// <summary>A message from the page's file chooser script (Assets/filepick.js): <c>open</c> asks for the app's Open
/// dialog, <c>ready</c> and <c>notready</c> answer the load-time check, <c>broken</c> says a chosen file didn't read.</summary>
internal sealed record PickMessage(string Kind, int Id, bool Folder, bool Multiple, string Accept, string Title, string Why);

/// <summary>
/// The page's file and folder choosers through the app's own Windows dialog (WebHost shows it). WebView2's built-in
/// chooser opens nothing in some setups (Save Garage run as administrator: WebView2 doesn't support running elevated),
/// so the page asks the app (filepick.js), the app shows the Open dialog and hands the choice over as file system
/// handles. What here has no Windows API in it, so tests/ShellTests checks it on Linux.
/// </summary>
internal static partial class FilePick
{
    /// <summary>What the check file holds: the page reads it back through a handle before it uses the app's dialog.</summary>
    public const string CheckText = "Save Garage";

    /// <summary>The page's message, or null when it isn't one of the chooser's.</summary>
    public static PickMessage? Parse(string? json)
    {
        if (string.IsNullOrEmpty(json) || json.Length > 4096)
            return null;
        try
        {
            using var doc = JsonDocument.Parse(json);
            var r = doc.RootElement;
            if (r.ValueKind != JsonValueKind.Object || !r.TryGetProperty("sgPick", out var k) || k.ValueKind != JsonValueKind.String)
                return null;
            string kind = k.GetString()!;
            if (kind is not ("open" or "ready" or "notready" or "broken"))
                return null;
            int id = r.TryGetProperty("id", out var i) && i.ValueKind == JsonValueKind.Number && i.TryGetInt32(out int n) ? n : 0;
            if (kind == "open" && id <= 0)
                return null;
            bool Flag(string name) => r.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.True;
            string Text(string name, int max) =>
                r.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.String ? Clean(v.GetString()!, max) : "";
            return new PickMessage(kind, id, Flag("folder"), Flag("multiple"), Text("accept", 400), Text("title", 120), Text("why", 300));
        }
        catch (JsonException)
        {
            return null;
        }
    }

    /// <summary>The app's answer to the page.</summary>
    public static string Reply(string kind, int id = 0) =>
        JsonSerializer.Serialize(new Dictionary<string, object> { ["sgPick"] = kind, ["id"] = id });

    /// <summary>The dialog's title: what the page's button says, else what it does.</summary>
    public static string Title(PickMessage m) =>
        m.Title.Length > 0 ? m.Title : m.Folder ? "Choose a folder" : m.Multiple ? "Choose files" : "Choose a file";

    private static readonly Dictionary<string, string[]> Types = new(StringComparer.OrdinalIgnoreCase)
    {
        ["application/json"] = [".json"],
        ["application/zip"] = [".zip"],
        ["application/x-zip-compressed"] = [".zip"],
        ["image/png"] = [".png"],
        ["image/jpeg"] = [".jpg", ".jpeg"],
        ["image/webp"] = [".webp"],
        ["image/gif"] = [".gif"],
        ["image/bmp"] = [".bmp"],
        ["image/*"] = [".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"],
        ["text/plain"] = [".txt"],
    };

    private static readonly HashSet<string> Pictures = new(StringComparer.OrdinalIgnoreCase) { ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp" };

    /// <summary>The Open dialog's Filter for an input's accept: the types it names first, then All files, as the built-in
    /// chooser offers them. No accept, or none known: All files only.</summary>
    public static string Filter(string? accept)
    {
        var exts = new List<string>();
        foreach (var raw in (accept ?? "").Split(','))
        {
            string t = raw.Trim().ToLowerInvariant();
            IEnumerable<string> add = Ext().IsMatch(t) ? [t] : Types.TryGetValue(t, out var known) ? known : [];
            foreach (var e in add)
                if (!exts.Contains(e))
                    exts.Add(e);
        }
        const string all = "All files (*.*)|*.*";
        if (exts.Count == 0)
            return all;
        string pattern = string.Join(";", exts.Select(e => "*" + e));
        string name = exts.All(Pictures.Contains) ? "Pictures" : "Files";
        return $"{name} ({pattern})|{pattern}|{all}";
    }

    [GeneratedRegex(@"^\.[a-z0-9]{1,10}$")]
    private static partial Regex Ext();

    // one line, no control characters, no '|' (the Filter's separator), at most max characters
    private static string Clean(string s, int max)
    {
        var b = new StringBuilder(Math.Min(s.Length, max));
        foreach (char c in s)
        {
            if (b.Length >= max)
                break;
            b.Append(char.IsControl(c) || c == '|' ? ' ' : c);
        }
        return b.ToString().Trim();
    }
}
