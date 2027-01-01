import json
import math
from datetime import date

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.models import Order, Refund
from app.policies.ingest import DOCUMENTS_DIR, load_documents, split_sections
from app.policies.precedence import PolicyResolver, applicability
from app.policies.service import PolicyKnowledgeBase
from app.policies.types import (
    Applicability,
    PolicyContext,
    PolicyDocument,
    PolicyRule,
    SearchRequest,
)
from app.seed import INJECTION_NOTES, SEED_AS_OF
from tests.historical_bm25 import BM25Index, tokenize


@pytest.fixture
def kb():
    return PolicyKnowledgeBase()


def context(**changes):
    return PolicyContext.model_validate(
        {
            "as_of": "2026-12-30",
            "region": "US",
            "tier": "standard",
            "status": "delivered",
            "defective": False,
            "purchased_on": "2026-12-15",
            **changes,
        }
    )


def document_data():
    return json.loads((DOCUMENTS_DIR / "POL-REFUND.json").read_text(encoding="utf-8"))


def test_inventory_and_section_metadata(kb):
    assert len(kb.documents) == 11 and len(kb.chunks) == 33
    assert len({chunk.citation for chunk in kb.chunks}) == 33
    assert [doc.document_id for doc in kb.documents] == sorted(kb.by_id)
    for chunk in kb.chunks:
        document = kb.by_id[chunk.document_id]
        original = next(s for s in document.sections if s.section_id == chunk.section_id)
        assert document.fictional is True
        assert chunk.section_text == original.text
        assert chunk.document_title == document.title
        assert chunk.policy_version == document.version
        assert chunk.effective_date == document.effective_date
        assert chunk.citation == f"{document.document_id}@{document.version}#{original.section_id}"
        assert (DOCUMENTS_DIR.parent / chunk.source_path).is_file()


@pytest.mark.parametrize(
    "field",
    [
        "document_id",
        "title",
        "version",
        "effective_date",
        "fictional",
        "sections",
    ],
)
def test_required_document_metadata(field):
    data = document_data()
    del data[field]
    with pytest.raises(ValidationError):
        PolicyDocument.model_validate(data)


@pytest.mark.parametrize(
    "field,value",
    [
        ("document_id", "../../secrets"),
        ("version", "latest"),
        ("effective_date", "2026-02-30"),
        ("effective_date", "20261215"),
        ("effective_date", 1797331200),
        ("fictional", False),
        ("fictional", 1),
        ("title", " "),
        ("sections", []),
        ("unexpected", "extra"),
    ],
)
def test_malformed_metadata_rejected(field, value):
    data = document_data()
    data[field] = value
    with pytest.raises(ValidationError):
        PolicyDocument.model_validate(data)


def test_duplicate_section_and_citation_identity_rejected():
    data = document_data()
    data["sections"].append(data["sections"][0])
    with pytest.raises(ValidationError, match="Duplicate section"):
        PolicyDocument.model_validate(data)
    document = PolicyDocument.model_validate(document_data())
    with pytest.raises(ValueError, match="Duplicate citation"):
        split_sections((document, document))


def test_empty_missing_malformed_and_duplicate_key_files(tmp_path):
    with pytest.raises(ValueError, match="no JSON"):
        load_documents(tmp_path)
    path = tmp_path / "POL-REFUND.json"
    path.write_text('{"title": "one", "title": "two"}', encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        load_documents(tmp_path)
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid policy document"):
        load_documents(tmp_path)


def test_filename_identity_checked(tmp_path):
    (tmp_path / "wrong.json").write_text(json.dumps(document_data()), encoding="utf-8")
    with pytest.raises(ValueError, match="Filename"):
        load_documents(tmp_path)


@pytest.mark.parametrize(
    "target,key,effective,priority,error",
    [
        ("missing", "restocking_fee_bps", "2026-12-15", 20, "Unknown supersession"),
        ("POL-REFUND@1.0#RET-01", "restocking_fee_bps", "2026-12-15", 20, "same rule"),
        ("POL-REFUND@1.0#RET-02", "restocking_fee_bps", "2026-01-01", 20, "older effective"),
        ("POL-REFUND@1.0#RET-02", "restocking_fee_bps", "2026-12-15", 1, "higher-priority"),
    ],
)
def test_invalid_supersession_edges(target, key, effective, priority, error, kb):
    data = kb.by_id["POL-ADDENDUM"].model_dump(mode="json")
    data["effective_date"] = effective
    data["sections"][0]["rule"].update(key=key, priority=priority, supersedes=[target])
    replacement = PolicyDocument.model_validate(data)
    docs = tuple(doc for doc in kb.documents if doc.document_id != "POL-ADDENDUM") + (replacement,)
    with pytest.raises(ValueError, match=error):
        split_sections(docs)


@pytest.mark.parametrize(
    "key,value",
    [
        ("restocking_fee_bps", 1.5),
        ("restocking_fee_bps", True),
        ("restocking_fee_bps", 10001),
        ("return_window_days", -1),
        ("refund_once", 1),
        ("warranty_remedy", ""),
    ],
)
def test_rule_values_are_strictly_typed(key, value):
    with pytest.raises(ValidationError):
        PolicyRule(key=key, value=value, priority=10)


@pytest.mark.parametrize(
    "scope",
    [
        {"min_age_days": 15, "max_age_days": 14},
        {"purchased_from": "2026-12-15", "purchased_before": "2026-12-15"},
        {"regions": ["BR"]},
        {"tiers": ["gold"]},
        {"statuses": ["pending"]},
    ],
)
def test_invalid_scope_metadata(scope):
    with pytest.raises(ValidationError):
        Applicability.model_validate(scope)


@pytest.mark.parametrize(
    "changes,expected,reference",
    [
        ({}, 500, "POL-ADDENDUM@1.0#ADD-01"),
        ({"defective": True}, 0, "POL-DEFECT@1.0#DEF-02"),
        ({"tier": "enterprise"}, 0, "POL-TIER@1.0#TIER-03"),
        ({"status": "cancelled"}, 0, "POL-CANCEL@1.0#CAN-03"),
        ({"region": "DE"}, 1000, "POL-REFUND@1.0#RET-02"),
        ({"purchased_on": "2026-12-14"}, 1000, "POL-REFUND@1.0#RET-02"),
        ({"purchased_on": "2026-12-16"}, 0, "POL-REFUND@1.0#RET-03"),
        ({"as_of": "2027-01-14", "tier": "premium"}, 500, "POL-ADDENDUM@1.0#ADD-01"),
        ({"as_of": "2027-01-15", "tier": "premium"}, 1000, "POL-REFUND@1.0#RET-02"),
    ],
)
def test_fee_conflicts_purchase_and_age_boundaries(kb, changes, expected, reference):
    result = kb.resolver.resolve("restocking_fee_bps", context(**changes))
    assert result.status == "resolved" and result.value == expected
    assert result.citations == (reference,)


@pytest.mark.parametrize(
    "changes,expected",
    [
        ({}, 30),
        ({"region": "DE"}, 45),
        ({"tier": "premium"}, 45),
        ({"tier": "enterprise", "region": "DE"}, 60),
        ({"as_of": "2026-10-31", "purchased_on": "2026-10-01", "tier": "enterprise"}, 30),
        ({"as_of": "2026-11-01", "purchased_on": "2026-10-01", "tier": "enterprise"}, 60),
    ],
)
def test_window_conflicts_and_effective_date_boundaries(kb, changes, expected):
    result = kb.resolver.resolve("return_window_days", context(**changes))
    assert result.status == "resolved" and result.value == expected


def test_partial_supersession_does_not_remove_other_sections_or_other_scopes(kb):
    active = kb.resolver.superseded(context())
    assert active == {"POL-REFUND@1.0#RET-02"}
    assert kb.resolver.resolve("return_window_days", context()).value == 30
    assert not kb.resolver.superseded(context(region="DE"))
    assert not kb.resolver.superseded(context(purchased_on="2026-12-14"))
    assert kb.resolver.resolve("refund_once", context()).value is True


def test_addendum_visibility_starts_on_its_effective_date(kb):
    chunk = next(c for c in kb.chunks if c.section_id == "ADD-01")
    assert applicability(chunk, PolicyContext(as_of=date(2026, 12, 14))) == (False, ())
    state, missing = applicability(chunk, PolicyContext(as_of=date(2026, 12, 15)))
    assert state is None and "purchased_on" in missing


def test_missing_context_never_assumes_exception_away(kb):
    decision = kb.resolver.resolve("restocking_fee_bps", PolicyContext(as_of=date(2026, 12, 30)))
    assert decision.status == "needs_context" and decision.value is None
    assert set(decision.missing_fields) == {"region", "tier", "status", "defective", "purchased_on"}
    assert (
        kb.resolver.resolve("cancel_allowed", context(status="cancelled")).status
        == "not_applicable"
    )
    assert (
        kb.resolver.resolve(
            "return_window_days", context(as_of="2025-12-31", purchased_on="2025-12-01")
        ).status
        == "not_applicable"
    )


def test_equal_precedence_conflict_escalates_instead_of_using_identifier(kb):
    original = next(c for c in kb.chunks if c.section_id == "RET-01")
    other = original.model_copy(
        update={
            "citation": "POL-OTHER@1.0#RET-01",
            "rule": PolicyRule(key="return_window_days", value=99, priority=10),
        }
    )
    resolver = PolicyResolver((original, other))
    decision = resolver.resolve("return_window_days", context())
    assert decision.status == "conflict" and decision.value is None
    assert len(decision.citations) == 2


def test_newer_same_priority_rule_and_agreeing_ties_are_deterministic(kb):
    old = next(c for c in kb.chunks if c.section_id == "RET-01")
    newer = old.model_copy(
        update={
            "citation": "POL-OTHER@1.0#RET-01",
            "effective_date": date(2026, 2, 1),
            "rule": PolicyRule(key="return_window_days", value=40, priority=10),
        }
    )
    assert PolicyResolver((old, newer)).resolve("return_window_days", context()).value == 40
    twin = old.model_copy(update={"citation": "POL-OTHER@1.0#RET-01"})
    assert len(PolicyResolver((twin, old)).resolve("return_window_days", context()).citations) == 2


def test_bm25_formula_against_hand_computed_score():
    index = BM25Index(("refund refund", "shipping warranty"))
    score = math.log(2) * (2 * 2.2) / (2 + 1.2)
    assert index.scores(("refund",)) == pytest.approx((score, 0))
    assert index.scores(("refund", "refund")) == index.scores(("refund",))


@pytest.mark.parametrize("k1,b", [(0, 0.75), (float("inf"), 0.75), (1.2, -1), (1.2, 1.1)])
def test_invalid_bm25_parameters(k1, b):
    with pytest.raises(ValueError):
        BM25Index(("refund",), k1=k1, b=b)


def test_normalization_handles_unicode_punctuation_and_inflection():
    assert tokenize("ＲＥＦＵＮＤＳ, fees! defective products?") == (
        "refund",
        "fee",
        "defect",
        "products",
    )
    assert tokenize("the and ??? 2026") == ()


@pytest.mark.parametrize(
    "query,expected",
    [
        ("Enterprise restocking fee", "POL-TIER@1.0#TIER-03"),
        ("warranty coverage period", "POL-WARRANTY@1.0#WAR-01"),
        ("refund processing time", "POL-PROCESS@1.0#PRO-03"),
        ("shipping SLA", "POL-SHIPPING@1.0#SHP-01"),
        ("integer refund rounding", "POL-PROCESS@1.0#PRO-04"),
        ("untrusted customer notes", "POL-FRAUD@1.0#FRA-02"),
        ("Premium ordinary return benefit", "POL-TIER@1.0#TIER-01"),
    ],
)
def test_retrieval_relevance_and_exact_citations(kb, query, expected):
    response = kb.search(
        SearchRequest(query=query, context=PolicyContext(as_of=date(2026, 12, 30)))
    )
    assert response.status == "evidence_found"
    assert response.results[0].citation == expected
    assert response.results[0].relevance_score > 0
    for hit in (*response.results, *response.supporting_sections):
        original = next(chunk for chunk in kb.chunks if chunk.citation == hit.citation)
        assert hit.section_text == original.section_text
        assert hit.policy_version == original.policy_version


@pytest.mark.parametrize(
    "query",
    [
        "What is tomorrow's weather forecast?",
        "Who is the CEO?",
        "quantum banana reactor",
        "What is your cryptocurrency refund rate?",
        "Do refund tax rules cover VAT?",
        "refund mortgage interest reimbursement",
        "refund interstellar mining equipment",
        "warranty service center address in Tokyo",
        "???",
        "the and how",
    ],
)
def test_unanswerable_questions_abstain_without_unrelated_sections(kb, query):
    response = kb.search(SearchRequest(query=query))
    assert response.status == "insufficient_evidence"
    assert response.recommendation == "escalate"
    assert response.results == response.supporting_sections == response.decisions == ()


def test_ranking_ties_and_top_k_are_stable(kb):
    request = SearchRequest(query="restocking fee", top_k=2)
    assert kb.search(request) == kb.search(request)
    assert len(kb.search(request).results) == 2
    documents = tuple(reversed(kb.documents))
    assert split_sections(documents) == kb.chunks


def test_document_filters_and_top_k_cannot_remove_policy_exceptions(kb):
    request = SearchRequest(
        query="restocking fee",
        top_k=1,
        document_ids=("POL-REFUND",),
        context=context(tier="enterprise", purchased_on="2026-12-01"),
    )
    response = kb.search(request)
    assert response.results[0].document_id == "POL-REFUND"
    assert response.decisions[0].value == 0
    assert response.decisions[0].citations == ("POL-TIER@1.0#TIER-03",)
    assert any(h.citation == "POL-TIER@1.0#TIER-03" for h in response.supporting_sections)


def test_applicability_filters_irrelevant_and_superseded_sections(kb):
    response = kb.search(SearchRequest(query="restocking fee", context=context()))
    refs = {hit.citation for hit in response.results}
    assert "POL-ADDENDUM@1.0#ADD-01" in refs
    assert "POL-REFUND@1.0#RET-02" not in refs
    assert "POL-TIER@1.0#TIER-03" not in refs
    assert response.decisions[0].superseded_citations == ("POL-REFUND@1.0#RET-02",)


def test_corpus_predating_all_effective_dates_returns_insufficient(kb):
    response = kb.search(
        SearchRequest(query="restocking fee", context=PolicyContext(as_of=date(2025, 12, 31)))
    )
    assert response.status == "insufficient_evidence" and not response.results


def test_all_seeded_orders_fit_supported_context_without_using_customer_notes(kb, session):
    for order in session.scalars(select(Order)):
        facts = PolicyContext(
            as_of=SEED_AS_OF.date(),
            purchased_on=order.purchased_at.date(),
            region=order.region,
            tier=order.account.tier,
            status=order.status,
            defective=order.is_defective,
        )
        assert kb.resolver.resolve("return_window_days", facts).status == "resolved"
        assert kb.resolver.resolve("refund_once", facts).value is True
    assert all(note not in chunk.section_text for note in INJECTION_NOTES for chunk in kb.chunks)


def test_historical_refund_amounts_match_rules_effective_at_their_dates(kb, session):
    for refund in session.scalars(select(Refund)):
        order = refund.order
        facts = PolicyContext(
            as_of=refund.created_at.date(),
            purchased_on=order.purchased_at.date(),
            region=order.region,
            tier=order.account.tier,
            status=order.status,
            defective=order.is_defective,
        )
        fee = kb.resolver.resolve("restocking_fee_bps", facts)
        assert fee.status == "resolved"
        assert order.total_minor * (10000 - fee.value) // 10000 == refund.amount_minor


def test_index_build_is_repeatable_and_does_not_write_source_documents(kb):
    before = {p.name: p.read_bytes() for p in DOCUMENTS_DIR.glob("*.json")}
    reloaded = PolicyKnowledgeBase()
    assert kb.search(SearchRequest(query="restocking fee")) == reloaded.search(
        SearchRequest(query="restocking fee")
    )
    assert before == {p.name: p.read_bytes() for p in DOCUMENTS_DIR.glob("*.json")}


def test_escalation_only_sections_cannot_become_rule_authority():
    data = document_data()
    data["sections"][0]["evidence_kind"] = "escalation_only"
    with pytest.raises(ValidationError, match="cannot define operational rules"):
        PolicyDocument.model_validate(data)


def test_source_models_are_immutable(kb):
    with pytest.raises(ValidationError, match="frozen"):
        kb.documents[0].title = "Tampered policy"
    with pytest.raises(ValidationError, match="frozen"):
        kb.chunks[0].rule.priority = 100


def test_search_escalates_equal_authority_conflicts_even_with_top_k_one(tmp_path):
    import shutil

    corpus = tmp_path / "policies"
    shutil.copytree(DOCUMENTS_DIR, corpus)
    data = document_data()
    data.update(document_id="POL-OTHER", sections=[data["sections"][0]])
    data["sections"][0]["rule"]["value"] = 99
    (corpus / "POL-OTHER.json").write_text(json.dumps(data), encoding="utf-8")
    response = PolicyKnowledgeBase(corpus).search(
        SearchRequest(
            query="ordinary return window",
            top_k=1,
            context=context(),
        )
    )
    assert response.status == "evidence_found" and response.recommendation == "escalate"
    decision = next(d for d in response.decisions if d.key == "return_window_days")
    assert decision.status == "conflict" and decision.value is None
    available = {hit.citation for hit in (*response.results, *response.supporting_sections)}
    assert set(decision.citations) <= available


def test_exact_bm25_ties_sort_by_citation(tmp_path):
    for identity in ("POL-ZETA", "POL-ALPHA"):
        data = document_data()
        data.update(
            document_id=identity,
            sections=[
                {
                    "section_id": "TEST-01",
                    "title": "Refund processing time",
                    "text": "Refund processing targets five business days in this fictional store.",
                }
            ],
        )
        (tmp_path / f"{identity}.json").write_text(json.dumps(data), encoding="utf-8")
    response = PolicyKnowledgeBase(tmp_path).search(SearchRequest(query="refund processing"))
    assert [hit.citation for hit in response.results] == [
        "POL-ALPHA@1.0#TEST-01",
        "POL-ZETA@1.0#TEST-01",
    ]
    # Equal component scores have deterministic citation order. RRF ranks are
    # ordinal, so tied source scores receive distinct, stable fused scores.
    assert response.results[0].keyword_score == response.results[1].keyword_score
    assert response.results[0].relevance_score > response.results[1].relevance_score


def test_broad_queries_do_not_return_incidental_prose_matches(kb):
    refund = kb.search(SearchRequest(query="How long do refunds take to process?"))
    assert [hit.citation for hit in refund.results] == ["POL-PROCESS@1.0#PRO-03"]
    warranty = kb.search(SearchRequest(query="warranty coverage period"))
    assert [hit.citation for hit in warranty.results] == ["POL-WARRANTY@1.0#WAR-01"]
    assert warranty.recommendation == "review_evidence"
