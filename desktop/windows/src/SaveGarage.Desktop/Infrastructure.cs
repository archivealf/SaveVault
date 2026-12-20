using System.Text;
using System.Text.Json;

namespace SaveGarage.Desktop;

/// <summary>A log file in the logs folder, kept under about 1 MB (the previous part is kept as .1). Lines hold no
/// tokens and no save data: the app's own events, and what the engine prints (versions, the address, errors).</summary>
internal sealed class LogFile
{
    private const long MaxBytes = 1 << 20;
    private static readonly Encoding Utf8 = new UTF8Encoding(false);
    private readonly string path;
    private readonly object gate = new();

    public LogFile(string path)
    {
        this.path = path;
    }

    public string Path => path;

    public void Write(string line)
    {
        lock (gate)
        {
            try
            {
                Directory.CreateDirectory(System.IO.Path.GetDirectoryName(path)!);
                var info = new FileInfo(path);
                if (info.Exists && info.Length > MaxBytes)
                    File.Move(path, path + ".1", overwrite: true);
                File.AppendAllText(path, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff ") + line + "\r\n", Utf8);
            }
            catch (Exception)
            {
                // a log that can't be written never stops the app
            }
        }
    }
}

internal static class Log
{
    public static readonly LogFile Shell = new(System.IO.Path.Combine(AppLayout.LogDir, "desktop.log"));

    public static void Info(string message) => Shell.Write(message);
}

/// <summary>Where everything is. The program sits in its install folder next to app\, which is the Windows zip's app
/// folder unchanged (engine, ui, vendor, docs, the bundled Python, build.json); the engine's in-app updater replaces
/// what is in app\. The data folder is the one the engine uses in desktop mode.</summary>
internal sealed class AppLayout
{
    private AppLayout(string installDir)
    {
        InstallDir = installDir;
    }

    public string InstallDir { get; }
    public string AppDir => System.IO.Path.Combine(InstallDir, "app");
    public string Python => System.IO.Path.Combine(AppDir, "python", "python.exe");
    public string MainPy => System.IO.Path.Combine(AppDir, "engine", "main.py");

    /// <summary>%LOCALAPPDATA%\SaveGarage: the engine's saves, backups, pairings, settings and update files.</summary>
    public static string DataDir =>
        System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SaveGarage");

    /// <summary>The desktop app's own files, inside the engine's data folder: logs, window placement, the engine's port,
    /// the web view's profile.</summary>
    public static string ShellDir => System.IO.Path.Combine(DataDir, "desktop");
    public static string LogDir => System.IO.Path.Combine(ShellDir, "logs");
    public static string WebViewDir => System.IO.Path.Combine(ShellDir, "webview2");

    /// <summary>The engine's port, kept between runs (Engine.ChoosePort).</summary>
    public static string PortFile => System.IO.Path.Combine(ShellDir, "port.json");

    /// <summary>The program's folder. SAVEGARAGE_DESKTOP_HOME (a folder holding app\) replaces it, for development.</summary>
    public static AppLayout Find()
    {
        var home = Environment.GetEnvironmentVariable("SAVEGARAGE_DESKTOP_HOME");
        var dir = !string.IsNullOrWhiteSpace(home) && Directory.Exists(home) ? home : AppContext.BaseDirectory;
        return new AppLayout(System.IO.Path.GetFullPath(dir.TrimEnd('\\', '/')));
    }

    /// <summary>An update cut short at the wrong moment can leave app\engine in the updater's backup. Put it back, as
    /// "Start Save Garage.bat" does; the engine's bootstrap then finishes the job (puts the old version back fully).</summary>
    public void RepairInterruptedUpdate()
    {
        try
        {
            var backup = System.IO.Path.Combine(InstallDir, ".update", "backup", "app", "engine");
            if (!File.Exists(MainPy) && File.Exists(System.IO.Path.Combine(backup, "main.py")))
            {
                Log.Info("app\\engine was in the update backup (an update was cut short): moving it back");
                Directory.Move(backup, System.IO.Path.Combine(AppDir, "engine"));
            }
        }
        catch (Exception e)
        {
            Log.Info("could not move app\\engine back from the update backup: " + e.Message);
        }
    }

    /// <summary>The first file the engine needs that isn't there, or null.</summary>
    public string? Missing()
    {
        foreach (var f in new[] { Python, MainPy, System.IO.Path.Combine(AppDir, "ui", "index.html") })
            if (!File.Exists(f))
                return f;
        return null;
    }
}

/// <summary>Fonts by name, with the system's message font when a name isn't installed (Windows always has Segoe UI and
/// Consolas; Wine doesn't, and a missing family must never stop the app).</summary>
internal static class Fonts
{
    private static readonly HashSet<string> Installed = new(FontFamily.Families.Select(f => f.Name), StringComparer.OrdinalIgnoreCase);

    public static Font System(float points) =>
        new(SystemFonts.MessageBoxFont?.FontFamily ?? FontFamily.GenericSansSerif, points, FontStyle.Regular, GraphicsUnit.Point);

    public static Font Named(string family, float points, FontStyle style = FontStyle.Regular)
    {
        if (Installed.Contains(family))
            return new Font(family, points, style, GraphicsUnit.Point);
        // no semibold face: the regular one. A bold drawn from a regular face (as Wine does) is wider than it
        // measures, which clips button labels.
        if (family.EndsWith(" Semibold", StringComparison.OrdinalIgnoreCase))
            return Named(family[..^" Semibold".Length], points, style);
        if (family == "Consolas")
            return new Font(FontFamily.GenericMonospace, points, style, GraphicsUnit.Point);
        return new Font(SystemFonts.MessageBoxFont?.FontFamily ?? FontFamily.GenericSansSerif, points, style, GraphicsUnit.Point);
    }
}

/// <summary>The UI's night palette (ui/tokens.css), for the window, the start-up screen and the title bar.</summary>
internal static class Theme
{
    public static readonly Color Floor = ColorTranslator.FromHtml("#09081b");     // night-950
    public static readonly Color Canvas = ColorTranslator.FromHtml("#100f27");    // night-900, the page
    public static readonly Color Raised = ColorTranslator.FromHtml("#1a1734");    // night-850
    public static readonly Color Overlay = ColorTranslator.FromHtml("#252142");   // night-800
    public static readonly Color Strong = ColorTranslator.FromHtml("#302b50");    // night-750
    public static readonly Color Line = ColorTranslator.FromHtml("#474168");      // night-700
    public static readonly Color Shell = ColorTranslator.FromHtml("#f8f0e8");     // text
    public static readonly Color Haze = ColorTranslator.FromHtml("#c4c1d8");      // secondary text
    public static readonly Color Smoke = ColorTranslator.FromHtml("#a29fbb");     // quiet text
    public static readonly Color Magenta = ColorTranslator.FromHtml("#fa2889");
    public static readonly Color Coral = ColorTranslator.FromHtml("#fd5d62");
    public static readonly Color Tangerine = ColorTranslator.FromHtml("#ff943c");
    public static readonly Color SunsetInk = ColorTranslator.FromHtml("#29081a"); // text on sunset fills
    public static readonly Color Flamingo = ColorTranslator.FromHtml("#ff93bc");  // links
    public static readonly Color SignRed = ColorTranslator.FromHtml("#f3413c");
    public static readonly Color SignRedText = ColorTranslator.FromHtml("#fba8a0");
}

/// <summary>The window's size and place, kept between runs (desktop\window.json).</summary>
internal sealed class WindowPlacement
{
    public int X { get; set; }
    public int Y { get; set; }
    public int Width { get; set; }
    public int Height { get; set; }
    public bool Maximized { get; set; }

    private static string FilePath => System.IO.Path.Combine(AppLayout.ShellDir, "window.json");

    public static WindowPlacement? Load()
    {
        try
        {
            var p = JsonSerializer.Deserialize<WindowPlacement>(File.ReadAllText(FilePath));
            if (p is null || p.Width < 400 || p.Height < 300)
                return null;
            var r = new Rectangle(p.X, p.Y, p.Width, p.Height);
            // only where a screen still is (a monitor that was unplugged)
            return Screen.AllScreens.Any(s => s.WorkingArea.IntersectsWith(r) &&
                                               Rectangle.Intersect(s.WorkingArea, r).Width > 120) ? p : null;
        }
        catch (Exception)
        {
            return null;
        }
    }

    public static void Save(Form form)
    {
        try
        {
            var r = form.WindowState == FormWindowState.Normal ? form.Bounds : form.RestoreBounds;
            var p = new WindowPlacement
            {
                X = r.X, Y = r.Y, Width = r.Width, Height = r.Height,
                Maximized = form.WindowState == FormWindowState.Maximized,
            };
            Directory.CreateDirectory(AppLayout.ShellDir);
            File.WriteAllText(FilePath, JsonSerializer.Serialize(p));
        }
        catch (Exception)
        {
        }
    }
}
