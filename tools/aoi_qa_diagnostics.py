"""Allowlisted diagnostics for future authorized, synthetic-only Gemini QA probes."""

from aoi.imports import decode
from aoi.semantic import (PROPOSAL_FAILURES, STRUCTURED_PROPOSAL, ProposalError, proposals)


_SCOPE_FIELDS = ("scope_type", "scope_id", "scenario_id", "project_id", "target_ai")


def synthetic_reply_summary(text, events, rules, *, synthetic_only):
    """Return only controlled structural facts. The caller owns the isolated output path."""
    if synthetic_only is not True:
        raise ValueError("synthetic_required")
    try:
        accepted = proposals(text, events, rules, structured=True)
        reason = None
    except ProposalError as exc:
        accepted = []
        reason = exc.code if exc.code in PROPOSAL_FAILURES else "validator_exception"
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        accepted = []
        reason = "validator_exception"
    summary = {"reason_code": reason, "accepted_citations": len(accepted), "proposals": []}
    if not isinstance(text, str) or len(text) > 20000 or reason == "response_limit":
        return summary
    try:
        payload = decode(text)
    except (ValueError, TypeError, RecursionError):
        return summary
    entries = payload.get("proposals") if isinstance(payload, dict) else None
    if not isinstance(entries, list) or len(entries) > 12:
        return summary
    fields = STRUCTURED_PROPOSAL["properties"]
    for item in entries:
        if not isinstance(item, dict):
            summary["proposals"].append({"object": False})
            continue
        evidence = item.get("evidence")
        summary["proposals"].append({
            "unexpected_scope_fields": [key for key in _SCOPE_FIELDS if key in item],
            "missing_fields": sorted(fields.keys() - item.keys()),
            "other_extra_field_count": len(item.keys() - fields.keys() - set(_SCOPE_FIELDS)),
            "evidence_count": len(evidence) if isinstance(evidence, list) else None,
        })
    return summary
