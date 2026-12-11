using System.Drawing;
using System.Text.Json;
using Microsoft.Web.WebView2.Core;

namespace PromptOptimizer.Shell;

/// <summary>
/// One no-activate, topmost popup hosting the web surface through a DirectComposition visual.
/// It is created hidden, never activates, and never takes foreground.
/// </summary>
internal sealed class SurfaceWindow : Form
{
    internal const string VirtualHost = "po-shell.invalid";
    internal const int ToastWidthDip = 420;
    internal const int ToastHeightDip = 160;

    private readonly string _webRoot;
    private readonly bool _forceOffScreen;
    private CompositionHost? _composition;
    private CoreWebView2CompositionController? _controller;
    private CoreWebView2Environment? _environment;
    private CoreWebView2? _web;
    private bool _trackingMouse;
    private int _blockedNavigations;
    private int _blockedExternalRequests;
    private int _allowedRequests;

    internal SurfaceWindow(string webRoot, bool forceOffScreen)
    {
        _webRoot = webRoot;
        _forceOffScreen = forceOffScreen;

        FormBorderStyle = FormBorderStyle.None;
        ShowInTaskbar = false;
        StartPosition = FormStartPosition.Manual;
        AutoScaleMode = AutoScaleMode.None;
        BackColor = Color.Black;
        TopMost = true;
        Text = "Prompt Optimizer";
        Location = new Point(-32000, -32000);
        Size = new Size(ToastWidthDip, ToastHeightDip);

        // Create the hidden HWND now so styles and the self-test probes have a stable handle.
        _ = Handle;
    }

    internal TaskCompletionSource PageReady { get; } = new(TaskCreationOptions.RunContinuationsAsynchronously);

    internal event Action<JsonElement>? PageMessage;

    internal int BlockedNavigations => Volatile.Read(ref _blockedNavigations);

    internal int BlockedExternalRequests => Volatile.Read(ref _blockedExternalRequests);

    internal int AllowedRequests => Volatile.Read(ref _allowedRequests);

    internal bool ShownAtLeastOnce { get; private set; }

    internal Rectangle LastBounds { get; private set; }

    internal string? LastNavigationError { get; private set; }

    internal uint BrowserProcessId => _web?.BrowserProcessId ?? 0;

    internal string Source => _web?.Source ?? string.Empty;

    protected override bool ShowWithoutActivation => true;

    protected override CreateParams CreateParams
    {
        get
        {
            CreateParams parameters = base.CreateParams;
            parameters.Style = unchecked((int)0x80000000); // WS_POPUP
            parameters.ExStyle |= Native.WS_EX_NOACTIVATE | Native.WS_EX_TOOLWINDOW |
                                  Native.WS_EX_TOPMOST | Native.WS_EX_NOREDIRECTIONBITMAP;
            return parameters;
        }
    }

    internal async Task InitializeAsync(CoreWebView2Environment environment)
    {
        _environment = environment;
        _composition = new CompositionHost(Handle);
        _controller = await environment.CreateCoreWebView2CompositionControllerAsync(Handle);
        _controller.RootVisualTarget = _composition.WebViewVisualTarget;
        _controller.DefaultBackgroundColor = Color.Transparent;
        _controller.ShouldDetectMonitorScaleChanges = true;
        _controller.Bounds = new Rectangle(Point.Empty, ClientSize);
        _controller.CursorChanged += OnCursorChanged;

        _web = _controller.CoreWebView2;
        CoreWebView2Settings settings = _web.Settings;
        settings.AreDevToolsEnabled = false;
        settings.AreDefaultContextMenusEnabled = false;
        settings.AreBrowserAcceleratorKeysEnabled = false;
        settings.IsStatusBarEnabled = false;
        settings.IsZoomControlEnabled = false;
        settings.IsPasswordAutosaveEnabled = false;
        settings.IsGeneralAutofillEnabled = false;
        settings.IsBuiltInErrorPageEnabled = false;
        settings.IsWebMessageEnabled = true;

        _web.SetVirtualHostNameToFolderMapping(
            VirtualHost, _webRoot, CoreWebView2HostResourceAccessKind.Deny);
        _web.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All);
        _web.WebResourceRequested += OnWebResourceRequested;
        _web.NavigationStarting += OnNavigationStarting;
        _web.NavigationCompleted += OnNavigationCompleted;
        _web.NewWindowRequested += OnNewWindowRequested;
        _web.DownloadStarting += OnDownloadStarting;
        _web.WebMessageReceived += OnWebMessageReceived;

        _web.Navigate($"https://{VirtualHost}/index.html");
    }

    internal async Task WaitForPageAsync(CancellationToken cancellationToken)
    {
        try
        {
            await PageReady.Task.WaitAsync(TimeSpan.FromSeconds(10), cancellationToken);
        }
        catch (TimeoutException)
        {
            Console.Error.WriteLine("shell: page did not finish loading in time");
        }
    }

    internal void PostToPage(string envelopeJson) => _web?.PostWebMessageAsJson(envelopeJson);

    internal void PlaceAndShow(JsonElement? anchor)
    {
        Rectangle work = Screen.PrimaryScreen?.WorkingArea ?? new Rectangle(0, 0, 1920, 1080);
        bool anchored = TryReadFieldRect(anchor, out Rectangle fieldRect);
        Rectangle anchorWork = work;
        uint dpi;
        if (anchored)
        {
            var center = new Point(fieldRect.Left + fieldRect.Width / 2, fieldRect.Top + fieldRect.Height / 2);
            anchorWork = Screen.FromPoint(center).WorkingArea;
            dpi = Native.DpiForPoint(center.X, center.Y);
        }
        else
        {
            dpi = Native.DpiForPoint(
                work.Left + work.Width / 2, work.Top + work.Height / 2);
        }

        double scale = dpi / 96.0;
        int width = (int)Math.Round(ToastWidthDip * scale);
        int height = (int)Math.Round(ToastHeightDip * scale);
        int margin = (int)Math.Round(24 * scale);
        int gap = (int)Math.Round(8 * scale);
        int x;
        int y;
        if (anchored)
        {
            x = fieldRect.Left;
            y = fieldRect.Top + fieldRect.Height + gap;
            int maxX = anchorWork.Right - margin - width;
            int maxY = anchorWork.Bottom - margin - height;
            x = Math.Clamp(x, anchorWork.Left + margin, Math.Max(anchorWork.Left + margin, maxX));
            y = Math.Clamp(y, anchorWork.Top + margin, Math.Max(anchorWork.Top + margin, maxY));
        }
        else
        {
            x = work.Right - margin - width;
            y = work.Bottom - margin - height;
        }

        if (_forceOffScreen)
        {
            x = -32000;
            y = -32000;
        }

        LastBounds = new Rectangle(x, y, width, height);
        Native.SetWindowPos(
            Handle, 0, x, y, width, height, Native.SWP_NOZORDER | Native.SWP_NOACTIVATE);
        if (_controller is not null)
        {
            _controller.Bounds = new Rectangle(Point.Empty, new Size(width, height));
            _controller.RasterizationScale = scale;
        }
        Native.ShowWindow(Handle, Native.SW_SHOWNOACTIVATE);
        ShownAtLeastOnce = true;
    }

    internal void HideSurface() => Native.ShowWindow(Handle, Native.SW_HIDE);

    internal void NavigateForTest(string uri) => _web?.Navigate(uri);

    internal Task<string> ExecuteScriptAsync(string script) =>
        _web is null ? Task.FromResult("null") : _web.ExecuteScriptAsync(script);

    internal void ShutdownWebView()
    {
        if (_web is not null)
        {
            _web.WebMessageReceived -= OnWebMessageReceived;
            _web.WebResourceRequested -= OnWebResourceRequested;
            _web.NavigationStarting -= OnNavigationStarting;
            _web.NavigationCompleted -= OnNavigationCompleted;
            _web.NewWindowRequested -= OnNewWindowRequested;
            _web.DownloadStarting -= OnDownloadStarting;
            _web = null;
        }
        if (_controller is not null)
        {
            _controller.CursorChanged -= OnCursorChanged;
            try
            {
                _controller.Close();
            }
            finally
            {
                _controller = null;
            }
        }
        _composition?.Dispose();
        _composition = null;
        _environment = null;
    }

    protected override void WndProc(ref Message message)
    {
        if (message.Msg == Native.WM_MOUSEACTIVATE)
        {
            message.Result = Native.MA_NOACTIVATE;
            return;
        }
        if (_controller is not null && ForwardMouse(ref message)) return;
        base.WndProc(ref message);
    }

    /// <summary>Visual hosting gets no input of its own: forward mouse messages into WebView2.</summary>
    private bool ForwardMouse(ref Message message)
    {
        CoreWebView2MouseEventKind kind;
        switch (message.Msg)
        {
            case Native.WM_MOUSEMOVE:
                kind = CoreWebView2MouseEventKind.Move;
                break;
            case Native.WM_LBUTTONDOWN:
                kind = CoreWebView2MouseEventKind.LeftButtonDown;
                Capture = true;
                break;
            case Native.WM_LBUTTONUP:
                kind = CoreWebView2MouseEventKind.LeftButtonUp;
                Capture = false;
                break;
            case Native.WM_RBUTTONDOWN:
                kind = CoreWebView2MouseEventKind.RightButtonDown;
                break;
            case Native.WM_RBUTTONUP:
                kind = CoreWebView2MouseEventKind.RightButtonUp;
                break;
            case Native.WM_MOUSEWHEEL:
                kind = CoreWebView2MouseEventKind.Wheel;
                break;
            case Native.WM_MOUSELEAVE:
                kind = CoreWebView2MouseEventKind.Leave;
                _trackingMouse = false;
                break;
            default:
                return false;
        }

        long lParam = message.LParam.ToInt64();
        long wParam = message.WParam.ToInt64();
        var point = new Point((short)(lParam & 0xFFFF), (short)((lParam >> 16) & 0xFFFF));
        uint mouseData = 0;
        if (message.Msg == Native.WM_MOUSEWHEEL)
        {
            point = PointToClient(point);
            mouseData = (uint)(short)((wParam >> 16) & 0xFFFF);
        }
        if (kind == CoreWebView2MouseEventKind.Leave) point = Point.Empty;
        if (message.Msg == Native.WM_MOUSEMOVE && !_trackingMouse)
        {
            _trackingMouse = true;
            var track = new Native.TRACKMOUSEEVENT
            {
                cbSize = (uint)System.Runtime.InteropServices.Marshal.SizeOf<Native.TRACKMOUSEEVENT>(),
                dwFlags = 0x2, // TME_LEAVE
                hwndTrack = Handle,
            };
            Native.TrackMouseEvent(ref track);
        }

        _controller!.SendMouseInput(
            kind, (CoreWebView2MouseEventVirtualKeys)(wParam & 0xFFFF), mouseData, point);
        message.Result = 0;
        return true;
    }

    private void OnCursorChanged(object? sender, object args)
    {
        if (_controller is not null) Cursor = new Cursor(_controller.Cursor);
    }

    private void OnWebResourceRequested(object? sender, CoreWebView2WebResourceRequestedEventArgs args)
    {
        string uri = args.Request.Uri;
        if (Uri.TryCreate(uri, UriKind.Absolute, out Uri? parsed) &&
            parsed.Scheme == Uri.UriSchemeHttps &&
            string.Equals(parsed.Host, VirtualHost, StringComparison.OrdinalIgnoreCase))
        {
            Interlocked.Increment(ref _allowedRequests);
            return;
        }

        Interlocked.Increment(ref _blockedExternalRequests);
        if (_environment is not null)
        {
            args.Response = _environment.CreateWebResourceResponse(
                null, 403, "Blocked by Prompt Optimizer shell", "Content-Type: text/plain");
        }
    }

    private void OnNavigationStarting(object? sender, CoreWebView2NavigationStartingEventArgs args)
    {
        if (!IsAllowedUri(args.Uri))
        {
            args.Cancel = true;
            Interlocked.Increment(ref _blockedNavigations);
        }
    }

    private void OnNavigationCompleted(object? sender, CoreWebView2NavigationCompletedEventArgs args)
    {
        if (!args.IsSuccess) LastNavigationError = args.WebErrorStatus.ToString();
        PageReady.TrySetResult();
    }

    private void OnNewWindowRequested(object? sender, CoreWebView2NewWindowRequestedEventArgs args)
    {
        args.Handled = true;
        Interlocked.Increment(ref _blockedNavigations);
    }

    private void OnDownloadStarting(object? sender, CoreWebView2DownloadStartingEventArgs args)
    {
        args.Cancel = true;
    }

    private void OnWebMessageReceived(object? sender, CoreWebView2WebMessageReceivedEventArgs args)
    {
        if (Contract.TryReadIntent(args.WebMessageAsJson, out string? intent) && intent is not null)
        {
            using JsonDocument parsed = JsonDocument.Parse(intent);
            PageMessage?.Invoke(parsed.RootElement.Clone());
            return;
        }
        Console.Error.WriteLine("shell: dropped a page message that was not an intent envelope");
    }

    private static bool IsAllowedUri(string uri) =>
        Uri.TryCreate(uri, UriKind.Absolute, out Uri? parsed) &&
        parsed.Scheme == Uri.UriSchemeHttps &&
        string.Equals(parsed.Host, VirtualHost, StringComparison.OrdinalIgnoreCase);

    private static bool TryReadFieldRect(JsonElement? anchor, out Rectangle rect)
    {
        rect = default;
        if (anchor is null || anchor.Value.ValueKind != JsonValueKind.Object) return false;
        JsonElement value = anchor.Value;
        if (!value.TryGetProperty("field_rect", out JsonElement field) ||
            field.ValueKind != JsonValueKind.Array ||
            field.GetArrayLength() != 4) return false;

        Span<int> numbers = stackalloc int[4];
        int index = 0;
        foreach (JsonElement item in field.EnumerateArray())
        {
            if (item.ValueKind != JsonValueKind.Number || !item.TryGetInt32(out numbers[index])) return false;
            index++;
        }
        rect = new Rectangle(numbers[0], numbers[1], numbers[2], numbers[3]);
        return rect.Width > 0 && rect.Height > 0;
    }
}
