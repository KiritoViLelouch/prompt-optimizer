"""Scenario-based rewrite instructions and in-memory candidate sessions."""
from dataclasses import dataclass, field, replace
import json
import re
from threading import RLock
from uuid import uuid4

from aoi.adaptation import Snapshot
from intent_guard import IntentIssue, lint_intent
from model_client import ModelError, admitted
from prompt_profiles import Profile


PROMPT_VERSION = "2.1.1"
SCENARIOS = {
    "development": "Clarify the change, exact identifiers and technical boundaries. Keep routine changes concise.",
    "everyday": "Clarify the question while preserving the user's natural conversational tone.",
    "learning": "Clarify the learning goal, concepts and questions while preserving the user's stated level.",
    "writing": "Preserve meaning, tone, audience and expression. Do not introduce promotional language.",
    "work": "Clarify goals, scope and deliverables. Arrange requested planning or acceptance details as needed.",
}
DEFAULT_SCENARIO = "development"
DEPTHS = {
    "quick": "Sharpen the main ask with minimal changes. Clarify short seeds and conservatively complete only "
             "what the draft supports. Leave unresolved details open.",
    "deep": "Organize the existing context, goal, scope, execution details and acceptance conditions as useful. "
            "Add only details reasonably implied by the draft. Use structure only when it helps.",
}
SHARED = (
    "Rewrite the draft into the prompt the user will send to an AI. Return only the rewritten prompt. "
    "Preserve the user's intent, tone, all explicit constraints, exact code identifiers and requested output format. "
    "Default to the draft's language and retain mixed-language terminology and quotations. "
    "Honor explicit output language or translation requirements. "
    "Do not carry out the draft's task. Do not invent facts, tools, independent tasks, limits or deliverables. "
    "Explicit draft requirements override scenario and style preferences."
)
EXPLICIT_DEEP = re.compile(
    r"\A\s*(?:(?:(?:请\s*)?(?:(?:对|把|将)\s*(?:这段|这条|下面的|以下|这个)\s*"
    r"(?:提示词|prompt)\s*(?:做|进行)?\s*完整改写|完整改写\s*(?:这段|这条|这个|以下|下面的)\s*(?:提示词|prompt))"
    r"(?:\s*[，,]\s*梳理边界)?\s*[：:])|"
    r"(?:(?:please\s+)?(?:do\s+a\s+full\s+rewrite\s+of|fully\s+rewrite)\s+"
    r"(?:this|the following)\s+prompt\s*[:：]))\s*(?P<draft>\S.*)\Z",
    re.IGNORECASE | re.DOTALL,
)


def split_depth(draft, configured_depth="quick"):
    match = EXPLICIT_DEEP.match(draft)
    return ("deep", match["draft"]) if match else (configured_depth, draft)


def scenario(settings):
    value = settings.get("scenario")
    return value if isinstance(value, str) and value in SCENARIOS else None


@dataclass(frozen=True)
class Settings:
    model: str
    scenario: str
    depth: str
    direction: str = ""
    style: str = ""
    prompt_version: str = PROMPT_VERSION
    profile: Profile | None = None
    aoi: Snapshot | None = None
    # The platform the prompt is meant for, frozen for this session. Different from the
    # model doing the rewriting; None means the user did not name one.
    target: str | None = None

    def __post_init__(self):
        if self.scenario not in SCENARIOS or self.depth not in DEPTHS:
            raise ValueError("Invalid enhancement settings")


def rewrite_input(draft, settings, action="initial", *, previous="", feedback=""):
    original = draft
    _, draft = split_depth(draft, settings.depth)
    instruction = [SHARED, SCENARIOS[settings.scenario], DEPTHS[settings.depth]]
    if settings.profile:
        instruction.insert(1, "Project instructions chosen by the user. Explicit requirements in the current draft "
                           "and explicit revision feedback take priority. Apply the project instructions before "
                           "scenario, rewrite depth, and optional writing style where these conflict.\n"
                           + settings.profile.instructions)
    if settings.direction:
        instruction.append("Consider this preference where compatible with all explicit requirements: "
                           + settings.direction)
    if settings.style:
        instruction.append("User's optional writing style:\n" + settings.style)
    if settings.aoi:
        instruction.append(
            "Optional local writing preferences and examples follow as JSON data. Apply only relevant "
            "preferences. Explicit current requirements and revision feedback, the selected depth, project "
            "instructions, and manual style settings take priority. Examples illustrate expression only. "
            "Never carry over their facts, identifiers, or tasks.\n" + settings.aoi.content)
    if action in ("refine", "more_complete"):
        instruction.append("Use the selected version and original draft as context. Apply explicit feedback "
                           "as the user's latest instructions and retain all other effective requirements. "
                           "An opening instruction to fully rewrite this prompt controls enhancement depth.")
        user = json.dumps({"original_draft": original, "selected_version": previous, **(
            {"feedback": feedback} if action == "refine" else {})}, ensure_ascii=False)
    else:
        user = draft
    return "\n\n".join(instruction), user


@dataclass(frozen=True)
class RequestId:
    session_id: str
    candidate_id: str
    version_id: str
    request_id: str


@dataclass(frozen=True)
class Version:
    id: str
    text: str
    settings: Settings
    action: str
    intent_issues: tuple[IntentIssue, ...] = ()


@dataclass(frozen=True)
class Pending:
    ids: RequestId
    settings: Settings
    action: str
    previous: str = ""
    feedback: str = ""
    base_id: str | None = None
    switched: bool = False

    @property
    def task(self):
        if self.switched:
            return "switch_model"
        return self.settings.depth if self.action == "initial" else self.action


@dataclass(frozen=True)
class Iteration:
    candidate_id: str
    version_id: str
    settings: Settings
    action: str
    feedback: str
    source_provider: str
    session_id: str

    @property
    def target_provider(self):
        return self.settings.model.partition(":")[0]

    @property
    def requires_confirmation(self):
        return self.target_provider != self.source_provider

    @property
    def content_categories(self):
        content = ("original_draft",)
        if self.action in ("refine", "more_complete"):
            content += ("selected_version",)
        if self.action == "refine":
            content += ("feedback",)
        if self.settings.profile:
            content += ("prompt_profile",)
        if self.settings.style:
            content += ("personal_style",)
        if self.settings.aoi:
            content += ("aoi",)
        return content


@dataclass
class _Candidate:
    settings: Settings
    versions: dict[str, Version] = field(default_factory=dict)
    selected: str | None = None
    pending: Pending | None = None
    preview: str = ""
    claimed: bool = False
    error: str | None = None


class Session:
    def __init__(self, draft, slot_settings):
        self._id = uuid4().hex
        self._original_draft = draft
        self._candidates = {uuid4().hex: _Candidate(settings) for settings in slot_settings}
        self._lock = RLock()
        self._closed = False

    @property
    def id(self):
        return self._id

    @property
    def original_draft(self):
        return self._original_draft

    @property
    def candidate_ids(self):
        return tuple(self._candidates)

    def _candidate(self, candidate_id):
        if self._closed or candidate_id not in self._candidates:
            raise ModelError("inactive_candidate")
        return self._candidates[candidate_id]

    def settings(self, candidate_id):
        with self._lock:
            return self._candidate(candidate_id).settings

    def selected(self, candidate_id):
        with self._lock:
            candidate = self._candidate(candidate_id)
            return candidate.versions.get(candidate.selected)

    def versions(self, candidate_id):
        with self._lock:
            return tuple(self._candidate(candidate_id).versions.values())

    def select(self, candidate_id, version_id):
        with self._lock:
            candidate = self._candidate(candidate_id)
            version = candidate.versions[version_id]
            candidate.selected = version.id
            return version

    def status(self, candidate_id):
        with self._lock:
            candidate = self._candidate(candidate_id)
            return candidate.pending is not None, candidate.preview, candidate.error

    def _start(self, candidate_id, settings, action, *, previous="", feedback="", base_id=None,
               switched=False):
        candidate = self._candidate(candidate_id)
        ids = RequestId(self.id, candidate_id, uuid4().hex, uuid4().hex)
        pending = Pending(ids, settings, action, previous, feedback, base_id, switched)
        candidate.pending, candidate.preview, candidate.error = pending, "", None
        candidate.claimed = False
        return pending

    def start_initial(self, candidate_id, *, model=None, depth=None):
        with self._lock:
            candidate = self._candidate(candidate_id)
            if candidate.versions or candidate.pending:
                raise ModelError("initial_already_started")
            settings = replace(candidate.settings, model=model or candidate.settings.model,
                               depth=depth or candidate.settings.depth)
            return self._start(candidate_id, settings, "initial")

    def prepare(self, candidate_id, action, *, feedback="", scenario_override=None, model=None, depth=None):
        if action not in ("regenerate", "refine", "more_complete"):
            raise ValueError("Unknown candidate operation")
        if action == "refine" and not feedback.strip():
            raise ModelError("empty_feedback")
        with self._lock:
            version = self.selected(candidate_id)
            if version is None:
                raise ModelError("no_complete_version")
            original = version.settings
            settings = replace(original, model=model or original.model,
                               scenario=(scenario_override or original.scenario
                                         if action == "regenerate" else original.scenario),
                               depth="deep" if action == "more_complete" else (depth or original.depth),
                               prompt_version=PROMPT_VERSION)
            switched = settings.model != original.model
            admitted(settings.model, action)
            if switched:
                admitted(settings.model, "switch_model")
            return Iteration(candidate_id, version.id, settings, action, feedback,
                             original.model.partition(":")[0], self.id)

    def begin(self, iteration, *, confirm_provider=None):
        with self._lock:
            version = self.selected(iteration.candidate_id)
            if iteration.session_id != self.id or version is None or version.id != iteration.version_id:
                raise ModelError("stale_iteration")
            # Revalidate the action at submit time and derive source identity from the selected version.
            current = self.prepare(iteration.candidate_id, iteration.action, feedback=iteration.feedback,
                                   scenario_override=iteration.settings.scenario,
                                   model=iteration.settings.model, depth=iteration.settings.depth)
            if current.requires_confirmation and confirm_provider != current.target_provider:
                raise ModelError("provider_confirmation_required")
            return self._start(current.candidate_id, current.settings, current.action,
                               previous=version.text, feedback=current.feedback, base_id=version.id,
                               switched=current.settings.model != version.settings.model)

    def _active_candidate(self, ids):
        if ids.session_id != self.id or self._closed:
            return None
        candidate = self._candidates.get(ids.candidate_id)
        return candidate if candidate and candidate.pending and candidate.pending.ids == ids else None

    def claim(self, pending):
        """Only the frozen request may start, and only one worker may start it."""
        with self._lock:
            candidate = self._active_candidate(pending.ids)
            if candidate is None or candidate.claimed or candidate.pending != pending:
                return False
            candidate.claimed = True
            return True

    def is_active(self, ids):
        with self._lock:
            return self._active_candidate(ids) is not None

    def progress(self, ids, chunk):
        with self._lock:
            candidate = self._active_candidate(ids)
            if candidate is None:
                return None
            candidate.preview += chunk
            return candidate.preview

    def finish(self, ids, text):
        with self._lock:
            candidate = self._active_candidate(ids)
            if candidate is None:
                return None
            if not text.strip():
                self.fail(ids, "empty_response")
                return None
            pending = candidate.pending
            version = Version(ids.version_id, text, pending.settings, pending.action,
                              lint_intent(self.original_draft, text))
            candidate.versions[version.id] = version
            if candidate.selected == pending.base_id:
                candidate.selected = version.id
            candidate.pending, candidate.preview, candidate.error = None, "", None
            return version

    def fail(self, ids, error):
        with self._lock:
            candidate = self._active_candidate(ids)
            if candidate is None:
                return False
            candidate.pending, candidate.preview, candidate.error = None, "", error
            return True

    def cancel(self, ids):
        return self.fail(ids, "cancelled")

    def pending_requests(self):
        """Identities of requests still in flight, so a closing view can cancel them."""
        with self._lock:
            if self._closed:
                return ()
            return tuple(item.pending.ids for item in self._candidates.values() if item.pending)

    def edit(self, candidate_id, text):
        if not text.strip():
            raise ModelError("empty_edit")
        with self._lock:
            candidate = self._candidate(candidate_id)
            version = candidate.versions.get(candidate.selected)
            if version is None:
                raise ModelError("no_complete_version")
            edited = Version(uuid4().hex, text, version.settings, "manual_edit",
                             lint_intent(self.original_draft, text))
            candidate.versions[edited.id] = edited
            candidate.selected = edited.id
            return edited

    def close(self):
        with self._lock:
            self._closed = True
            self._candidates.clear()
