from __future__ import annotations

import hashlib
from typing import Any

import numpy as np


def build_embeddings(
    docs,
    model_name: str,
    backend: str = "tfidf",
    random_state: int = 42,
) -> Any:
    """Build document vectors.

    ``tfidf`` is the light baseline (scikit-learn only), ``hash`` is a
    dependency-free smoke-test fallback, and ``sentence-transformers`` gives
    multilingual semantic vectors when the optional stack is installed.
    """
    texts = ["" if text is None else str(text) for text in docs]
    if backend == "hash":
        return build_hash_embeddings(texts, dimensions=384)
    if backend == "tfidf":
        return build_tfidf_embeddings(texts)

    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise RuntimeError(
            "sentence-transformers is required for embedding_backend='sentence-transformers'. "
            "Install requirements-nlp.txt or set embedding_backend: tfidf."
        ) from exc

    model = SentenceTransformer(model_name)
    return model.encode(texts, batch_size=64, show_progress_bar=True, normalize_embeddings=True)


def build_tfidf_embeddings(texts: list[str]):
    """TF-IDF document-term matrix; works on CPU and needs only scikit-learn."""
    from sklearn.feature_extraction.text import TfidfVectorizer

    vectorizer = TfidfVectorizer(
        max_features=5000,
        min_df=2 if len(texts) >= 20 else 1,
        token_pattern=r"(?u)\b[\wА-Яа-яЁё]{3,}\b",
    )
    return vectorizer.fit_transform(texts)


def build_hash_embeddings(texts: list[str], dimensions: int = 384) -> np.ndarray:
    vectors = np.zeros((len(texts), dimensions), dtype=np.float32)
    for row, text in enumerate(texts):
        tokens = text.lower().split()
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % dimensions
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vectors[row, index] += sign
        norm = np.linalg.norm(vectors[row])
        if norm > 0:
            vectors[row] /= norm
    return vectors
