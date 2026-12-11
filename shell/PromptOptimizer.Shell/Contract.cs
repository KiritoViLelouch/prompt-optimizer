using System.Text.Json;

namespace PromptOptimizer.Shell;

/// <summary>
/// PO 2.4 M3 contract 1.0.0, shell side. The shell only understands the five commands; every other
/// frame fails closed. Validation is deliberately strict and never guesses.
/// </summary>
internal static class Contract
{
    internal const string Version = "1.0.0";
    internal const int MaxLineBytes = 1024 * 1024;
    internal const int InvalidRequest = -32600;

    private static readonly HashSet<string> Commands = new(StringComparer.Ordinal)
    {
        "surface.show",
        "surface.update",
        "surface.hide",
        "theme.set",
        "locale.set",
    };

    internal static string ReadyEnvelope(string shellVersion, string webViewVersion) =>
        JsonSerializer.Serialize(new Dictionary<string, object?>
        {
            ["jsonrpc"] = "2.0",
            ["contract_version"] = Version,
            ["method"] = "shell.ready",
            ["params"] = new Dictionary<string, object?>
            {
                ["versions"] = new Dictionary<string, object?>
                {
                    ["shell"] = shellVersion,
                    ["webview"] = webViewVersion,
                },
            },
        });

    internal static string ErrorEnvelope(JsonElement? id, string message)
    {
        string idJson = id is { } value ? value.GetRawText() : "null";
        string text = JsonSerializer.Serialize(Limit(message));
        return "{\"jsonrpc\":\"2.0\",\"contract_version\":\"" + Version + "\",\"id\":" +
               idJson + ",\"error\":{\"code\":" + InvalidRequest + ",\"message\":" + text + "}}";
    }

    internal static string ClosedEnvelope(JsonElement id) =>
        JsonSerializer.Serialize(new Dictionary<string, object?>
        {
            ["jsonrpc"] = "2.0",
            ["contract_version"] = Version,
            ["method"] = "surface.closed",
            ["params"] = new Dictionary<string, object?> { ["id"] = id },
        });

    /// <summary>Reads the parameters object of an already validated command.</summary>
    internal static JsonElement Params(JsonElement root) =>
        root.TryGetProperty("params", out var p) && p.ValueKind == JsonValueKind.Object ? p : default;

    internal static JsonElement? OptionalId(JsonElement root)
    {
        if (!root.TryGetProperty("id", out var id)) return null;
        return id.ValueKind is JsonValueKind.String or JsonValueKind.Number or JsonValueKind.Null ? id : null;
    }

    /// <summary>
    /// Returns null and a live document on success; otherwise returns the fail-closed reason.
    /// The caller owns <paramref name="document"/> on success.
    /// </summary>
    internal static string? Validate(string line, out JsonDocument? document, out JsonElement id)
    {
        document = null;
        id = default;
        JsonDocument parsed;
        try
        {
            parsed = JsonDocument.Parse(line);
        }
        catch (JsonException)
        {
            return "invalid JSON";
        }

        JsonElement root = parsed.RootElement;
        if (root.ValueKind != JsonValueKind.Object)
        {
            parsed.Dispose();
            return "envelope must be a JSON object";
        }
        if (HasDuplicateField(root))
        {
            parsed.Dispose();
            return "duplicate JSON field";
        }
        if (!root.TryGetProperty("jsonrpc", out var jsonrpc) ||
            jsonrpc.ValueKind != JsonValueKind.String ||
            jsonrpc.GetString() != "2.0")
        {
            parsed.Dispose();
            return "jsonrpc must be \"2.0\"";
        }
        if (!root.TryGetProperty("contract_version", out var contract) ||
            contract.ValueKind != JsonValueKind.String)
        {
            parsed.Dispose();
            return "contract_version is missing";
        }
        string? version = contract.GetString();
        if (version != Version)
        {
            parsed.Dispose();
            return "contract_version mismatch: " + (version ?? "null");
        }
        if (!root.TryGetProperty("method", out var method) ||
            method.ValueKind != JsonValueKind.String)
        {
            parsed.Dispose();
            return "method is missing";
        }
        string? name = method.GetString();
        if (name is null || !Commands.Contains(name))
        {
            parsed.Dispose();
            return "unknown method: " + (name ?? "null");
        }
        if (root.TryGetProperty("id", out var idElement))
        {
            if (idElement.ValueKind is not (JsonValueKind.String or JsonValueKind.Number or JsonValueKind.Null))
            {
                parsed.Dispose();
                return "invalid envelope id";
            }
            id = idElement.Clone();
        }

        document = parsed;
        return null;
    }

    /// <summary>
    /// The page may only send intent envelopes back. Anything else is dropped and logged by the shell.
    /// </summary>
    internal static bool TryReadIntent(string json, out string? compact)
    {
        compact = null;
        JsonDocument parsed;
        try
        {
            parsed = JsonDocument.Parse(json);
        }
        catch (JsonException)
        {
            return false;
        }

        using (parsed)
        {
            JsonElement root = parsed.RootElement;
            if (root.ValueKind != JsonValueKind.Object) return false;
            if (!root.TryGetProperty("jsonrpc", out var rpc) ||
                rpc.ValueKind != JsonValueKind.String || rpc.GetString() != "2.0") return false;
            if (!root.TryGetProperty("contract_version", out var contract) ||
                contract.ValueKind != JsonValueKind.String || contract.GetString() != Version) return false;
            if (!root.TryGetProperty("method", out var method) ||
                method.ValueKind != JsonValueKind.String || method.GetString() != "intent") return false;
            if (!root.TryGetProperty("params", out var parameters) ||
                parameters.ValueKind != JsonValueKind.Object) return false;

            string raw = root.GetRawText();
            if (raw.Contains('\n') || raw.Contains('\r')) return false;
            compact = raw;
            return true;
        }
    }

    private static bool HasDuplicateField(JsonElement element)
    {
        switch (element.ValueKind)
        {
            case JsonValueKind.Object:
                var names = new HashSet<string>(StringComparer.Ordinal);
                foreach (JsonProperty property in element.EnumerateObject())
                {
                    if (!names.Add(property.Name)) return true;
                    if (HasDuplicateField(property.Value)) return true;
                }
                return false;
            case JsonValueKind.Array:
                foreach (JsonElement item in element.EnumerateArray())
                {
                    if (HasDuplicateField(item)) return true;
                }
                return false;
            default:
                return false;
        }
    }

    private static string Limit(string value) =>
        value.Length <= 128 ? value : value[..128];
}
