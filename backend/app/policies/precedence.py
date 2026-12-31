from app.policies.types import PolicyChunk, PolicyContext, PolicyDecision, RuleKey


def applicability(
    chunk: PolicyChunk, context: PolicyContext
) -> tuple[bool | None, tuple[str, ...]]:
    if chunk.effective_date > context.as_of:
        return False, ()
    if chunk.rule is None:
        return True, ()
    scope = chunk.rule.scope
    missing = []
    for field, allowed in (
        ("region", scope.regions),
        ("tier", scope.tiers),
        ("status", scope.statuses),
        ("order_id", scope.order_ids),
    ):
        actual = getattr(context, field)
        if allowed and actual is None:
            missing.append(field)
        elif allowed and actual not in allowed:
            return False, ()
    for field in ("defective", "chaos_mode"):
        expected = getattr(scope, field)
        actual = getattr(context, field)
        if expected is not None:
            if actual is None:
                missing.append(field)
            elif actual != expected:
                return False, ()
    purchase_constraints = (
        scope.purchased_from,
        scope.purchased_before,
        scope.min_age_days,
        scope.max_age_days,
    )
    if any(value is not None for value in purchase_constraints):
        if context.purchased_on is None:
            missing.append("purchased_on")
        else:
            age = (context.as_of - context.purchased_on).days
            if scope.purchased_from and context.purchased_on < scope.purchased_from:
                return False, ()
            if scope.purchased_before and context.purchased_on >= scope.purchased_before:
                return False, ()
            if scope.min_age_days is not None and age < scope.min_age_days:
                return False, ()
            if scope.max_age_days is not None and age > scope.max_age_days:
                return False, ()
    return (None, tuple(sorted(missing))) if missing else (True, ())


class PolicyResolver:
    def __init__(self, chunks: tuple[PolicyChunk, ...]):
        self.chunks = chunks

    def superseded(self, context: PolicyContext) -> set[str]:
        return {
            target
            for chunk in self.chunks
            if chunk.rule and applicability(chunk, context)[0] is True
            for target in chunk.rule.supersedes
        }

    def resolve(self, key: RuleKey, context: PolicyContext) -> PolicyDecision:
        superseded = self.superseded(context)
        candidates = []
        unknown = []
        removed = []
        for chunk in self.chunks:
            if chunk.rule is None or chunk.rule.key != key:
                continue
            state, missing = applicability(chunk, context)
            if state is False:
                continue
            if chunk.citation in superseded:
                removed.append(chunk.citation)
            elif state is None:
                unknown.append((chunk, missing))
            else:
                candidates.append(chunk)
        best = max((chunk.rule.priority for chunk in candidates), default=-1)
        # Missing facts must never turn an exception into an assumed default.
        blockers = [(chunk, missing) for chunk, missing in unknown if chunk.rule.priority >= best]
        shared = {"key": key, "superseded_citations": tuple(sorted(removed))}
        if blockers:
            refs = {chunk.citation for chunk in candidates}
            refs.update(chunk.citation for chunk, _ in blockers)
            return PolicyDecision(
                **shared,
                status="needs_context",
                citations=tuple(sorted(refs)),
                missing_fields=tuple(sorted({field for _, fields in blockers for field in fields})),
                reason="Applicable higher-priority exceptions require structured context.",
            )
        if not candidates:
            return PolicyDecision(**shared, status="not_applicable", reason="No applicable rule.")
        finalists = [chunk for chunk in candidates if chunk.rule.priority == best]
        newest = max(chunk.effective_date for chunk in finalists)
        winners = [chunk for chunk in finalists if chunk.effective_date == newest]
        refs = tuple(sorted(chunk.citation for chunk in winners))
        values = {(type(chunk.rule.value), chunk.rule.value) for chunk in winners}
        if len(values) > 1:
            return PolicyDecision(
                **shared,
                status="conflict",
                citations=refs,
                reason="Equal authority disagrees; escalate instead of guessing.",
            )
        return PolicyDecision(
            **shared,
            status="resolved",
            value=winners[0].rule.value,
            citations=refs,
            reason="Applicability, explicit supersession, priority, then effective date.",
        )
