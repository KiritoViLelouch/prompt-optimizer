using System.Diagnostics;
using System.Text;
using System.Text.Json;
using Microsoft.Web.WebView2.Core;

namespace PromptOptimizer.Shell;

/// <summary>
/// The M4.0 native shell: one named-pipe JSON-RPC server, one composition-hosted surface window.
/// It never reads the clipboard, never injects OS input and never activates its own windows.
/// </summary>
internal sealed class ShellHost
{
    private readonly AppOptions _options;
    private readonly CancellationTokenSource _lifetime = new();
    private readonly TaskCompletionSource _listening = new(TaskCreationOptions.RunContinuationsAsynchronously);
    private readonly HashSet<uint> _browserProcessIds = new();
    private readonly List<uint> _aliveBrowserProcessIds = new();
    private readonly object _browserLock = new();

    private PipeServer? _server;
    private PipeConnection? _connection;
    private CoreWebView2Environment? _environment;
    private SurfaceWindow? _surface;
    private bool _clientConnected;
    private int _shutdown;

    internal ShellHost(AppOptions options) => _options = options;

    internal Task Listening => _listening.Task;

    internal SurfaceWindow Surface =>
        _surface ?? throw new InvalidOperationException("the surface has not been created");

    internal IReadOnlyCollection<uint> BrowserProcessIds
    {
        get
        {
            lock (_browserLock) return _browserProcessIds.ToArray();
        }
    }

    internal IReadOnlyCollection<uint> AliveBrowserProcessIds
    {
        get
        {
            lock (_browserLock) return _aliveBrowserProcessIds.ToArray();
        }
    }

    internal async Task<int> RunAsync()
    {
        int exitCode = 1;
        try
        {
            if (_options.ParentPid is { } parentPid) StartParentWatch(parentPid);

            _server = new PipeServer(_options.PipeName ??
                throw new InvalidOperationException("no pipe name was configured"));
            _server.Start();
            _listening.TrySetResult();

            await _server.WaitForConnectionAsync(_lifetime.Token);
            _clientConnected = true;
            _connection = new PipeConnection(_server.ConnectedPipe, ownsStream: false);

            exitCode = await InitializeAsync();
            if (exitCode == 0) exitCode = await MessageLoopAsync();
        }
        catch (OperationCanceledException)
        {
            exitCode = 0;
        }
        catch (IOException) when (_clientConnected || _lifetime.IsCancellationRequested)
        {
            exitCode = 0;
        }
        catch (ObjectDisposedException) when (_clientConnected || _lifetime.IsCancellationRequested)
        {
            exitCode = 0;
        }
        catch (Exception exception)
        {
            Console.Error.WriteLine("shell: fatal: " + exception.Message);
            exitCode = 1;
        }
        finally
        {
            await ShutdownAsync();
        }
        return exitCode;
    }

    private async Task<int> InitializeAsync()
    {
        var options = new CoreWebView2EnvironmentOptions(
            "--hide-scrollbars --force-color-profile=srgb --no-first-run " +
            "--disable-background-networking --disable-component-update --disable-sync " +
            "--disable-domain-reliability --disable-features=msSmartScreenProtection,msEdgeShopping");
        _environment = await CoreWebView2Environment.CreateAsync(null, _options.UserData, options);

        _surface = new SurfaceWindow(_options.WebRoot, _options.ForceOffScreen);
        _surface.PageMessage += OnPageMessage;
        await _surface.InitializeAsync(_environment);

        uint browserPid = _surface.BrowserProcessId;
        if (browserPid != 0)
        {
            lock (_browserLock) _browserProcessIds.Add(browserPid);
        }

        string shellVersion = typeof(ShellHost).Assembly.GetName().Version?.ToString() ?? "unknown";
        if (_connection is null) throw new InvalidOperationException("the pipe client disconnected");
        await _connection.WriteLineAsync(
            Contract.ReadyEnvelope(shellVersion, _environment.BrowserVersionString), _lifetime.Token);
        return 0;
    }

    private async Task<int> MessageLoopAsync()
    {
        if (_connection is null) return 1;
        while (true)
        {
            string? line;
            try
            {
                line = await _connection.ReadLineAsync(_lifetime.Token);
            }
            catch (FrameTooLargeException exception)
            {
                return await FailClosedAsync(null, exception.Message);
            }
            catch (DecoderFallbackException)
            {
                return await FailClosedAsync(null, "invalid UTF-8");
            }

            if (line is null) return 0; // clean client disconnect

            string? error = Contract.Validate(line, out JsonDocument? document, out _);
            if (error is not null)
            {
                document?.Dispose();
                return await FailClosedAsync(null, error);
            }

            using (document)
            {
                await DispatchAsync(line, document!.RootElement);
            }
        }
    }

    private async Task DispatchAsync(string line, JsonElement root)
    {
        string method = root.GetProperty("method").GetString()!;
        switch (method)
        {
            case "surface.show":
                await _surface!.WaitForPageAsync(_lifetime.Token);
                _surface.PostToPage(line);
                _surface.PlaceAndShow(ReadAnchor(root));
                break;
            case "surface.update":
            case "theme.set":
            case "locale.set":
                await _surface!.WaitForPageAsync(_lifetime.Token);
                _surface.PostToPage(line);
                break;
            case "surface.hide":
                await _surface!.WaitForPageAsync(_lifetime.Token);
                _surface.PostToPage(line);
                _surface.HideSurface();
                await SendClosedAsync(root);
                break;
            default:
                throw new InvalidOperationException("unreachable command: " + method);
        }
    }

    private async Task SendClosedAsync(JsonElement root)
    {
        JsonElement parameters = Contract.Params(root);
        if (parameters.ValueKind == JsonValueKind.Object &&
            parameters.TryGetProperty("id", out JsonElement id) &&
            id.ValueKind == JsonValueKind.String &&
            !string.IsNullOrEmpty(id.GetString()))
        {
            if (_connection is not null)
            {
                await _connection.WriteLineAsync(
                    Contract.ClosedEnvelope(id.Clone()), _lifetime.Token);
            }
            return;
        }
        Console.Error.WriteLine("shell: surface.hide without a valid params.id; surface.closed not sent");
    }

    private static JsonElement? ReadAnchor(JsonElement root)
    {
        JsonElement parameters = Contract.Params(root);
        if (parameters.ValueKind == JsonValueKind.Object &&
            parameters.TryGetProperty("anchor", out JsonElement anchor) &&
            anchor.ValueKind == JsonValueKind.Object)
        {
            return anchor;
        }
        return null;
    }

    private async Task<int> FailClosedAsync(JsonElement? id, string reason)
    {
        Console.Error.WriteLine("shell: failing closed: " + reason);
        PipeConnection? connection = _connection;
        _connection = null;
        if (connection is not null)
        {
            try
            {
                await connection.WriteLineAsync(
                    Contract.ErrorEnvelope(id, reason), CancellationToken.None);
                connection.Drain();
            }
            catch (Exception exception)
            {
                Console.Error.WriteLine("shell: could not send the error envelope: " + exception.Message);
            }
            connection.Dispose();
        }
        // Close the pipe before WebView2 is disposed, as the fail-closed contract requires.
        _server?.Dispose();
        _server = null;
        return 3;
    }

    private void OnPageMessage(JsonElement message)
    {
        _ = WritePageIntentAsync(message.GetRawText());
    }

    private async Task WritePageIntentAsync(string intent)
    {
        PipeConnection? connection = _connection;
        if (connection is null) return;
        try
        {
            await connection.WriteLineAsync(intent, _lifetime.Token);
        }
        catch (OperationCanceledException)
        {
            // Shutting down.
        }
        catch (IOException exception)
        {
            Console.Error.WriteLine("shell: page intent not delivered: " + exception.Message);
        }
        catch (ObjectDisposedException)
        {
            // The pipe closed first.
        }
    }

    private void StartParentWatch(int parentPid)
    {
        _ = Task.Run(async () =>
        {
            try
            {
                using Process parent = Process.GetProcessById(parentPid);
                await parent.WaitForExitAsync();
            }
            catch (ArgumentException)
            {
                // Already gone: shut down like a normal parent exit.
            }
            catch (InvalidOperationException)
            {
                // Same.
            }

            if (_lifetime.IsCancellationRequested) return;
            _lifetime.Cancel();
            try
            {
                _server?.Dispose();
            }
            catch (Exception)
            {
                // Best effort.
            }
        });
    }

    private async Task ShutdownAsync()
    {
        if (Interlocked.Exchange(ref _shutdown, 1) != 0) return;

        try
        {
            _lifetime.Cancel();
        }
        catch (ObjectDisposedException)
        {
            // Already cancelled.
        }

        _connection?.Dispose();
        _connection = null;

        SurfaceWindow? surface = _surface;
        _surface = null;
        if (surface is not null)
        {
            surface.PageMessage -= OnPageMessage;
            surface.ShutdownWebView();
            surface.Dispose();
        }

        _server?.Dispose();
        _server = null;
        _environment = null;

        await WaitForBrowserExitAsync();
    }

    private async Task WaitForBrowserExitAsync()
    {
        uint[] pids;
        lock (_browserLock) pids = _browserProcessIds.ToArray();
        var alive = new List<uint>();
        var clock = Stopwatch.StartNew();
        while (true)
        {
            alive.Clear();
            foreach (uint pid in pids)
            {
                if (IsProcessAlive(pid)) alive.Add(pid);
            }
            if (alive.Count == 0 || clock.Elapsed > TimeSpan.FromSeconds(12)) break;
            await Task.Delay(100);
        }
        lock (_browserLock)
        {
            _aliveBrowserProcessIds.Clear();
            _aliveBrowserProcessIds.AddRange(alive);
        }
    }

    private static bool IsProcessAlive(uint pid)
    {
        try
        {
            using Process process = Process.GetProcessById((int)pid);
            return !process.HasExited;
        }
        catch (ArgumentException)
        {
            return false;
        }
        catch (InvalidOperationException)
        {
            return false;
        }
    }
}
