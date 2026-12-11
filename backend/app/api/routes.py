from __future__ import annotations

import json
import re
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, HTTPException

from ai_engine.pole3 import build_index, generate_answer, load_preselection_json, search_chunks
from app.config import settings
from app.schemas import (
    ChatRequest,
    ChatResponse,
    ChunkResult,
    IngestRequest,
    IngestResponse,
)
from app.services.git_ingest import clone_and_filter_repository, normalize_and_validate_github_url
from app.session_store import SessionContext, session_store

router = APIRouter()
CODE_BLOCK_REGEX = re.compile(r"```[\s\S]*?```")
CHUNKS_OUTPUT_PATH = Path(__file__).resolve().parents[1] / "json" / "chunks.json"


def _strip_code_blocks(text: str) -> str:
    cleaned = CODE_BLOCK_REGEX.sub("", text)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned


def _save_chunks_response(payload: ChatResponse) -> None:
    CHUNKS_OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(payload.model_dump(mode="json", exclude_none=True), indent=2, ensure_ascii=False)
    CHUNKS_OUTPUT_PATH.write_text(serialized, encoding="utf-8")


def _save_raw_json(payload: dict[str, object]) -> None:
    CHUNKS_OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(payload, indent=2, ensure_ascii=False)
    CHUNKS_OUTPUT_PATH.write_text(serialized, encoding="utf-8")


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/ingest", response_model=IngestResponse)
def ingest_repository(payload: IngestRequest) -> IngestResponse:
    session_store.cleanup_expired(settings.session_ttl_minutes)

    session_id = payload.session_id or str(uuid4())

    if payload.session_id:
        session_store.remove_context(payload.session_id)

    try:
        github_url = normalize_and_validate_github_url(payload.github_url)
        ingest_result = clone_and_filter_repository(github_url, session_id, settings)
        index = build_index(ingest_result.source_dir, repo_url=github_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # pragma: no cover - defensive error boundary
        raise HTTPException(status_code=500, detail=f"Unexpected ingestion error: {exc}") from exc

    context = SessionContext(
        session_id=session_id,
        repo_url=github_url,
        workspace_dir=ingest_result.workspace_dir,
        source_dir=ingest_result.source_dir,
        index=index,
        file_count=ingest_result.file_count,
        total_bytes=ingest_result.total_bytes,
    )
    session_store.set_context(context)

    return IngestResponse(
        session_id=session_id,
        github_url=github_url,
        file_count=ingest_result.file_count,
        total_bytes=ingest_result.total_bytes,
        message="Repository ingested successfully",
    )


@router.post("/chat", response_model=ChatResponse, response_model_exclude_none=True)
def chat(payload: ChatRequest) -> ChatResponse:
    session_store.cleanup_expired(settings.session_ttl_minutes)

    if not payload.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")

    context = session_store.get_context(payload.session_id)
    if context is None:
        raise HTTPException(
            status_code=404,
            detail="Session not found. Please call /ingest before chatting.",
        )

    try:
        forced_index = build_index(
            context.source_dir,
            repo_url=context.repo_url,
            json_filename=payload.json_file,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # pragma: no cover - defensive error boundary
        raise HTTPException(status_code=500, detail=f"Unexpected index build error: {exc}") from exc

    chunks = search_chunks(forced_index, payload.question, top_k=settings.rag_top_k)

    if not chunks:
        try:
            colleague_json = load_preselection_json(payload.json_file)
            _save_raw_json(colleague_json)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except OSError as exc:
            raise HTTPException(status_code=500, detail=f"Unable to write chunks.json: {exc}") from exc

        return ChatResponse(
            session_id=context.session_id,
            project_url=context.repo_url,
            question=payload.question,
            answer="Aucun chunk pertinent trouve pour cette question.",
            chunks=[],
        )

    answer = generate_answer(payload.question, chunks, context.repo_url)
    answer = _strip_code_blocks(answer)

    serialized_chunks: list[ChunkResult] = []
    for rank, chunk in enumerate(chunks, start=1):
        chunk_1 = chunk.content if rank == 1 else None
        chunk_2 = chunk.content if rank == 2 else None
        chunk_3 = chunk.content if rank == 3 else None
        weight = int(round(max(0.0, min(1.0, chunk.score)) * 100))

        serialized_chunks.append(
            ChunkResult(
                file_path=chunk.file_path,
                start_line=chunk.start_line,
                end_line=chunk.end_line,
                weight=weight,
                chunk_1=chunk_1,
                chunk_2=chunk_2,
                chunk_3=chunk_3,
            )
        )

    response_payload = ChatResponse(
        session_id=context.session_id,
        project_url=context.repo_url,
        question=payload.question,
        answer=answer,
        chunks=serialized_chunks,
    )

    try:
        _save_chunks_response(response_payload)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Unable to write chunks.json: {exc}") from exc

    return response_payload
