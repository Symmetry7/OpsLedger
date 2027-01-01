from datetime import UTC, date, datetime
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

Region = Literal["IN", "US", "DE"]
Tier = Literal["standard", "premium", "enterprise"]
Status = Literal["delivered", "cancelled", "shipped"]
RuleKey = Literal[
    "return_window_days",
    "restocking_fee_bps",
    "defect_window_days",
    "warranty_window_days",
    "warranty_remedy",
    "shipping_sla_business_days",
    "delay_escalation_business_days",
    "fraud_escalation_queue",
    "cancel_allowed",
    "refund_once",
    "approval_required",
    "refund_processing_business_days",
    "rounding_mode",
    "recovery_refund_allowed",
    "recovery_fee_bps",
]
RuleValue = StrictInt | StrictBool | StrictStr
DocumentID = Annotated[str, Field(pattern=r"^POL-[A-Z]+$", max_length=40)]
SectionID = Annotated[str, Field(pattern=r"^[A-Z]+-[0-9]{2}$", max_length=40)]


def iso_date(value):
    if type(value) is date:
        return value
    if isinstance(value, str):
        parsed = date.fromisoformat(value)
        if parsed.isoformat() == value:
            return parsed
    raise ValueError("Use an ISO calendar date: YYYY-MM-DD")


CalendarDate = Annotated[date, BeforeValidator(iso_date)]


class FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class PolicyContext(FrozenModel):
    as_of: CalendarDate = Field(default_factory=lambda: datetime.now(UTC).date())
    region: Region | None = None
    tier: Tier | None = None
    status: Status | None = None
    defective: StrictBool | None = None
    purchased_on: CalendarDate | None = None
    order_id: StrictStr | None = None
    chaos_mode: StrictBool | None = None

    @model_validator(mode="after")
    def chronological(self) -> Self:
        if self.purchased_on is not None and self.purchased_on > self.as_of:
            raise ValueError("purchased_on must not follow as_of")
        return self


class Applicability(FrozenModel):
    regions: tuple[Region, ...] = ()
    tiers: tuple[Tier, ...] = ()
    statuses: tuple[Status, ...] = ()
    defective: StrictBool | None = None
    order_ids: tuple[StrictStr, ...] = ()
    chaos_mode: StrictBool | None = None
    purchased_from: CalendarDate | None = None
    purchased_before: CalendarDate | None = None
    min_age_days: Annotated[StrictInt, Field(ge=0)] | None = None
    max_age_days: Annotated[StrictInt, Field(ge=0)] | None = None

    @model_validator(mode="after")
    def valid_bounds(self) -> Self:
        if self.purchased_from and self.purchased_before:
            if self.purchased_from >= self.purchased_before:
                raise ValueError("Purchase interval must be nonempty")
        if self.min_age_days is not None and self.max_age_days is not None:
            if self.min_age_days > self.max_age_days:
                raise ValueError("Age interval must be nonempty")
        return self


class PolicyRule(FrozenModel):
    key: RuleKey
    value: RuleValue
    priority: Annotated[StrictInt, Field(ge=0, le=100)]
    scope: Applicability = Applicability()
    supersedes: tuple[str, ...] = ()

    @model_validator(mode="after")
    def typed_value(self) -> Self:
        if self.key.endswith("_days") or self.key in {"restocking_fee_bps", "recovery_fee_bps"}:
            ceiling = 10_000 if self.key.endswith("_bps") else 3650
            if type(self.value) is not int or not 0 <= self.value <= ceiling:
                raise ValueError("Day and basis-point rules require bounded integers")
        elif self.key in {
            "cancel_allowed",
            "refund_once",
            "approval_required",
            "recovery_refund_allowed",
        }:
            if type(self.value) is not bool:
                raise ValueError("This rule requires a boolean")
        elif type(self.value) is not str or not self.value:
            raise ValueError("This rule requires nonempty text")
        return self


class PolicySection(FrozenModel):
    section_id: SectionID
    title: Annotated[StrictStr, Field(min_length=1, max_length=160)]
    text: Annotated[StrictStr, Field(min_length=30, max_length=8000)]
    rule: PolicyRule | None = None
    evidence_kind: Literal["policy", "escalation_only"] = "policy"

    @model_validator(mode="after")
    def escalation_is_not_rule_authority(self) -> Self:
        if self.evidence_kind == "escalation_only" and self.rule is not None:
            raise ValueError("Escalation-only sections cannot define operational rules")
        return self


class PolicyDocument(FrozenModel):
    document_id: DocumentID
    title: Annotated[StrictStr, Field(min_length=1, max_length=160)]
    version: Annotated[StrictStr, Field(pattern=r"^[0-9]+\.[0-9]+$")]
    effective_date: CalendarDate
    fictional: Literal[True]
    sections: Annotated[tuple[PolicySection, ...], Field(min_length=1, max_length=50)]

    @field_validator("fictional", mode="before")
    @classmethod
    def explicit_fictional_marker(cls, value):
        if value is not True:
            raise ValueError("Policies must be explicitly fictional")
        return value

    @model_validator(mode="after")
    def unique_sections(self) -> Self:
        ids = [section.section_id for section in self.sections]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate section ID within document")
        return self


class PolicyChunk(FrozenModel):
    document_id: DocumentID
    document_title: str
    section_id: SectionID
    section_title: str
    section_text: str
    policy_version: str
    effective_date: date
    citation: str
    source_path: str
    rule: PolicyRule | None
    evidence_kind: Literal["policy", "escalation_only"] = "policy"


class PolicySummary(FrozenModel):
    document_id: DocumentID
    title: str
    version: str
    effective_date: date
    fictional: Literal[True] = True
    section_count: int


class PolicyDecision(FrozenModel):
    key: RuleKey
    status: Literal["resolved", "needs_context", "conflict", "not_applicable"]
    value: RuleValue | None = None
    citations: tuple[str, ...] = ()
    superseded_citations: tuple[str, ...] = ()
    missing_fields: tuple[str, ...] = ()
    reason: str


class SearchRequest(FrozenModel):
    mode: Literal["vector", "hybrid"] = "hybrid"
    query: Annotated[StrictStr, Field(min_length=1, max_length=1000)]
    top_k: Annotated[StrictInt, Field(ge=1, le=20)] = 5
    context: PolicyContext = Field(default_factory=PolicyContext)
    document_ids: Annotated[tuple[DocumentID, ...], Field(max_length=10)] = ()


class SearchHit(PolicyChunk):
    relevance_score: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    matched_terms: tuple[str, ...]
    applicability: Literal["applicable", "needs_context"]
    keyword_score: float | None = None
    semantic_score: float | None = None


class SearchResponse(FrozenModel):
    retrieval_source: Literal[
        "postgresql_pgvector", "offline_test_double", "not_executed", "unknown"
    ] = "not_executed"
    retrieval_mode: Literal["vector", "hybrid"] = "hybrid"
    query: str
    normalized_query: str
    as_of: date
    status: Literal["evidence_found", "insufficient_evidence"]
    reason: Literal[
        "matched", "no_content_terms", "no_matching_sections", "low_coverage", "unsupported_scope"
    ]
    recommendation: Literal["review_evidence", "clarify_context", "escalate"]
    query_coverage: Annotated[float, Field(ge=0, le=1)]
    results: tuple[SearchHit, ...] = ()
    decisions: tuple[PolicyDecision, ...] = ()
    supporting_sections: tuple[SearchHit, ...] = ()
