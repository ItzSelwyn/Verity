#!/bin/sh
set -e

mkdir -p /app/persist/db /app/persist/vector_db

if [ "${AUTO_INGEST_KB:-true}" = "true" ]; then
    CHUNKS=$(python -c "from app.rag.vector_store import ChromaVectorStore; print(ChromaVectorStore().count())" 2>/dev/null || echo "0")
    if [ "$CHUNKS" -eq 0 ]; then
        echo "[Verity] Vector store is empty. Running initial Knowledge Base ingestion (${AUTO_INGEST_DATASET:-all}, limit=${AUTO_INGEST_LIMIT:-300})..."
        python -m scripts.ingest_knowledge_base --dataset "${AUTO_INGEST_DATASET:-all}" --limit "${AUTO_INGEST_LIMIT:-300}" || {
            echo "[Verity] Full dataset ingestion failed or timed out. Falling back to curated facts..."
            python -m scripts.ingest_knowledge_base --dataset curated || echo "[Verity] Warning: Curated fallback ingestion failed; starting API anyway."
        }
    else
        echo "[Verity] Vector store already initialized with ${CHUNKS} chunks."
    fi
fi

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1
