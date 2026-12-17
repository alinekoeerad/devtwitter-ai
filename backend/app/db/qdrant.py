"""Qdrant hybrid vector store (Local E5-Large Dense + Normalized Sparse BM25) with stale-point cleanup."""

import os
import threading
from typing import Any

from fastembed import SparseTextEmbedding, TextEmbedding
from qdrant_client import AsyncQdrantClient, models

from app.config import Settings
from app.ingestion.chunking import ChunkRecord


class LocalDenseEncoder:
    """Zero-cost local dense encoder via fastembed (auto-uses CUDA GPU on Colab/Kaggle if present)."""

    def __init__(
        self,
        model_name: str = "intfloat/multilingual-e5-large",
        cache_dir: str | None = None,
    ) -> None:
        self.model_name = model_name
        self.cache_dir = cache_dir or os.environ.get("FASTEMBED_CACHE_PATH") or None
        self._model: TextEmbedding | None = None
        self._lock = threading.Lock()

    def _get_model(self) -> TextEmbedding:
        if self._model is None:
            with self._lock:
                if self._model is None:
                    providers = None
                    try:
                        import onnxruntime as ort

                        available = ort.get_available_providers()
                        if "CUDAExecutionProvider" in available:
                            providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
                    except Exception:  # noqa: BLE001
                        providers = None
                    self._model = TextEmbedding(
                        model_name=self.model_name,
                        cache_dir=self.cache_dir,
                        providers=providers,
                    )
        return self._model

    def encode_passages(self, texts: list[str]) -> list[list[float]]:
        """Embed document passages using E5 passage prefix."""
        if not texts:
            return []
        model = self._get_model()
        return [vec.tolist() for vec in model.passage_embed(texts)]

    def encode_queries(self, texts: list[str]) -> list[list[float]]:
        """Embed search queries using E5 query prefix."""
        if not texts:
            return []
        model = self._get_model()
        return [vec.tolist() for vec in model.query_embed(texts)]


class BM25Encoder:
    """Wrapper around fastembed Qdrant/bm25 sparse text embedding."""

    def __init__(
        self,
        model_name: str = "Qdrant/bm25",
        cache_dir: str | None = None,
    ) -> None:
        self.model_name = model_name
        self.cache_dir = cache_dir or os.environ.get("FASTEMBED_CACHE_PATH") or None
        self._model: SparseTextEmbedding | None = None
        self._lock = threading.Lock()

    def _get_model(self) -> SparseTextEmbedding:
        if self._model is None:
            with self._lock:
                if self._model is None:
                    self._model = SparseTextEmbedding(
                        model_name=self.model_name,
                        cache_dir=self.cache_dir,
                    )
        return self._model

    def encode_batch(self, texts: list[str]) -> list[models.SparseVector]:
        """Encode normalized texts into Qdrant SparseVector objects."""
        if not texts:
            return []
        model = self._get_model()
        embeddings = list(model.embed(texts))
        return [
            models.SparseVector(
                indices=emb.indices.tolist(),
                values=emb.values.tolist(),
            )
            for emb in embeddings
        ]


class QdrantStore:
    """Async Qdrant client supporting server mode and versioned hybrid collections."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.collection_name = settings.qdrant_collection_name
        if settings.qdrant_mode == "server":
            self.client = AsyncQdrantClient(url=settings.qdrant_url)
        else:
            self.client = AsyncQdrantClient(path=settings.qdrant_path)

    async def close(self) -> None:
        """Close the underlying Qdrant client."""
        await self.client.close()

    async def ensure_collection(self) -> None:
        """Create the versioned hybrid collection and payload indexes if missing."""
        exists = await self.client.collection_exists(self.collection_name)
        if not exists:
            await self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config={
                    "dense": models.VectorParams(
                        size=self.settings.embedding_dim,
                        distance=models.Distance.COSINE,
                    )
                },
                sparse_vectors_config={
                    "bm25": models.SparseVectorParams(
                        modifier=models.Modifier.IDF,
                    )
                },
            )

        index_specs = [
            ("message_id", models.PayloadSchemaType.INTEGER),
            ("year", models.PayloadSchemaType.INTEGER),
            ("date_unixtime", models.PayloadSchemaType.INTEGER),
            ("content_types", models.PayloadSchemaType.KEYWORD),
            ("hashtags", models.PayloadSchemaType.KEYWORD),
        ]
        for field_name, schema_type in index_specs:
            await self.client.create_payload_index(
                collection_name=self.collection_name,
                field_name=field_name,
                field_schema=schema_type,
            )

    async def delete_post_points(self, message_id: int) -> None:
        """Delete all existing Qdrant points belonging to message_id before upserting."""
        await self.client.delete(
            collection_name=self.collection_name,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="message_id",
                            match=models.MatchValue(value=message_id),
                        )
                    ]
                )
            ),
            wait=True,
        )

    async def upsert_post_chunks(
        self,
        message_id: int,
        chunks: list[ChunkRecord],
        dense_vectors: list[list[float]],
        sparse_vectors: list[models.SparseVector],
    ) -> None:
        """Delete stale points for message_id and upsert deterministic uuid5 points."""
        await self.delete_post_points(message_id)
        if not chunks:
            return

        points = [
            models.PointStruct(
                id=chunk.point_id,
                vector={
                    "dense": dense_vec,
                    "bm25": sparse_vec,
                },
                payload=chunk.payload,
            )
            for chunk, dense_vec, sparse_vec in zip(chunks, dense_vectors, sparse_vectors, strict=True)
        ]
        await self.client.upsert(
            collection_name=self.collection_name,
            points=points,
            wait=True,
        )

    async def hybrid_search(
        self,
        dense_query: list[float],
        sparse_query: models.SparseVector,
        limit: int = 10,
        year: int | None = None,
    ) -> list[dict[str, Any]]:
        """Run Qdrant Hybrid RRF search across dense and normalized BM25 vectors."""
        query_filter = None
        if year is not None:
            query_filter = models.Filter(
                must=[
                    models.FieldCondition(
                        key="year",
                        match=models.MatchValue(value=year),
                    )
                ]
            )

        response = await self.client.query_points(
            collection_name=self.collection_name,
            prefetch=[
                models.Prefetch(
                    query=dense_query,
                    using="dense",
                    limit=max(limit * 3, 25),
                    filter=query_filter,
                ),
                models.Prefetch(
                    query=sparse_query,
                    using="bm25",
                    limit=max(limit * 3, 25),
                    filter=query_filter,
                ),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=limit,
            with_payload=True,
        )
        return [
            {
                "id": str(pt.id),
                "score": pt.score,
                "payload": pt.payload or {},
            }
            for pt in response.points
        ]
