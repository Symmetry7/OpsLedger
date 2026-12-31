import json
from pathlib import Path

from app.policies.types import PolicyChunk, PolicyDocument

DOCUMENTS_DIR = Path(__file__).with_name("documents")


def citation(document: PolicyDocument, section_id: str) -> str:
    return f"{document.document_id}@{document.version}#{section_id}"


def load_documents(directory: Path = DOCUMENTS_DIR) -> tuple[PolicyDocument, ...]:
    paths = sorted(directory.glob("*.json"))
    if not paths:
        raise ValueError("Policy directory contains no JSON documents")
    documents = []
    for path in paths:
        try:
            data = json.loads(
                path.read_text(encoding="utf-8"), object_pairs_hook=reject_duplicate_json_keys
            )
            document = PolicyDocument.model_validate(data)
            if path.name != f"{document.document_id}.json":
                raise ValueError("Filename must equal the stable document ID plus .json")
            documents.append(document)
        except (ValueError, OSError) as error:
            raise ValueError(f"Invalid policy document {path.name}: {error}") from error
    ids = [document.document_id for document in documents]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate document ID; use a distinct ID for a dated addendum")
    return tuple(sorted(documents, key=lambda document: document.document_id))


def split_sections(documents: tuple[PolicyDocument, ...]) -> tuple[PolicyChunk, ...]:
    chunks = tuple(
        PolicyChunk(
            document_id=document.document_id,
            document_title=document.title,
            section_id=section.section_id,
            section_title=section.title,
            section_text=section.text,
            policy_version=document.version,
            effective_date=document.effective_date,
            citation=citation(document, section.section_id),
            source_path=f"documents/{document.document_id}.json",
            rule=section.rule,
            evidence_kind=section.evidence_kind,
        )
        for document in documents
        for section in document.sections
    )
    references = {chunk.citation: chunk for chunk in chunks}
    if len(references) != len(chunks):
        raise ValueError("Duplicate citation identity")
    for chunk in chunks:
        if chunk.rule is None:
            continue
        for target_id in chunk.rule.supersedes:
            target = references.get(target_id)
            if target is None or target.rule is None:
                raise ValueError(f"Unknown supersession target: {target_id}")
            if target.rule.key != chunk.rule.key:
                raise ValueError("Supersession must replace the same rule key")
            if target.effective_date >= chunk.effective_date:
                raise ValueError("Supersession must point to an older effective date")
            if target.rule.priority > chunk.rule.priority:
                raise ValueError("Supersession cannot bypass a higher-priority exception")
    return tuple(sorted(chunks, key=lambda chunk: chunk.citation))


def reject_duplicate_json_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result
