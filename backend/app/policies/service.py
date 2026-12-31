from pathlib import Path

from app.policies.bm25 import BM25Index, tokenize
from app.policies.embedding import RetrievalUnavailable, reciprocal_rank_fusion
from app.policies.ingest import DOCUMENTS_DIR, load_documents, split_sections
from app.policies.precedence import PolicyResolver, applicability
from app.policies.types import (
    PolicySummary,
    SearchHit,
    SearchRequest,
    SearchResponse,
)

# Explicitly unsupported domains in FRA-03; prevent disclaimer matches becoming "evidence".
OUT_OF_SCOPE_TERMS = frozenset(
    (
        "tax taxes vat legal statutory lawsuit cryptocurrency crypto bitcoin mortgage weather ceo"
    ).split()
)
BROAD_TERMS = frozenset({"refund", "return", "fee", "process", "ship", "window", "warranty"})


class PolicyKnowledgeBase:
    def __init__(
        self,
        directory: Path = DOCUMENTS_DIR,
        *,
        min_score: float = 0.5,
        min_query_coverage: float = 0.8,
    ):
        if not 0 < min_query_coverage <= 1 or not 0 <= min_score < float("inf"):
            raise ValueError("Invalid evidence thresholds")
        self.documents = load_documents(directory)
        self.chunks = split_sections(self.documents)
        self.by_id = {document.document_id: document for document in self.documents}
        self.resolver = PolicyResolver(self.chunks)
        self.index = BM25Index(
            tuple(f"{chunk.section_title}\n{chunk.section_text}" for chunk in self.chunks)
        )
        self.min_score = min_score
        self.min_query_coverage = min_query_coverage
        self.embedding_index = None
        self.semantic_min_similarity = 0.6

    def inventory(self) -> tuple[PolicySummary, ...]:
        return tuple(
            PolicySummary(
                document_id=document.document_id,
                title=document.title,
                version=document.version,
                effective_date=document.effective_date,
                section_count=len(document.sections),
            )
            for document in self.documents
        )

    def search(self, request: SearchRequest) -> SearchResponse:
        terms = tuple(sorted(set(tokenize(request.query))))
        common = {
            "retrieval_mode": request.mode,
            "query": request.query,
            "normalized_query": " ".join(terms),
            "as_of": request.context.as_of,
        }

        def insufficient(reason, coverage=0.0):
            return SearchResponse(
                **common,
                status="insufficient_evidence",
                reason=reason,
                recommendation="escalate",
                query_coverage=coverage,
            )

        if not terms:
            return insufficient("no_content_terms")
        if OUT_OF_SCOPE_TERMS.intersection(terms):
            return insufficient("unsupported_scope")
        keyword_scores = self.index.scores(terms)
        semantic_scores = None
        scores = keyword_scores
        if request.mode != "bm25":
            if self.embedding_index is None:
                raise RetrievalUnavailable("Local semantic retrieval is not configured")
            semantic_scores = self.embedding_index.scores(request.query)
            scores = (
                semantic_scores
                if request.mode == "vector"
                else reciprocal_rank_fusion(
                    keyword_scores, semantic_scores, [c.citation for c in self.chunks]
                )
            )
        superseded = self.resolver.superseded(request.context)
        qualified = []
        hits_by_citation = {}
        for position, (chunk, score) in enumerate(zip(self.chunks, scores, strict=True)):
            state, _ = applicability(chunk, request.context)
            if state is False or chunk.citation in superseded or chunk.evidence_kind != "policy":
                continue
            matched = tuple(term for term in terms if self.index.frequencies[position][term])
            hit = SearchHit(
                **chunk.model_dump(),
                relevance_score=round(score, 6),
                matched_terms=matched,
                applicability="applicable" if state is True else "needs_context",
                keyword_score=keyword_scores[position] if semantic_scores is not None else None,
                semantic_score=semantic_scores[position] if semantic_scores is not None else None,
            )
            hits_by_citation[chunk.citation] = hit
            if request.document_ids and chunk.document_id not in request.document_ids:
                continue
            if set(terms) <= BROAD_TERMS and not set(terms).intersection(
                tokenize(chunk.section_title)
            ):
                continue
            # Repeated words do not inflate coverage. OOV words remain in the denominator.
            lexical = (
                keyword_scores[position] >= self.min_score
                and len(matched) >= min(2, len(terms))
                and len(matched) / len(terms) >= self.min_query_coverage
            )
            semantic = (
                semantic_scores is not None
                and semantic_scores[position] >= self.semantic_min_similarity
            )
            if (
                request.mode == "bm25"
                and lexical
                or request.mode == "vector"
                and semantic
                or request.mode == "hybrid"
                and (lexical or semantic)
            ):
                qualified.append((score, hit))
        qualified.sort(key=lambda pair: (-pair[0], pair[1].citation))
        results = tuple(hit for _, hit in qualified[: request.top_k])
        if not results:
            return insufficient("no_matching_sections")
        coverage = len({term for hit in results for term in hit.matched_terms}) / len(terms)
        if request.mode == "bm25" and coverage < self.min_query_coverage:
            return insufficient("low_coverage", round(coverage, 6))
        keys = sorted({hit.rule.key for hit in results if hit.rule})
        decisions = tuple(self.resolver.resolve(key, request.context) for key in keys)
        # Resolve against the full corpus; top_k and document filters cannot suppress exceptions.
        listed = {hit.citation for hit in results}
        supporting = tuple(
            hits_by_citation[reference]
            for reference in sorted({ref for decision in decisions for ref in decision.citations})
            if reference not in listed
        )
        recommendation = "review_evidence"
        if any(decision.status == "conflict" for decision in decisions):
            recommendation = "escalate"
        elif any(decision.status == "needs_context" for decision in decisions):
            recommendation = "clarify_context"
        return SearchResponse(
            **common,
            status="evidence_found",
            reason="matched",
            recommendation=recommendation,
            query_coverage=round(coverage, 6),
            results=results,
            decisions=decisions,
            supporting_sections=supporting,
        )
