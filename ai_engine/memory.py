from __future__ import annotations

import json
import os
from typing import Any

ACTIVE_REPO_CONTEXTS: dict[str, dict[str, Any]] = {}
MAX_STORED_CHUNKS = 3


def scope_key(channel: Any) -> str:
    guild = getattr(channel, "guild", None)
    channel_id = getattr(channel, "id", 0)
    if guild is not None and getattr(guild, "id", None) is not None:
        return f"guild:{guild.id}:channel:{channel_id}"
    return f"dm:{channel_id}"


def store_repo_context(
    key: str,
    payload: dict[str, Any],
    backend_session_id: str | None = None,
) -> None:
    repository_url = str(payload.get("repository_url", "")).strip()
    json_path = str(payload.get("json_path", "")).strip()
    if repository_url and json_path:
        json_file = os.path.basename(json_path)
        cleaned_backend_session_id = (backend_session_id or "").strip()
        ACTIVE_REPO_CONTEXTS[key] = {
            "repository_url": repository_url,
            "json_path": json_path,
            "json_file": json_file,
            "backend_session_id": cleaned_backend_session_id,
            "last_chunks": [],
        }


def get_repo_context(key: str) -> dict[str, Any] | None:
    context = ACTIVE_REPO_CONTEXTS.get(key)
    if context is None:
        return None

    json_path = context.get("json_path", "")
    if not json_path or not os.path.exists(json_path):
        ACTIVE_REPO_CONTEXTS.pop(key, None)
        return None

    if not context.get("json_file"):
        context["json_file"] = os.path.basename(json_path)
    if "backend_session_id" not in context:
        context["backend_session_id"] = ""
    if "last_chunks" not in context or not isinstance(context.get("last_chunks"), list):
        context["last_chunks"] = []

    return context


def remove_repo_context(key: str) -> bool:
    return ACTIVE_REPO_CONTEXTS.pop(key, None) is not None


def _extract_chunk_content(chunk: dict[str, Any]) -> str:
    for candidate_key in ("content", "chunk_1", "chunk_2", "chunk_3"):
        candidate_value = chunk.get(candidate_key)
        if isinstance(candidate_value, str) and candidate_value.strip():
            return candidate_value.strip()
    return ""


def store_last_pole3_chunks(key: str, chunks: list[dict[str, Any]]) -> None:
    context = ACTIVE_REPO_CONTEXTS.get(key)
    if context is None:
        return

    normalized_chunks: list[dict[str, Any]] = []
    for raw_chunk in chunks[:MAX_STORED_CHUNKS]:
        if not isinstance(raw_chunk, dict):
            continue

        content = _extract_chunk_content(raw_chunk)
        if not content:
            continue

        normalized_chunks.append(
            {
                "file_path": str(raw_chunk.get("file_path", "(inconnu)")),
                "start_line": raw_chunk.get("start_line", "?"),
                "end_line": raw_chunk.get("end_line", "?"),
                "weight": raw_chunk.get("weight", "?"),
                "content": content,
            }
        )

    context["last_chunks"] = normalized_chunks


def get_last_pole3_chunks(key: str) -> list[dict[str, Any]]:
    context = ACTIVE_REPO_CONTEXTS.get(key)
    if context is None:
        return []

    raw_chunks = context.get("last_chunks")
    if not isinstance(raw_chunks, list):
        return []

    result: list[dict[str, Any]] = []
    for raw_chunk in raw_chunks[:MAX_STORED_CHUNKS]:
        if isinstance(raw_chunk, dict):
            result.append(raw_chunk)
    return result


def clear_last_pole3_chunks(key: str) -> None:
    context = ACTIVE_REPO_CONTEXTS.get(key)
    if context is None:
        return
    context["last_chunks"] = []


def _flatten_repo_entries(node: Any, prefix: str = "") -> list[str]:
    entries: list[str] = []

    if isinstance(node, dict):
        if "analyse" in node and "url" in node:
            analyse = str(node.get("analyse", "")).strip()
            if prefix and analyse:
                entries.append(f"{prefix} -> {analyse}")
            return entries

        for name, value in node.items():
            next_prefix = f"{prefix}/{name}" if prefix else str(name)
            entries.extend(_flatten_repo_entries(value, next_prefix))
    elif isinstance(node, list):
        for idx, value in enumerate(node):
            next_prefix = f"{prefix}[{idx}]" if prefix else f"[{idx}]"
            entries.extend(_flatten_repo_entries(value, next_prefix))

    return entries


def build_repo_context_text(repo_context: dict[str, Any], max_entries: int = 140) -> str | None:
    json_path = repo_context.get("json_path", "")
    repository_url = repo_context.get("repository_url", "")
    if not json_path or not os.path.exists(json_path):
        return None

    try:
        with open(json_path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None

    entries = _flatten_repo_entries(payload.get("arborescence", {}))
    if len(entries) > max_entries:
        hidden = len(entries) - max_entries
        entries = entries[:max_entries]
        entries.append(f"... {hidden} autres fichiers non affiches")

    if entries:
        entries_text = "\n".join(f"- {entry}" for entry in entries)
    else:
        entries_text = "- (aucune entree exploitable)"

    return (
        "Contexte repository actif pour ce canal\n"
        f"Repository URL: {repository_url}\n"
        f"Source JSON: {json_path}\n"
        "Index fichiers -> resume:\n"
        f"{entries_text}"
    )


def format_repo_status(repo_context: dict[str, Any], scope_label: str) -> str:
    repository_url = repo_context.get("repository_url", "(inconnu)")
    json_path = repo_context.get("json_path", "(inconnu)")
    backend_session_id = repo_context.get("backend_session_id", "")
    pole3_status = "actif" if backend_session_id else "inactif"
    return (
        f"Repository memorise pour {scope_label}:\n"
        f"Repository: {repository_url}\n"
        f"JSON: {json_path}\n"
        f"Pole3 session: {pole3_status}"
    )
