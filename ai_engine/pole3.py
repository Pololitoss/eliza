"""Recherche de chunks pilotee par JSON de preselection.

Pipeline:
- charger les hints de fichiers depuis le JSON du repo;
- choisir les 3 fichiers les plus pertinents pour la question;
- chercher les 3 meilleurs chunks uniquement dans ces 3 fichiers.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

MAX_RESULTS_V1 = 3
TOP_FILES_LIMIT = 3
MIN_RELEVANCE_SCORE = 0.08
TOKEN_REGEX = re.compile(r"[A-Za-z0-9_]{3,}")
BLOB_URL_REGEX = re.compile(r"^https://github\.com/[^/]+/[^/]+/blob/[^/]+/(.+)$", re.IGNORECASE)
JSON_FILE_REGEX = re.compile(r"^[A-Za-z0-9._-]+\.json$", re.IGNORECASE)


@dataclass(frozen=True)
class CodeChunk:
    file_path: str
    start_line: int
    end_line: int
    content: str
    score: float = 0.0


@dataclass
class SearchIndex:
    source_dir: Path
    chunks_by_file: dict[str, list[CodeChunk]]
    file_hints: dict[str, str]


def _tokenize(text: str) -> set[str]:
    return {token.lower() for token in TOKEN_REGEX.findall(text)}


def _score_text(query: str, text: str) -> float:
    query_tokens = _tokenize(query)
    if not query_tokens:
        return 0.0

    text_tokens = _tokenize(text)
    if not text_tokens:
        return 0.0

    overlap = query_tokens.intersection(text_tokens)
    if not overlap:
        return 0.0

    return len(overlap) / len(query_tokens)


def _load_chunking_config() -> tuple[int, int]:
    try:
        chunk_size_lines = int(os.getenv("CHUNK_SIZE_LINES", "80"))
    except ValueError:
        chunk_size_lines = 80
    chunk_size_lines = max(10, chunk_size_lines)

    try:
        chunk_overlap_lines = int(os.getenv("CHUNK_OVERLAP_LINES", "15"))
    except ValueError:
        chunk_overlap_lines = 15
    chunk_overlap_lines = max(0, min(chunk_overlap_lines, chunk_size_lines - 1))

    return chunk_size_lines, chunk_overlap_lines


def _iter_chunks(content: str, chunk_size_lines: int, chunk_overlap_lines: int) -> list[tuple[int, int, str]]:
    lines = content.splitlines()
    if not lines:
        return []

    step = max(1, chunk_size_lines - chunk_overlap_lines)
    chunks: list[tuple[int, int, str]] = []

    start = 0
    while start < len(lines):
        end = min(start + chunk_size_lines, len(lines))
        chunk_content = "\n".join(lines[start:end]).strip()
        if chunk_content:
            chunks.append((start + 1, end, chunk_content))

        if end >= len(lines):
            break
        start += step

    return chunks


def _normalize_repo_url(repo_url: str) -> str:
    candidate = repo_url.strip().rstrip("/")
    if candidate.endswith(".git"):
        candidate = candidate[:-4]
    return candidate.lower()


def _normalize_hint_path(path: str) -> str:
    normalized = path.replace("\\", "/").strip().lstrip("/")
    if normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized


def _extract_path_from_blob_url(url: str) -> str | None:
    match = BLOB_URL_REGEX.match(url.strip())
    if match is None:
        return None
    return _normalize_hint_path(match.group(1))


def _json_dir() -> Path:
    return Path(__file__).resolve().parents[1] / "backend" / "app" / "json"


def _normalize_json_filename(json_filename: str) -> str:
    candidate = json_filename.strip()
    if not candidate:
        raise ValueError("json_file cannot be empty")

    if candidate != Path(candidate).name:
        raise ValueError("json_file must be a file name without path")

    if not candidate.lower().endswith(".json"):
        candidate = f"{candidate}.json"

    if JSON_FILE_REGEX.fullmatch(candidate) is None:
        raise ValueError("json_file contains unsupported characters")

    return candidate


def _resolve_json_file(json_filename: str) -> Path:
    normalized = _normalize_json_filename(json_filename)
    target = _json_dir() / normalized
    if not target.exists() or not target.is_file():
        raise ValueError(f"JSON file not found: {normalized}")
    return target


def load_preselection_json(json_filename: str) -> dict[str, object]:
    json_file = _resolve_json_file(json_filename)
    try:
        data = json.loads(json_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Unable to read JSON file {json_file.name}: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError(f"Invalid JSON root in {json_file.name}: expected object")

    return data


def _flatten_new_format_hints(node: object) -> dict[str, str]:
    hints: dict[str, str] = {}
    if not isinstance(node, dict):
        return hints

    if "analyse" in node and "url" in node:
        analyse = node.get("analyse")
        url = node.get("url")
        if isinstance(analyse, str) and isinstance(url, str):
            path = _extract_path_from_blob_url(url)
            if path:
                hints[path] = analyse
        return hints

    for value in node.values():
        hints.update(_flatten_new_format_hints(value))

    return hints


def _load_file_hints(repo_url: str | None, json_filename: str | None = None) -> dict[str, str]:
    if json_filename:
        data = load_preselection_json(json_filename)
        tree = data.get("arborescence")
        if not isinstance(tree, dict):
            raise ValueError(f"Invalid JSON format in {json_filename}: missing arborescence object")

        flattened = _flatten_new_format_hints(tree)
        return {
            _normalize_hint_path(file_path): summary
            for file_path, summary in flattened.items()
            if _normalize_hint_path(file_path)
        }

    if not repo_url:
        return {}

    json_root = _json_dir()
    if not json_root.exists():
        return {}

    target_repo = _normalize_repo_url(repo_url)

    for json_file in sorted(json_root.glob("*.json")):
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue

        if not isinstance(data, dict):
            continue

        declared_repo = data.get("repository_url")
        tree = data.get("arborescence")
        if not isinstance(declared_repo, str) or not isinstance(tree, dict):
            continue

        if _normalize_repo_url(declared_repo) != target_repo:
            continue

        flattened = _flatten_new_format_hints(tree)
        return {
            _normalize_hint_path(file_path): summary
            for file_path, summary in flattened.items()
            if _normalize_hint_path(file_path)
        }

    return {}


def _build_chunks_for_files(
    source_root: Path,
    chunk_size_lines: int,
    chunk_overlap_lines: int,
    allowed_paths: set[str],
) -> dict[str, list[CodeChunk]]:
    chunks_by_file: dict[str, list[CodeChunk]] = {}
    allowed_paths_ci = {hint_path.lower() for hint_path in allowed_paths}

    for path in sorted(source_root.rglob("*")):
        if not path.is_file():
            continue

        relative_path = path.relative_to(source_root).as_posix()
        if relative_path.lower() not in allowed_paths_ci:
            continue

        try:
            raw_content = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        if not raw_content.strip():
            continue

        chunk_entries = _iter_chunks(
            raw_content,
            chunk_size_lines=chunk_size_lines,
            chunk_overlap_lines=chunk_overlap_lines,
        )
        if not chunk_entries:
            continue

        chunks_by_file[relative_path] = [
            CodeChunk(
                file_path=relative_path,
                start_line=start_line,
                end_line=end_line,
                content=chunk_content,
                score=0.0,
            )
            for start_line, end_line, chunk_content in chunk_entries
        ]

    return chunks_by_file


def build_index(
    source_dir: str | Path,
    repo_url: str | None = None,
    json_filename: str | None = None,
) -> SearchIndex:
    root = Path(source_dir)
    if not root.exists():
        raise ValueError(f"source_dir does not exist: {root}")

    file_hints = _load_file_hints(repo_url, json_filename=json_filename)
    if not file_hints:
        return SearchIndex(source_dir=root, chunks_by_file={}, file_hints={})

    chunk_size_lines, chunk_overlap_lines = _load_chunking_config()
    chunks_by_file = _build_chunks_for_files(
        source_root=root,
        chunk_size_lines=chunk_size_lines,
        chunk_overlap_lines=chunk_overlap_lines,
        allowed_paths=set(file_hints.keys()),
    )

    return SearchIndex(
        source_dir=root,
        chunks_by_file=chunks_by_file,
        file_hints=file_hints,
    )


def _select_top_files(index: SearchIndex, query: str, limit: int = TOP_FILES_LIMIT) -> list[tuple[str, float]]:
    available_files = sorted(index.chunks_by_file.keys())
    if not available_files:
        return []

    scored = []
    for file_path in available_files:
        hint = index.file_hints.get(file_path, "")
        score = _score_text(query, f"{file_path}\n{hint}")
        scored.append((file_path, score))

    ranked = sorted(scored, key=lambda item: (-item[1], item[0]))
    positives = [item for item in ranked if item[1] > 0]
    if positives:
        return positives[:limit]

    return ranked[:limit]


def search_chunks(index: SearchIndex, query: str, top_k: int = 3) -> list[CodeChunk]:
    normalized_query = query.strip()
    if not normalized_query:
        raise ValueError("query must be a non-empty string")
    if top_k <= 0:
        raise ValueError("top_k must be greater than 0")
    if not index.chunks_by_file:
        return []

    effective_top_k = min(top_k, MAX_RESULTS_V1)
    selected_files = _select_top_files(index, normalized_query, limit=TOP_FILES_LIMIT)
    if not selected_files:
        return []

    scored_chunks: list[CodeChunk] = []
    for file_path, file_score in selected_files:
        for chunk in index.chunks_by_file.get(file_path, []):
            chunk_score = _score_text(normalized_query, chunk.content)
            if chunk_score <= 0 and file_score <= 0:
                continue

            combined_score = (0.85 * chunk_score) + (0.15 * file_score)
            scored_chunks.append(
                CodeChunk(
                    file_path=chunk.file_path,
                    start_line=chunk.start_line,
                    end_line=chunk.end_line,
                    content=chunk.content,
                    score=combined_score,
                )
            )

    if not scored_chunks:
        return []

    ranked = sorted(scored_chunks, key=lambda candidate: (-candidate.score, candidate.file_path, candidate.start_line))
    relevant = [candidate for candidate in ranked if candidate.score >= MIN_RELEVANCE_SCORE]
    if not relevant:
        return []

    return relevant[:effective_top_k]


def generate_answer(question: str, chunks: list[CodeChunk], repo_url: str) -> str:
    if not chunks:
        return f"Aucun chunk pertinent trouve pour cette question dans {repo_url}."

    files_payload = [{"name": chunk.file_path, "content": chunk.content} for chunk in chunks]
    enriched_question = (
        f"Repository: {repo_url}\n"
        f"Question: {question}\n"
        "Reponds en te basant uniquement sur les extraits fournis."
    )

    try:
        from ai_engine.engine import call_ai_sync as call_ai

        return call_ai(enriched_question, files_payload)
    except Exception as exc:  # pragma: no cover - defensive fallback
        return f"Erreur pendant la generation de reponse: {exc}"
