from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from app.policies.embedding import RetrievalUnavailable
from app.policies.service import PolicyKnowledgeBase
from app.policies.types import PolicyDocument, PolicySummary, SearchRequest, SearchResponse

router = APIRouter(prefix="/api/policies", tags=["policies"])


def get_knowledge_base(request: Request) -> PolicyKnowledgeBase:
    return request.app.state.policy_kb


KB = Annotated[PolicyKnowledgeBase, Depends(get_knowledge_base)]


@router.get("", response_model=tuple[PolicySummary, ...])
def list_policies(kb: KB) -> tuple[PolicySummary, ...]:
    return kb.inventory()


@router.post("/search", response_model=SearchResponse)
def search_policies(body: SearchRequest, kb: KB) -> SearchResponse:
    unknown = set(body.document_ids) - kb.by_id.keys()
    if unknown:
        raise HTTPException(422, f"Unknown document IDs: {', '.join(sorted(unknown))}")
    try:
        return kb.search(body)
    except RetrievalUnavailable:
        raise HTTPException(503, "Requested PostgreSQL retrieval mode is unavailable") from None


@router.get("/retrieval-status")
def retrieval_status(kb: KB):
    modes = kb.available_modes()
    return {
        "status": "ready" if modes else "unavailable",
        "available_modes": modes,
        "storage": "postgresql_pgvector",
        "default_mode": "hybrid" if modes else None,
    }


@router.get("/{document_id}", response_model=PolicyDocument)
def get_policy(document_id: str, kb: KB) -> PolicyDocument:
    document = kb.by_id.get(document_id)
    if document is None:
        raise HTTPException(404, "Policy document not found")
    return document
