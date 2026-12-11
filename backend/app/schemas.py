from __future__ import annotations

from pydantic import BaseModel, Field


class IngestRequest(BaseModel):
    github_url: str = Field(..., examples=["https://github.com/owner/repo"])
    session_id: str | None = None


class IngestResponse(BaseModel):
    session_id: str
    github_url: str
    file_count: int
    total_bytes: int
    message: str


class ChatRequest(BaseModel):
    session_id: str
    question: str
    json_file: str = Field(..., examples=["Portfolio.json"])


class ChunkResult(BaseModel):
    file_path: str
    start_line: int
    end_line: int
    weight: int
    chunk_1: str | None = None
    chunk_2: str | None = None
    chunk_3: str | None = None


class ChatResponse(BaseModel):
    session_id: str
    project_url: str
    question: str
    answer: str
    chunks: list[ChunkResult] = Field(default_factory=list)
