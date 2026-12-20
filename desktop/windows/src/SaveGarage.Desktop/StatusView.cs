using System.Drawing.Drawing2D;
using System.Reflection;

namespace SaveGarage.Desktop;

/// <summary>Native dialogs: a TaskDialog (the modern Windows one), or a plain message box where that isn't available.</summary>
internal static class Dialogs
{
    private static TaskDialogButton Show(IWin32Window? owner, TaskDialogPage page) =>
        owner is null ? TaskDialog.ShowDialog(page) : TaskDialog.ShowDialog(owner, page);

    public static void Info(IWin32Window? owner, string heading, string text)
    {
        try
        {
            Show(owner, new TaskDialogPage
            {
                Caption = "Save Garage", Heading = heading, Text = text, Icon = TaskDialogIcon.Information,
                Buttons = { TaskDialogButton.OK },
            });
        }
        catch (Exception)
        {
            MessageBox.Show(owner, heading + "\n\n" + text, "Save Garage", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }
    }

    /// <summary>Two choices; true for the first.</summary>
    public static bool Confirm(IWin32Window? owner, string text, string yes, string no, string? heading = null)
    {
        try
        {
            var y = new TaskDialogButton(yes);
            var n = new TaskDialogButton(no);
            var page = new TaskDialogPage
            {
                Caption = "Save Garage", Heading = heading, Text = text, Icon = TaskDialogIcon.None,
                Buttons = { y, n }, DefaultButton = n,
            };
            return Show(owner, page) == y;
        }
        catch (Exception)
        {
            return MessageBox.Show(owner, (heading is null ? "" : heading + "\n\n") + text, "Save Garage",
                                   MessageBoxButtons.OKCancel, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) == DialogResult.OK;
        }
    }

    /// <summary>Several choices; the index of the one picked, or -1 when the dialog was closed.</summary>
    public static int Choose(IWin32Window? owner, string heading, string text, params string[] choices)
    {
        try
        {
            var buttons = choices.Select(c => new TaskDialogButton(c)).ToArray();
            var page = new TaskDialogPage { Caption = "Save Garage", Heading = heading, Text = text, Icon = TaskDialogIcon.Warning };
            foreach (var b in buttons)
                page.Buttons.Add(b);
            page.Buttons.Add(TaskDialogButton.Cancel);
            page.DefaultButton = buttons[^1];
            var r = Show(owner, page);
            return Array.IndexOf(buttons, r);
        }
        catch (Exception)
        {
            // a plain message box has Yes, No and Cancel at most
            var r = MessageBox.Show(owner, heading + "\n\n" + text + "\n\nYes: " + choices[0] + (choices.Length > 1 ? "\nNo: " + choices[1] : ""),
                                    "Save Garage", choices.Length > 1 ? MessageBoxButtons.YesNoCancel : MessageBoxButtons.OKCancel,
                                    MessageBoxIcon.Warning);
            return r is DialogResult.Yes or DialogResult.OK ? 0 : r == DialogResult.No ? 1 : -1;
        }
    }
}

/// <summary>
/// What the window shows while there is no page: starting up (the icon, a line saying what happens, a moving bar),
/// a problem (what went wrong in plain words, the engine's last lines in a box, and what to do), or, without WebView2,
/// that Save Garage is open in the browser. Drawn in the UI's night palette, so the window looks the same throughout.
/// </summary>
internal sealed class StatusView : Panel
{
    private readonly PictureBox logo = new() { SizeMode = PictureBoxSizeMode.Zoom, BackColor = Color.Transparent };
    private readonly Label title = new() { AutoSize = false, TextAlign = ContentAlignment.MiddleCenter, ForeColor = Theme.Shell, BackColor = Color.Transparent };
    private readonly Label message = new() { AutoSize = false, TextAlign = ContentAlignment.TopCenter, ForeColor = Theme.Haze, BackColor = Color.Transparent };
    private readonly SunsetBar bar = new();
    private readonly TextBox details = new()
    {
        Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical, WordWrap = true, BorderStyle = BorderStyle.FixedSingle,
        BackColor = Theme.Floor, ForeColor = Theme.Haze, Visible = false, TabStop = true,
    };
    private readonly FlowLayoutPanel buttons = new() { FlowDirection = FlowDirection.LeftToRight, WrapContents = false, AutoSize = true, BackColor = Color.Transparent };
    private readonly LinkLabel link = new() { AutoSize = true, Visible = false, LinkColor = Theme.Flamingo, ActiveLinkColor = Theme.Shell, BackColor = Color.Transparent, TextAlign = ContentAlignment.MiddleCenter };
    private Action? linkAction;

    public StatusView()
    {
        Dock = DockStyle.Fill;
        BackColor = Theme.Canvas;
        DoubleBuffered = true;
        var png = Assembly.GetExecutingAssembly().GetManifestResourceStream("SaveGarage.icon-256.png");
        if (png is not null)
            logo.Image = Image.FromStream(png);
        title.Font = Fonts.Named("Segoe UI Semibold", 20f);
        message.Font = Fonts.Named("Segoe UI", 11f);
        details.Font = Fonts.Named("Consolas", 9f);
        link.Font = Fonts.Named("Segoe UI", 9.5f);
        link.LinkClicked += (_, _) => linkAction?.Invoke();
        Controls.AddRange([logo, title, message, bar, details, buttons, link]);
        title.Text = "Save Garage";
    }

    /// <summary>Starting up: the moving bar and one line.</summary>
    public void ShowProgress(string text)
    {
        SuspendLayout();
        title.Text = "Save Garage";
        title.ForeColor = Theme.Shell;
        message.Text = text;
        bar.Visible = true;
        bar.Running = true;
        details.Visible = false;
        SetButtons();
        SetLink(null, null);
        ResumeLayout(true);
        Visible = true;
        BringToFront();
    }

    /// <summary>A problem or a notice: a heading, plain words, optionally the details box, and buttons.</summary>
    public void ShowMessage(string heading, string text, string? detailText, bool problem, params (string Label, Action Click, bool Primary)[] actions)
    {
        SuspendLayout();
        title.Text = heading;
        title.ForeColor = problem ? Theme.SignRedText : Theme.Shell;
        message.Text = text;
        bar.Running = false;
        bar.Visible = false;
        details.Text = detailText ?? "";
        details.Visible = !string.IsNullOrWhiteSpace(detailText);
        SetButtons(actions);
        ResumeLayout(true);
        Visible = true;
        BringToFront();
        if (details.Visible)
        {
            // the end of the engine's output (a traceback ends there), once the box has its size
            details.SelectionStart = details.TextLength;
            details.SelectionLength = 0;
            details.ScrollToCaret();
        }
        (buttons.Controls.Count > 0 ? buttons.Controls[0] : this).Focus();
    }

    public void SetLink(string? text, Action? click)
    {
        link.Text = text ?? "";
        link.Visible = text is not null;
        linkAction = click;
        PerformLayout();
    }

    private void SetButtons(params (string Label, Action Click, bool Primary)[] actions)
    {
        foreach (Control c in buttons.Controls)
            c.Dispose();
        buttons.Controls.Clear();
        foreach (var (label, click, primary) in actions)
        {
            var b = new Button
            {
                Text = label, AutoSize = true, FlatStyle = FlatStyle.Flat, UseVisualStyleBackColor = false, Cursor = Cursors.Hand,
                BackColor = primary ? Theme.Magenta : Theme.Overlay, ForeColor = primary ? Theme.SunsetInk : Theme.Shell,
                Font = Fonts.Named("Segoe UI Semibold", 10f),
                Padding = new Padding(LogicalToDeviceUnits(14), LogicalToDeviceUnits(5), LogicalToDeviceUnits(14), LogicalToDeviceUnits(5)),
                Margin = new Padding(LogicalToDeviceUnits(6), 0, LogicalToDeviceUnits(6), 0),
            };
            // the text's own width plus the padding: AutoSize alone clips a few pixels with some substitute fonts
            b.MinimumSize = new Size(TextRenderer.MeasureText(label, b.Font).Width + LogicalToDeviceUnits(14) * 2 + LogicalToDeviceUnits(12), 0);
            b.FlatAppearance.BorderColor = primary ? Theme.Magenta : Theme.Line;
            b.FlatAppearance.MouseOverBackColor = primary ? Theme.Coral : Theme.Strong;
            b.FlatAppearance.MouseDownBackColor = primary ? Theme.Tangerine : Theme.Line;
            b.Click += (_, _) => click();
            buttons.Controls.Add(b);
        }
        buttons.Visible = actions.Length > 0;
    }

    protected override void OnLayout(LayoutEventArgs e)
    {
        base.OnLayout(e);
        int w = ClientSize.Width, gap = LogicalToDeviceUnits(14);
        int col = Math.Min(w - 2 * LogicalToDeviceUnits(32), LogicalToDeviceUnits(640));
        int logoSize = LogicalToDeviceUnits(details.Visible ? 72 : 112);
        int titleH = TextRenderer.MeasureText("Ag", title.Font).Height + LogicalToDeviceUnits(6);
        int msgH = TextRenderer.MeasureText(message.Text.Length == 0 ? "Ag" : message.Text, message.Font, new Size(col, 0),
                                            TextFormatFlags.WordBreak | TextFormatFlags.TextBoxControl).Height + LogicalToDeviceUnits(4);
        int barH = LogicalToDeviceUnits(4), detailsH = LogicalToDeviceUnits(170);
        var parts = new List<(Control c, int h, int width)> { (logo, logoSize, logoSize), (title, titleH, col), (message, msgH, col) };
        if (bar.Visible)
            parts.Add((bar, barH, LogicalToDeviceUnits(260)));
        if (details.Visible)
            parts.Add((details, detailsH, col));
        if (buttons.Visible)
        {
            var size = buttons.GetPreferredSize(Size.Empty);
            parts.Add((buttons, size.Height, size.Width));
        }
        if (link.Visible)
            parts.Add((link, link.PreferredHeight, link.PreferredWidth));
        int total = parts.Sum(p => p.h) + gap * (parts.Count - 1);
        int y = Math.Max(LogicalToDeviceUnits(24), (ClientSize.Height - total) / 2 - LogicalToDeviceUnits(20));
        foreach (var (c, h, width) in parts)
        {
            c.SetBounds((w - width) / 2, y, width, h);
            y += h + gap;
        }
    }

    protected override void OnPaintBackground(PaintEventArgs e)
    {
        // the page's canvas with a low sunset glow behind the icon, as the UI's masthead has
        e.Graphics.Clear(Theme.Canvas);
        var r = new Rectangle(-ClientSize.Width / 4, ClientSize.Height / 2, ClientSize.Width * 3 / 2, ClientSize.Height);
        if (r.Width > 0 && r.Height > 0)
        {
            using var path = new GraphicsPath();
            path.AddEllipse(r);
            using var glow = new PathGradientBrush(path)
            {
                CenterColor = Color.FromArgb(46, Theme.Magenta),
                SurroundColors = [Color.FromArgb(0, Theme.Canvas)],
            };
            e.Graphics.FillRectangle(glow, r);
        }
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing)
            bar.Running = false;
        base.Dispose(disposing);
    }

    /// <summary>A thin bar with a sunset gradient running along it: "working on it", without a number.</summary>
    private sealed class SunsetBar : Control
    {
        private readonly System.Windows.Forms.Timer timer = new() { Interval = 16 };
        private float phase;

        public SunsetBar()
        {
            SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint, true);
            BackColor = Theme.Overlay;
            timer.Tick += (_, _) => { phase = (phase + 0.012f) % 1.4f; Invalidate(); };
        }

        public bool Running
        {
            get => timer.Enabled;
            set => timer.Enabled = value && !SystemInformation.TerminalServerSession;
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            e.Graphics.Clear(Theme.Overlay);
            int w = Width, seg = Math.Max(1, w * 2 / 5);
            int x = (int)((phase - 0.4f) * w);
            var r = new Rectangle(x, 0, seg, Height);
            if (r.Width <= 0)
                return;
            using var brush = new LinearGradientBrush(r, Theme.Magenta, Theme.Tangerine, LinearGradientMode.Horizontal)
            {
                InterpolationColors = new ColorBlend
                {
                    Colors = [Color.FromArgb(0, Theme.Magenta), Theme.Magenta, Theme.Coral, Theme.Tangerine, Color.FromArgb(0, Theme.Tangerine)],
                    Positions = [0f, 0.2f, 0.5f, 0.8f, 1f],
                },
            };
            e.Graphics.FillRectangle(brush, r);
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
                timer.Dispose();
            base.Dispose(disposing);
        }
    }
}
