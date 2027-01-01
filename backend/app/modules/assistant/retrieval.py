"""Short-lived vector indexes. Only opaque keys, scope and vectors enter Chroma."""

import re
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from threading import Lock
from uuid import uuid4

from langchain_core.documents import Document

from app.core.http import Problem

embedding_lock = Lock()


def document(scope, title, text):
    return Document(
        page_content=text[:1000], metadata={"scope": scope, "title": title[:300]}
    )


def partition(*ids):
    return sha256("|".join(map(str, ids)).encode()).hexdigest()


@lru_cache(maxsize=1)
def pretrained(path):
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(
        str(path),
        local_files_only=True,
        trust_remote_code=False,
        device="cpu",
        model_kwargs={"use_safetensors": True},
    )


def encode(texts, path):
    if path:
        if not path.is_dir():
            raise Problem(
                503, "embedding", "Configure a trusted local embedding model directory."
            )
        model = pretrained(path)
    else:
        from sentence_transformers import SentenceTransformer
        from sentence_transformers.sentence_transformer.modules import BoW

        # Rebuild the vocabulary for this scope. No vocabulary crosses questions.
        texts = [" ".join(re.findall(r"[^\W_]+", s.casefold())) for s in texts]
        counts = Counter(" ".join(texts).split())
        vocab = [k for k, _ in counts.most_common(4096)]
        model = SentenceTransformer(modules=[BoW(vocab)], device="cpu")
    return model.encode(
        texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False
    )


def retrieve(scope, documents, question, path=None):
    import chromadb

    docs = [(k, d) for k, d in documents.items() if d.metadata["scope"] == scope]
    if not docs:
        return []
    with embedding_lock:
        vectors = encode(
            [question] + [d.metadata["title"] + " " + d.page_content for _, d in docs],
            path,
        )
        if not vectors[0].any():
            return []
        client = chromadb.EphemeralClient(
            settings=chromadb.Settings(anonymized_telemetry=False)
        )
        collection = client.create_collection(
            "turn-" + uuid4().hex,
            embedding_function=None,
            metadata={"hnsw:space": "cosine"},
        )
        try:
            collection.add(
                ids=[k for k, _ in docs],
                embeddings=vectors[1:],
                metadatas=[{"scope": scope} for _ in docs],
            )
            found = collection.query(
                query_embeddings=vectors[:1],
                where={"scope": scope},
                n_results=min(6, len(docs)),
                include=["distances", "metadatas"],
            )
            return [
                key
                for key, meta, distance in zip(
                    found["ids"][0],
                    found["metadatas"][0],
                    found["distances"][0],
                    strict=True,
                )
                if meta["scope"] == scope
                and key in documents
                and documents[key].metadata["scope"] == scope
                and distance < 0.90
            ]
        finally:
            client.delete_collection(collection.name)
