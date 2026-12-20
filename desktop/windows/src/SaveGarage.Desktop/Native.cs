using System.Runtime.InteropServices;

namespace SaveGarage.Desktop;

/// <summary>The few Windows calls WinForms doesn't wrap. Each one is optional: a failure only loses a nicety.</summary>
internal static class Native
{
    public const int ASFW_ANY = -1;
    private const int SW_RESTORE = 9;
    private const int DWMWA_USE_IMMERSIVE_DARK_MODE = 20;
    private const int DWMWA_BORDER_COLOR = 34;
    private const int DWMWA_CAPTION_COLOR = 35;
    private const int DWMWA_TEXT_COLOR = 36;

    /// <summary>The taskbar groups this program's windows, and its pinned shortcut, under this ID.</summary>
    public static void SetAppId(string id)
    {
        try { SetCurrentProcessExplicitAppUserModelID(id); } catch (Exception) { }
    }

    /// <summary>Let the running copy bring its window to the front when a second start asks it to.</summary>
    public static void AllowAnyForeground()
    {
        try { AllowSetForegroundWindow(ASFW_ANY); } catch (Exception) { }
    }

    public static void Restore(IntPtr hwnd)
    {
        try
        {
            if (IsIconic(hwnd))
                ShowWindow(hwnd, SW_RESTORE);
            SetForegroundWindow(hwnd);
        }
        catch (Exception) { }
    }

    /// <summary>A dark title bar in the UI's night colours (Windows 11 takes the colours; Windows 10 just goes dark).</summary>
    public static void DarkTitleBar(IntPtr hwnd, Color caption, Color text)
    {
        try
        {
            int on = 1;
            DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ref on, sizeof(int));
            int c = ColorRef(caption), t = ColorRef(text);
            DwmSetWindowAttribute(hwnd, DWMWA_CAPTION_COLOR, ref c, sizeof(int));
            DwmSetWindowAttribute(hwnd, DWMWA_BORDER_COLOR, ref c, sizeof(int));
            DwmSetWindowAttribute(hwnd, DWMWA_TEXT_COLOR, ref t, sizeof(int));
        }
        catch (Exception) { }
    }

    /// <summary>Flash the taskbar button until the window comes to the front (a task finished while it was in the back).</summary>
    public static void Flash(IntPtr hwnd)
    {
        try
        {
            var info = new FLASHWINFO
            {
                cbSize = (uint)Marshal.SizeOf<FLASHWINFO>(),
                hwnd = hwnd,
                dwFlags = 0x00000002 | 0x0000000C,   // FLASHW_TRAY | FLASHW_TIMERNOFG
                uCount = 3,
            };
            FlashWindowEx(ref info);
        }
        catch (Exception) { }
    }

    private static int ColorRef(Color c) => c.R | (c.G << 8) | (c.B << 16);

    [StructLayout(LayoutKind.Sequential)]
    private struct FLASHWINFO
    {
        public uint cbSize;
        public IntPtr hwnd;
        public uint dwFlags;
        public uint uCount;
        public uint dwTimeout;
    }

    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    private static extern int SetCurrentProcessExplicitAppUserModelID(string appId);

    [DllImport("user32.dll")]
    private static extern bool AllowSetForegroundWindow(int processId);

    [DllImport("user32.dll")]
    private static extern bool SetForegroundWindow(IntPtr hwnd);

    [DllImport("user32.dll")]
    private static extern bool ShowWindow(IntPtr hwnd, int cmd);

    [DllImport("user32.dll")]
    private static extern bool IsIconic(IntPtr hwnd);

    [DllImport("user32.dll")]
    private static extern bool FlashWindowEx(ref FLASHWINFO info);

    [DllImport("dwmapi.dll")]
    private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attribute, ref int value, int size);
}
