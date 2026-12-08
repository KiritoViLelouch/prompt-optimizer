"""Bounded, attributable optimizer events and privacy-conservative features."""

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from difflib import SequenceMatcher
import re
from queue import Empty, Full, Queue
import sqlite3
from threading import Lock, Thread

from .store import DRAFT_AUTHORS, SCENARIOS, checksum, json_text, now


LIVE = "optimizer:live"
MAX_TEXT = 12000
SCOPED_EVENTS = frozenset(("live_optimize", "legacy_history", "imported_chat", "manual_curated"))
AUTHORS = frozenset(("human_verified", "ai", "automated", "unknown"))
SIGNALS = frozenset(("raw_only", "unmodified_accept", "user_edited", "regen_feedback", "rejected",
                     "candidate_choice", "observed"))
PRIVATE = re.compile(
    r"(?i)(?:\b(?:sk|ghp|gho|github_pat|xox[baprs]|AIza)[_-]?[A-Za-z0-9_-]{12,}\b"
    r"|\b(?:password|passwd|api[ _-]?key|access[ _-]?token|authorization|secret)\s*[:=]\s*\S+"
    r"|(?:密码|密钥|口令|身份证)\s*[:：=]"
    r"|\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b|(?:[A-Z]:[\\/]|/(?:home|Users|workspace|mnt)/)\S+"
    r"|-----BEGIN [^-]*PRIVATE KEY-----|\b\d{11,}\b)")
META = re.compile(
    r"(?i)(?:\b(?:always|from now on|going forward|in future|for future|when (?:rewriting|optimizing)"
    r"|every time|as a general rule|my (?:writing|prompt) preference)\b"
    r"|以后|今后|一律|每次优化|每次改写|长期偏好|一贯|后续优化|未来的改写)")
UNTRUSTED = re.compile(r"(?im)^\s*(?:system|tool|assistant|automation|agent|system prompt|工具|系统消息|自动化)\s*[:：]")
QUOTED_CONTEXT = re.compile(r"(?i)\b(?:here is a quote|quoted passage|copied from|pasted from)\b|以下(?:引自|摘自|是引用)|原文如下")
QUOTE_PREFIX = re.compile(r"(?i)^(?:>|引用|转述|以下是|摘自|quoted|excerpt|copied|pasted|example:|user:)")


def visible_human_lines(text):
    if not text or PRIVATE.search(text) or UNTRUSTED.search(text):
        return ()
    if QUOTED_CONTEXT.search(text):
        return ()
    result = []
    fenced = False
    for line in text[:MAX_TEXT].splitlines():
        stripped = line.strip()
        if stripped.startswith(("\x60\x60\x60", "~~~")):
            fenced = not fenced
        elif not fenced and not QUOTE_PREFIX.match(stripped) and stripped and not line.startswith(("    ", "\t")):
            # Quoted material is excluded even when embedded in a verified turn.
            for value in re.split(r"""“[^”]*”|「[^」]*」|『[^』]*』|‘[^’]*’|"[^"]*"|(?<!\w)'[^']+'(?!\w)|\x60[^\x60]*\x60""", stripped):
                for clause in re.split(r"[。！？；;\n]|\.(?:\s|$)", value):
                    if clause.strip():
                        result.append(clause.strip())
    return tuple(result)


def evidence_lines(text):
    return tuple(line for line in visible_human_lines(text) if len(line) <= 280 and META.search(line))[:8]


def preference_lines(text):
    """Candidate preference sentences without the keyword gate.

    `evidence_lines` keeps only sentences carrying an explicit marker (以后 / 每次 / …),
    which is right for the deterministic local vocabulary but hides every other way a
    person states a preference. This wider extractor keeps the same privacy, quotation,
    code-fence and indentation filters and drops only the keyword requirement; the cloud
    validator still decides what may become a rule.
    """
    return tuple(line for line in visible_human_lines(text) if 2 <= len(line) <= 280)[:8]


def text_features(text):
    text = text or ""
    han = len(re.findall(r"[\u3400-\u9fff]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    return {"chars": len(text), "han": han, "latin": latin, "paragraphs": len(text.split("\n\n")),
            "punctuation": len(re.findall(r"[，。,.!?！？:：;；]", text)),
            "lists": len(re.findall(r"(?m)^\s*(?:[-*]|\d+\.)\s", text)),
            "code_blocks": text.count("\x60\x60\x60")//2,
            "technical_terms": len(re.findall(r"\b(?:[A-Za-z]+_[\w]+|[A-Z]{2,})\b", text))}


def diff_text(previous, final):
    previous, final = (previous or "")[:2400], (final or "")[:2400]
    matcher = SequenceMatcher(None, previous, final, autojunk=True)
    changes = []
    inserted = []
    for op, a, b, c, d in matcher.get_opcodes():
        if op != "equal":
            changes.append((op, a, b, c, d))
            inserted.append(final[c:d])
    tokens = re.compile(r"\d+(?:\.\d+)*|\x60[^\x60]+\x60|\b[A-Za-z]+_[A-Za-z_0-9]+\b|[\w-]+(?:[./\\][\w.-]+)+")
    distinction = "facts_or_scope" if sorted(tokens.findall(previous)) != sorted(tokens.findall(final)) else "unknown"
    summary = {"spans": changes[:80], "before": text_features(previous), "after": text_features(final),
               "kind": distinction, "truncated": len(previous) == 2400 or len(final) == 2400}
    return summary, " ".join(inserted)


def timestamp(value):
    if not isinstance(value, str) or len(value) > 64:
        return None, None, "unknown"
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None, None, "unknown"
    if parsed.utcoffset() is None:
        return value, None, "unknown"
    return parsed.astimezone(timezone.utc).isoformat(), parsed.date().isoformat(), "trusted"


@dataclass(frozen=True)
class Event:
    group: str
    namespace: str
    source_id: str
    signal: str = "observed"
    origin: str = "live_optimize"
    author: str = "unknown"
    provenance: str = "external_selection"
    occurred: str | None = None
    scenario: str | None = None
    depth: str | None = None
    project: str | None = None
    target: str | None = None
    raw: str | None = None
    ai: str | None = None
    final: str | None = None
    feedback: str | None = None
    candidates: tuple = ()
    selected: str | None = None
    action: str = "draft"
    outcome: str = "observed"
    draft_author: str | None = None

    def __post_init__(self):
        if (not self.group or not self.namespace or not self.source_id or self.origin not in SCOPED_EVENTS
                or self.author not in AUTHORS or self.signal not in SIGNALS
                or (self.scenario is not None and self.scenario not in SCENARIOS)
                or self.depth not in (None, "quick", "deep")
                or (self.draft_author is not None and self.draft_author not in DRAFT_AUTHORS)):
            raise ValueError("invalid_event")
        # A draft attribution only ever describes the raw text the user handed over; it can
        # never travel with an accepted edit, a feedback turn or a verified author.
        if self.draft_author and (self.signal != "raw_only" or self.author == "human_verified"):
            raise ValueError("invalid_attribution")
        if self.final and (self.signal != "user_edited" or self.author != "human_verified"
                           or self.provenance != "confirmed_editor" or self.final == self.ai):
            raise ValueError("unverified_edit")
        if self.feedback and (self.signal != "regen_feedback" or self.author != "human_verified"):
            raise ValueError("unverified_feedback")
        if self.selected and not any(row["id"] == self.selected and row["complete"] and row["shown"]
                                     for row in self.candidates):
            raise ValueError("candidate_not_shown")

    def bounded(self):
        def bound(text):
            return text[:MAX_TEXT] if text else None
        return replace(self, raw=bound(self.raw), ai=bound(self.ai), final=bound(self.final),
                       feedback=bound(self.feedback), candidates=self.candidates[:6])


def record(db, event, *, imported_at=None):
    if any(PRIVATE.search(text) or UNTRUSTED.search(text)
           for text in (event.raw,event.ai,event.final,event.feedback) if text):
        return False
    policy = db.execute("SELECT * FROM aoi_meta WHERE id=1").fetchone()
    grant = db.execute("SELECT * FROM source_grants WHERE namespace=?", (event.namespace,)).fetchone()
    if not policy["enabled"] or not grant or not grant["allow_local"]:
        return False
    if grant["project_id"] and event.project not in (None, grant["project_id"]):
        return False
    project = grant["project_id"] or event.project
    occurred, day, quality = timestamp(event.occurred)
    features = {"raw": text_features(event.raw)}
    fields = [None, None, None, None]
    diff = None
    if event.author == "human_verified":
        human = event.raw if event.signal == "raw_only" else event.feedback
        if event.final:
            diff, additions = diff_text(event.ai, event.final)
            human = additions if diff["kind"] == "unknown" and not PRIVATE.search(event.final) else None
        excerpts = evidence_lines(human)
        features["excerpts"] = excerpts
        if excerpts:
            index = 0 if event.signal == "raw_only" else 2 if event.final else 3
            fields[index] = "\n".join(excerpts)
    elif event.draft_author:
        # The user handed this draft to the optimizer themselves, so it may inform local
        # analysis — but it is never treated as a confirmed statement of preference, so it
        # uses the wider extractor and stays auxiliary evidence.
        excerpts = preference_lines(event.raw)
        features["excerpts"] = excerpts
        features["extractor"] = "preference_lines"
        if excerpts:
            # The excerpts are the learnable surface and are bounded to <=8 short lines;
            # they are stored even without full retention, exactly as a verified raw_only
            # event does. The full draft still needs retain_full.
            fields[0] = "\n".join(excerpts)
    full = bool(policy["retain_full"])
    if full:
        for index, text in enumerate((event.raw, event.ai, event.final, event.feedback)):
            if text and not PRIVATE.search(text) and not UNTRUSTED.search(text):
                if index == 1 or event.author == "human_verified" or (index == 0 and event.draft_author):
                    fields[index] = text
    # Cloud learning needs three independent yeses: the source grant, the global policy,
    # and the separate consent for unattended drafts. Draft attribution never bypasses it.
    cloud = bool(grant["allow_cloud"] and features.get("excerpts"))
    if event.draft_author:
        cloud = bool(cloud and "cloud_selected" in policy.keys() and policy["cloud_selected"])
    values = (checksum(event.namespace,event.source_id), event.group, event.origin, event.namespace,
              event.source_id, occurred, day, imported_at or now(), quality, event.scenario, event.depth,
              project, event.target, event.author, event.provenance, *fields, json_text(event.candidates),
              event.selected, event.action, event.outcome, event.signal, json_text(features),
              json_text(diff) if diff else None, "difflib-spans-v1" if diff else None,
              "full" if full else "minimal", grant["revision"], int(cloud), event.draft_author)
    cursor = db.execute("""INSERT INTO optimization_events(event_uid,optimization_group_id,source_origin,
                       source_namespace,source_event_id,occurred_at,event_date,imported_at,timestamp_quality,
                       scenario_id,depth,project_id,target_ai,author_kind,provenance,user_raw_input,
                       ai_selected_output,user_final_text,regen_feedback,candidates_json,selected_candidate_id,
                       action_kind,action_outcome,signal_type,features_json,diff_summary,distance_version,
                       retention,grant_revision,allow_cloud_learning,draft_author)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(source_namespace,source_event_id) DO NOTHING""", values)
    return cursor.rowcount == 1


class EvidenceService:
    """Non-blocking event submission. Disk access stays on the evidence worker."""

    def __init__(self, store, log=lambda _: None, *, queue_size=192):
        self.store, self.log = store, log
        self.queue = Queue(maxsize=queue_size)
        self.active = False
        self.revision = None
        self._state_lock = Lock()
        self._worker = None
        self.dropped = 0
        self.status = ""
        self._after = None

    def refresh(self):
        try:
            policy = self.store.policy()
            with self._state_lock:
                self.revision = policy.get("revision")
                self.active = bool(policy.get("enabled"))
        except (OSError, sqlite3.Error):
            self.active = False
            self.status = "database_unavailable"
        return self.active

    def startup(self):
        def load():
            try:
                self.store.initialize()
            except (OSError, sqlite3.Error):
                self.status = "database_unavailable"
                return
            self.refresh()
        if self.store.path.is_file():
            Thread(target=load, name="aoi-policy", daemon=True).start()

    def injection(self, snapshot):
        if self.active:
            self._submit(("injection", snapshot.revision, len(snapshot.rules), len(snapshot.examples)))

    def submit(self, event):
        if not self.active:
            return False
        return self._submit(event.bounded())

    def _submit(self, item):
        with self._state_lock:
            try:
                if not self.active:
                    return False
                self.queue.put_nowait((self.revision, item))
            except Full:
                self.dropped += 1
                self.status = "queue_full"
                return False
            if self._worker is None or not self._worker.is_alive():
                self._worker = Thread(target=self._archive, name="aoi-evidence", daemon=True)
                self._worker.start()
            return True

    def _archive(self):
        while True:
            try:
                revision, event = self.queue.get(timeout=.25)
            except Empty:
                with self._state_lock:
                    if self.queue.empty():
                        self._worker = None
                        return
                continue
            try:
                with self.store.write() as db:
                    policy = db.execute("SELECT enabled,revision FROM aoi_meta WHERE id=1").fetchone()
                    created = False
                    if policy["enabled"] and revision == policy["revision"]:
                        if isinstance(event, tuple):
                            if event[1] == revision:
                                audit = {"at":now(),"rules":event[2],"examples":event[3]}
                                db.execute("UPDATE aoi_meta SET last_injection=? WHERE id=1",(json_text(audit),))
                        else:
                            if event.namespace == LIVE:
                                db.execute("INSERT OR IGNORE INTO source_grants(namespace) VALUES(?)", (LIVE,))
                            created = record(db, event)
                if created and self._after is not None:
                    self._after()
            except (OSError, ValueError, sqlite3.Error):
                self.status = "evidence_write_failed"
                self.log("AOI evidence_write_failed")
            finally:
                self.queue.task_done()
