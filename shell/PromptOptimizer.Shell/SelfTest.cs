using System.Diagnostics;
using System.Globalization;
using System.IO.Pipes;
using System.Runtime.InteropServices;
using System.Text.Json;

namespace PromptOptimizer.Shell;

internal sealed record CheckResult(string name, bool pass, Dictionary<string, object?> measured);

/// <summary>
/// M4.0 self-test. One process, no OS input injection, no other applications, surface off-screen.
/// It runs the real shell host over its own named pipe and records every required check.
/// </summary>
internal static class SelfTest
{
    private static readonly TimeSpan ReadyTimeout = TimeSpan.FromSeconds(15);
    private static readonly TimeSpan ReadTimeout = TimeSpan.FromSeconds(5);
    private static readonly TimeSpan RenderTimeout = TimeSpan.FromSeconds(10);

    internal static async Task<int> RunAsync(AppOptions options)
    {
        var checks = new List<CheckResult>();
        string? shellVersion = null;
        string? webViewVersion = null;
        string? fatal = null;
        uint[] reportedPids = [];
        uint[] alivePids = [];
        int dpi = 96;
        int exitCode = -1;

        string pipeName = "po-m40-selftest-" + Guid.NewGuid().ToString("N");
        var hostOptions = options with
        {
            PipeName = pipeName,
            SelfTestOut = null,
            ParentPid = null,
            ForceOffScreen = true,
        };
        var host = new ShellHost(hostOptions);

        NamedPipeClientStream? client = null;
        PipeConnection? connection = null;
        Task<int>? hostTask = null;
        SurfaceWindow? surface = null;
        nint handle = 0;
        nint foregroundBefore = 0;

        try
        {
            hostTask = host.RunAsync();
            await host.Listening.WaitAsync(TimeSpan.FromSeconds(10));
            client = new NamedPipeClientStream(".", pipeName, PipeDirection.InOut, PipeOptions.Asynchronous);
            await client.ConnectAsync(5000);
            connection = new PipeConnection(client, ownsStream: false);
            foregroundBefore = Native.GetForegroundWindow();

            // e: shell.ready is the first line and carries both versions.
            (string? readyLine, bool readyTimedOut) = await ReadAsync(connection, ReadyTimeout);
            if (readyTimedOut) Add(checks, "e.shell_ready", false, Reason("shell.ready timed out"));
            else if (readyLine is null) Add(checks, "e.shell_ready", false, Reason("the pipe closed before shell.ready"));
            else
            {
                try
                {
                    using JsonDocument ready = JsonDocument.Parse(readyLine);
                    JsonElement root = ready.RootElement;
                    string? method = GetString(root, "method");
                    string? version = GetString(root, "contract_version");
                    string shell = "";
                    string webview = "";
                    if (root.TryGetProperty("params", out JsonElement parameters) &&
                        parameters.TryGetProperty("versions", out JsonElement versions))
                    {
                        shell = GetString(versions, "shell") ?? "";
                        webview = GetString(versions, "webview") ?? "";
                    }
                    bool pass = method == "shell.ready" && version == Contract.Version &&
                                shell.Length > 0 && webview.Length > 0;
                    Add(checks, "e.shell_ready", pass, new Dictionary<string, object?>
                    {
                        ["method"] = method,
                        ["contract_version"] = version,
                        ["shell"] = shell,
                        ["webview"] = webview,
                    });
                    shellVersion = shell;
                    webViewVersion = webview;
                }
                catch (JsonException exception)
                {
                    Add(checks, "e.shell_ready", false, Reason("invalid shell.ready JSON: " + exception.Message));
                }
            }

            surface = host.Surface;
            handle = surface.Handle;
            dpi = (int)Native.GetDpiForWindow(handle);
            if (dpi <= 0) dpi = 96;

            // a: process DPI awareness is Per-Monitor-v2.
            int awarenessResult = Native.GetProcessDpiAwareness(0, out int awareness);
            Add(checks, "a.process_dpi_awareness", awarenessResult == 0 && awareness == 2,
                new Dictionary<string, object?>
                {
                    ["hresult"] = awarenessResult,
                    ["awareness"] = awareness,
                    ["expected"] = 2,
                    ["note"] = "2 = PROCESS_PER_MONITOR_DPI_AWARE",
                });

            // b: extended styles.
            long rawStyle = Native.GetWindowLongPtr(handle, Native.GWL_EXSTYLE).ToInt64();
            uint extended = unchecked((uint)rawStyle);
            bool noActivate = (extended & Native.WS_EX_NOACTIVATE) != 0;
            bool toolWindow = (extended & Native.WS_EX_TOOLWINDOW) != 0;
            bool topMost = (extended & Native.WS_EX_TOPMOST) != 0;
            bool noRedirection = (extended & Native.WS_EX_NOREDIRECTIONBITMAP) != 0;
            Add(checks, "b.window_extended_styles", noActivate && toolWindow && topMost,
                new Dictionary<string, object?>
                {
                    ["ex_style"] = "0x" + extended.ToString("X8", CultureInfo.InvariantCulture),
                    ["noactivate"] = noActivate,
                    ["toolwindow"] = toolWindow,
                    ["topmost"] = topMost,
                    ["noredirectionbitmap"] = noRedirection,
                });

            // c: own WM_MOUSEACTIVATE gets MA_NOACTIVATE.
            nint mouseActivate = Native.SendMessage(handle, Native.WM_MOUSEACTIVATE, 0, 0);
            Add(checks, "c.wm_mouseactivate", mouseActivate == Native.MA_NOACTIVATE,
                new Dictionary<string, object?>
                {
                    ["result"] = mouseActivate.ToInt64(),
                    ["expected"] = Native.MA_NOACTIVATE,
                });

            // f: surface.show with the checked-in fixture renders the toast.
            (string? fixtureType, JsonElement? fixtureView) = await ReadToastFixtureAsync(options.WebRoot);
            bool rendered = false;
            double renderMs = -1;
            string toastText = "";
            string renderError = "";
            if (fixtureType is null || fixtureView is null)
            {
                Add(checks, "f.toast_render", false, Reason("toast-verified.json was not found"));
            }
            else
            {
                var showEnvelope = new Dictionary<string, object?>
                {
                    ["jsonrpc"] = "2.0",
                    ["contract_version"] = Contract.Version,
                    ["method"] = "surface.show",
                    ["params"] = new Dictionary<string, object?>
                    {
                        ["id"] = "selftest-show",
                        ["type"] = fixtureType,
                        ["anchor"] = null,
                        ["view_model"] = fixtureView.Value,
                    },
                };
                await connection.WriteLineAsync(
                    JsonSerializer.Serialize(showEnvelope), CancellationToken.None);
                var clock = Stopwatch.StartNew();
                while (clock.Elapsed < RenderTimeout)
                {
                    try
                    {
                        string result = await surface.ExecuteScriptAsync(
                            "(() => { const t = document.querySelector('#surface .toast'); return t ? t.textContent : ''; })()");
                        toastText = JsonSerializer.Deserialize<string>(result) ?? "";
                        if (toastText.Length > 0)
                        {
                            rendered = true;
                            break;
                        }
                    }
                    catch (Exception exception)
                    {
                        renderError = exception.GetType().Name + ": " + exception.Message;
                    }
                    await Task.Delay(100);
                }
                renderMs = Math.Round(clock.Elapsed.TotalMilliseconds);
                Add(checks, "f.toast_render", rendered, new Dictionary<string, object?>
                {
                    ["type"] = fixtureType,
                    ["selector"] = "#surface .toast",
                    ["elapsed_ms"] = renderMs,
                    ["text"] = toastText,
                    ["last_error"] = renderError,
                    ["window_bounds"] = string.Format(
                        CultureInfo.InvariantCulture,
                        "{0},{1},{2},{3}",
                        surface.LastBounds.X,
                        surface.LastBounds.Y,
                        surface.LastBounds.Width,
                        surface.LastBounds.Height),
                    ["offscreen"] = surface.LastBounds.X <= -32000 && surface.LastBounds.Y <= -32000,
                });
            }

            // d: showing the surface leaves the foreground window untouched and never focuses it.
            nint foregroundAfter = Native.GetForegroundWindow();
            bool foregroundSame = foregroundBefore == foregroundAfter;
            bool foregroundNotSurface = foregroundAfter != handle;
            Add(checks, "d.foreground_unchanged",
                foregroundSame && foregroundNotSurface && surface.ShownAtLeastOnce,
                new Dictionary<string, object?>
                {
                    ["before"] = "0x" + foregroundBefore.ToString("X", CultureInfo.InvariantCulture),
                    ["after"] = "0x" + foregroundAfter.ToString("X", CultureInfo.InvariantCulture),
                    ["surface"] = "0x" + handle.ToString("X", CultureInfo.InvariantCulture),
                    ["same"] = foregroundSame,
                    ["never_surface"] = foregroundNotSurface,
                    ["surface_shown"] = surface.ShownAtLeastOnce,
                });

            // g: a page intent reaches the pipe client.
            var intentEnvelope = new Dictionary<string, object?>
            {
                ["jsonrpc"] = "2.0",
                ["contract_version"] = Contract.Version,
                ["method"] = "intent",
                ["params"] = new Dictionary<string, object?>
                {
                    ["surface_id"] = "selftest-show",
                    ["name"] = "dismiss",
                    ["args"] = new Dictionary<string, object?>(),
                },
            };
            string intentJson = JsonSerializer.Serialize(intentEnvelope);
            await surface.ExecuteScriptAsync("window.chrome.webview.postMessage(" + intentJson + ");");
            (string? intentLine, bool intentTimedOut) = await ReadAsync(connection, ReadTimeout);
            bool intentPass = false;
            string? intentName = null;
            string? intentSurface = null;
            if (intentLine is not null)
            {
                try
                {
                    using JsonDocument intent = JsonDocument.Parse(intentLine);
                    JsonElement root = intent.RootElement;
                    string? method = GetString(root, "method");
                    if (root.TryGetProperty("params", out JsonElement parameters))
                    {
                        intentName = GetString(parameters, "name");
                        intentSurface = GetString(parameters, "surface_id");
                    }
                    intentPass = method == "intent" && intentName == "dismiss" &&
                                 intentSurface == "selftest-show";
                }
                catch (JsonException)
                {
                    intentPass = false;
                }
            }
            Add(checks, "g.intent_to_pipe", intentPass, new Dictionary<string, object?>
            {
                ["name"] = intentName,
                ["surface_id"] = intentSurface,
                ["timed_out"] = intentTimedOut,
            });

            // h: external navigation and external requests are blocked; the page stays on the virtual host.
            int navigationsBefore = surface.BlockedNavigations;
            int requestsBefore = surface.BlockedExternalRequests;
            surface.NavigateForTest("https://example.com/");
            bool navigationBlocked = await PollAsync(
                () => surface.BlockedNavigations > navigationsBefore, TimeSpan.FromSeconds(5));
            await surface.ExecuteScriptAsync(
                "fetch('https://example.com/m40-selftest',{mode:'no-cors'}).catch(()=>{}); 'ok'");
            bool requestBlocked = await PollAsync(
                () => surface.BlockedExternalRequests > requestsBefore, TimeSpan.FromSeconds(5));
            await Task.Delay(150);
            bool sourceOnHost = surface.Source.StartsWith(
                "https://" + SurfaceWindow.VirtualHost + "/", StringComparison.OrdinalIgnoreCase);
            Add(checks, "h.network_blocked",
                navigationBlocked && requestBlocked && sourceOnHost,
                new Dictionary<string, object?>
                {
                    ["external_navigations"] = surface.BlockedNavigations,
                    ["external_requests"] = surface.BlockedExternalRequests,
                    ["allowed_requests"] = surface.AllowedRequests,
                    ["source"] = surface.Source,
                    ["navigation_blocked"] = navigationBlocked,
                    ["request_blocked"] = requestBlocked,
                    ["source_on_host"] = sourceOnHost,
                });

            // i: LAST interactive check - a wrong contract version fails closed with -32600 and closes the pipe.
            var badEnvelope = new Dictionary<string, object?>
            {
                ["jsonrpc"] = "2.0",
                ["contract_version"] = "9.9.9",
                ["method"] = "surface.hide",
                ["params"] = new Dictionary<string, object?>
                {
                    ["id"] = "selftest-show",
                    ["reason"] = "dismissed",
                },
            };
            await connection.WriteLineAsync(
                JsonSerializer.Serialize(badEnvelope), CancellationToken.None);
            (string? errorLine, bool errorTimedOut) = await ReadAsync(connection, ReadTimeout);
            int errorCode = 0;
            string errorMessage = "";
            string errorContract = "";
            if (errorLine is not null)
            {
                try
                {
                    using JsonDocument error = JsonDocument.Parse(errorLine);
                    JsonElement root = error.RootElement;
                    errorContract = GetString(root, "contract_version") ?? "";
                    if (root.TryGetProperty("error", out JsonElement detail))
                    {
                        if (detail.TryGetProperty("code", out JsonElement code) &&
                            code.TryGetInt32(out int parsedCode)) errorCode = parsedCode;
                        errorMessage = GetString(detail, "message") ?? "";
                    }
                }
                catch (JsonException)
                {
                    // The check below records the failure.
                }
            }
            (string? afterClose, bool closeTimedOut) = await ReadAsync(connection, ReadTimeout);
            bool pipeClosed = afterClose is null && !closeTimedOut;
            exitCode = hostTask is null
                ? -1
                : await hostTask.WaitAsync(TimeSpan.FromSeconds(20));
            bool failClosed = errorCode == Contract.InvalidRequest &&
                              errorContract == Contract.Version &&
                              errorMessage.Length > 0 &&
                              pipeClosed && exitCode == 3;
            Add(checks, "i.fail_closed_version_mismatch", failClosed,
                new Dictionary<string, object?>
                {
                    ["error_code"] = errorCode,
                    ["message"] = errorMessage,
                    ["contract_version"] = errorContract,
                    ["error_timed_out"] = errorTimedOut,
                    ["pipe_closed"] = pipeClosed,
                    ["close_timed_out"] = closeTimedOut,
                    ["exit_code"] = exitCode,
                });
        }
        catch (Exception exception)
        {
            fatal = exception.GetType().Name + ": " + exception.Message;
        }
        finally
        {
            connection?.Dispose();
            client?.Dispose();
            if (hostTask is not null)
            {
                try
                {
                    if (!hostTask.IsCompleted)
                        await hostTask.WaitAsync(TimeSpan.FromSeconds(30));
                }
                catch (Exception)
                {
                    // The report below records whatever could be measured.
                }
            }
        }

        // j: every WebView2 browser process this shell reported is gone.
        if (hostTask is not null && !hostTask.IsCompleted)
        {
            try
            {
                await hostTask.WaitAsync(TimeSpan.FromSeconds(30));
            }
            catch (Exception)
            {
                // Recorded as alive/unknown below.
            }
        }
        reportedPids = host.BrowserProcessIds.ToArray();
        alivePids = host.AliveBrowserProcessIds.ToArray();
        Add(checks, "j.webview2_browser_exited", reportedPids.Length > 0 && alivePids.Length == 0,
            new Dictionary<string, object?>
            {
                ["browser_pids"] = reportedPids,
                ["alive"] = alivePids,
            });

        if (fatal is not null)
        {
            Add(checks, "fatal", false, Reason(fatal));
        }

        checks = checks
            .OrderBy(check => check.name.Length > 0 && check.name[0] is >= 'a' and <= 'j'
                ? check.name[0] - 'a'
                : 99)
            .ToList();

        int passed = checks.Count(check => check.pass);
        int failed = checks.Count - passed;
        var report = new Dictionary<string, object?>
        {
            ["shell"] = shellVersion ?? "",
            ["webview"] = webViewVersion ?? "",
            ["os"] = RuntimeInformation.OSDescription + " (" +
                     Environment.OSVersion.Version.ToString() + ")",
            ["dpi"] = dpi,
            ["checks"] = checks,
            ["passed"] = passed,
            ["failed"] = failed,
        };

        string output = options.SelfTestOut ??
            throw new InvalidOperationException("self-test output path is missing");
        await File.WriteAllTextAsync(
            output,
            JsonSerializer.Serialize(report, new JsonSerializerOptions { WriteIndented = true }));
        return failed == 0 ? 0 : 1;
    }

    private static void Add(
        List<CheckResult> checks, string name, bool pass, Dictionary<string, object?> measured) =>
        checks.Add(new CheckResult(name, pass, measured));

    private static Dictionary<string, object?> Reason(string reason) =>
        new() { ["reason"] = reason };

    private static string? GetString(JsonElement element, string name) =>
        element.TryGetProperty(name, out JsonElement value) && value.ValueKind == JsonValueKind.String
            ? value.GetString()
            : null;

    private static async Task<(string? line, bool timedOut)> ReadAsync(
        PipeConnection connection, TimeSpan timeout)
    {
        using var cancellation = new CancellationTokenSource(timeout);
        try
        {
            return (await connection.ReadLineAsync(cancellation.Token), false);
        }
        catch (OperationCanceledException)
        {
            return (null, true);
        }
        catch (IOException)
        {
            return (null, false);
        }
        catch (ObjectDisposedException)
        {
            return (null, false);
        }
    }

    private static async Task<bool> PollAsync(Func<bool> predicate, TimeSpan timeout)
    {
        var clock = Stopwatch.StartNew();
        while (clock.Elapsed < timeout)
        {
            if (predicate()) return true;
            await Task.Delay(50);
        }
        return predicate();
    }

    private static async Task<(string? type, JsonElement? viewModel)> ReadToastFixtureAsync(string webRoot)
    {
        string candidate = Path.GetFullPath(
            Path.Combine(webRoot, "..", "test", "fixtures", "toast-verified.json"));
        if (!File.Exists(candidate))
        {
            candidate = Path.GetFullPath(
                Path.Combine("ui", "web", "test", "fixtures", "toast-verified.json"));
        }
        if (!File.Exists(candidate)) return (null, null);

        string json = await File.ReadAllTextAsync(candidate);
        using JsonDocument fixture = JsonDocument.Parse(json);
        JsonElement root = fixture.RootElement;
        string? type = GetString(root, "type");
        JsonElement? viewModel = root.TryGetProperty("view_model", out JsonElement model)
            ? model.Clone()
            : null;
        return (type, viewModel);
    }
}
