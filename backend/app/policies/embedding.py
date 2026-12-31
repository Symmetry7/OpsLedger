"""Pinned CPU MiniLM embeddings; explicit one-time download, local-only request path."""

import argparse
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REPOSITORY = "qdrant/all-MiniLM-L6-v2-onnx"
MODEL_REVISION = "d13954661f83248295ba75c1ed411eef3b7b936e"
ASSETS = (
    "config.json",
    "model.onnx",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.txt",
)


class RetrievalUnavailable(Exception):
    pass


def prepare_model(directory):
    from huggingface_hub import hf_hub_download

    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    checksums = {}
    for filename in ASSETS:
        path = hf_hub_download(
            repo_id=MODEL_REPOSITORY,
            filename=filename,
            revision=MODEL_REVISION,
            local_dir=directory,
            token=False,
        )
        checksums[filename] = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    manifest = {
        "model": MODEL_ID,
        "repository": MODEL_REPOSITORY,
        "revision": MODEL_REVISION,
        "sha256": checksums,
    }
    (directory / "opsledger-manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    return manifest


def local_model(directory):
    directory = Path(directory)
    manifest_path = directory / "opsledger-manifest.json"
    if not manifest_path.exists():
        raise RetrievalUnavailable(
            "Prepare the pinned local embedding model before enabling vector retrieval"
        )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("model") != MODEL_ID or manifest.get("revision") != MODEL_REVISION:
        raise RetrievalUnavailable("Embedding model revision does not match the pinned revision")
    for filename in ASSETS:
        path = directory / filename
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != manifest[
            "sha256"
        ].get(filename):
            raise RetrievalUnavailable("Embedding asset integrity check failed")
    from fastembed import TextEmbedding

    return TextEmbedding(
        MODEL_ID,
        specific_model_path=str(directory),
        local_files_only=True,
        threads=1,
        providers=["CPUExecutionProvider"],
        enable_cpu_mem_arena=False,
    )


class EmbeddingIndex:
    def __init__(self, chunks, model_dir, cache_dir, *, encoder=None):
        import numpy as np

        self.np, self.chunks = np, chunks
        self.encoder = encoder if encoder is not None else local_model(model_dir)
        self.kb_hash = hashlib.sha256(
            json.dumps([c.model_dump(mode="json") for c in chunks], sort_keys=True).encode()
        ).hexdigest()
        self.metadata = {
            "model": MODEL_ID,
            "revision": MODEL_REVISION,
            "kb_sha256": self.kb_hash,
            "citations": [c.citation for c in chunks],
            "normalized": True,
        }
        cache_dir = Path(cache_dir)
        cache_dir.mkdir(parents=True, exist_ok=True)
        path = cache_dir / f"{MODEL_REVISION[:12]}-{self.kb_hash}.npz"
        self.cache_hit = False
        if path.exists():
            try:
                with np.load(path, allow_pickle=False) as archive:
                    metadata = json.loads(str(archive["metadata"].item()))
                    vectors = archive["vectors"]
                if metadata == self.metadata and self.valid(vectors):
                    self.vectors, self.cache_hit = vectors, True
            except (ValueError, KeyError, OSError, TypeError):
                pass
        if not self.cache_hit:
            texts = [f"{c.document_title}\n{c.section_title}\n{c.section_text}" for c in chunks]
            self.vectors = self.normalize(
                np.asarray(list(self.encoder.embed(texts)), dtype=np.float32)
            )
            if not self.valid(self.vectors):
                raise RetrievalUnavailable("Embedding encoder returned invalid vectors")
            temporary = cache_dir / f".{uuid4().hex}.npz"
            try:
                np.savez_compressed(
                    temporary, vectors=self.vectors, metadata=json.dumps(self.metadata)
                )
                os.replace(temporary, path)
            finally:
                temporary.unlink(missing_ok=True)

    def normalize(self, vectors):
        norms = self.np.linalg.norm(vectors, axis=1, keepdims=True)
        if not self.np.all(self.np.isfinite(norms)) or self.np.any(norms == 0):
            raise RetrievalUnavailable("Cannot normalize invalid embedding vectors")
        return vectors / norms

    def valid(self, vectors):
        return (
            vectors.ndim == 2
            and vectors.shape[0] == len(self.chunks)
            and self.np.all(self.np.isfinite(vectors))
            and self.np.allclose(self.np.linalg.norm(vectors, axis=1), 1, atol=1e-4)
        )

    def scores(self, query):
        vector = self.normalize(
            self.np.asarray(list(self.encoder.embed([query])), dtype=self.np.float32)
        )
        if vector.shape[1] != self.vectors.shape[1]:
            raise RetrievalUnavailable("Embedding query dimension mismatch")
        return self.np.clip(self.vectors @ vector[0], 0, 1).tolist()


def reciprocal_rank_fusion(keyword, semantic, citations, constant=60):
    scores = [0.0] * len(citations)
    for ranking in (keyword, semantic):
        ordered = sorted(
            (i for i, value in enumerate(ranking) if value > 0),
            key=lambda i: (-ranking[i], citations[i]),
        )
        for rank, position in enumerate(ordered, 1):
            scores[position] += 1 / (constant + rank)
    return tuple(scores)


def main():
    from app.config import Settings
    from app.policies.ingest import load_documents, split_sections

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-model", action="store_true")
    args = parser.parse_args()
    settings = Settings()
    if args.prepare_model:
        prepare_model(settings.embedding_model_dir)
    chunks = split_sections(load_documents())
    index = EmbeddingIndex(chunks, settings.embedding_model_dir, settings.embedding_index_dir)
    print(
        json.dumps(
            {
                "model": MODEL_ID,
                "revision": MODEL_REVISION,
                "kb_hash": index.kb_hash,
                "sections": len(chunks),
                "dimensions": index.vectors.shape[1],
                "cache_hit": index.cache_hit,
                "vector_bytes": index.vectors.nbytes,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
