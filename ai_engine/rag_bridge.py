from __future__ import annotations

import os
from typing import Any

import requests


def _env_int(name: str, default_value: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default_value
    try:
        return int(raw)
    except ValueError:
        return default_value


def _resolve_backend_settings() -> tuple[str, int]:
    base_url = os.getenv("RAG_BACKEND_URL", "http://127.0.0.1:8000").strip().rstrip("/")
    if not base_url:
        base_url = "http://127.0.0.1:8000"

    timeout_seconds = max(10, _env_int("RAG_BACKEND_TIMEOUT_SECONDS", 180))
    return base_url, timeout_seconds


def _extract_http_error(response: requests.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        payload = None

    if isinstance(payload, dict):
        detail = payload.get("detail")
        if isinstance(detail, str) and detail.strip():
            return detail.strip()

    text = response.text.strip()
    if text:
        return text
    return f"HTTP {response.status_code}"


def start_pole3_session(github_url: str) -> tuple[str | None, str | None]:
    cleaned_url = github_url.strip()
    if not cleaned_url:
        return None, "URL GitHub vide."

    base_url, timeout_seconds = _resolve_backend_settings()

    try:
        response = requests.post(
            f"{base_url}/ingest",
            json={"github_url": cleaned_url, "session_id": None},
            timeout=timeout_seconds,
        )
    except requests.RequestException as exc:
        return None, f"Backend Pole3 indisponible: {exc}"

    if response.status_code != 200:
        return None, f"/ingest en erreur ({response.status_code}): {_extract_http_error(response)}"

    try:
        payload = response.json()
    except ValueError as exc:
        return None, f"/ingest JSON invalide: {exc}"

    session_id = str(payload.get("session_id", "")).strip() if isinstance(payload, dict) else ""
    if not session_id:
        return None, "/ingest n'a pas retourne de session_id"

    return session_id, None


def ask_pole3_with_chunks(
    question: str,
    backend_session_id: str,
    json_file: str,
) -> tuple[str | None, list[dict[str, Any]], str | None]:
    cleaned_question = question.strip()
    if not cleaned_question:
        return None, [], "Question vide."

    cleaned_session_id = backend_session_id.strip()
    if not cleaned_session_id:
        return None, [], "Session Pole3 absente."

    cleaned_json_file = json_file.strip()
    if not cleaned_json_file:
        return None, [], "Fichier JSON de preselection absent."

    base_url, timeout_seconds = _resolve_backend_settings()

    try:
        response = requests.post(
            f"{base_url}/chat",
            json={
                "session_id": cleaned_session_id,
                "question": cleaned_question,
                "json_file": cleaned_json_file,
            },
            timeout=timeout_seconds,
        )
    except requests.RequestException as exc:
        return None, [], f"Backend Pole3 indisponible: {exc}"

    if response.status_code != 200:
        return None, [], f"/chat en erreur ({response.status_code}): {_extract_http_error(response)}"

    try:
        payload = response.json()
    except ValueError as exc:
        return None, [], f"/chat JSON invalide: {exc}"

    if not isinstance(payload, dict):
        return None, [], "/chat a retourne un format inattendu"

    answer = str(payload.get("answer", "")).strip()
    raw_chunks = payload.get("chunks", [])

    chunks: list[dict[str, Any]] = []
    if isinstance(raw_chunks, list):
        for item in raw_chunks[:3]:
            if isinstance(item, dict):
                chunks.append(item)

    if not answer:
        return None, chunks, "Reponse vide renvoyee par /chat"

    return answer, chunks, None


def format_pole3_sources(chunks: list[dict[str, Any]]) -> str:
    if not chunks:
        return ""

    lines = ["Sources Pole3 (top chunks):"]
    for chunk in chunks[:3]:
        file_path = str(chunk.get("file_path", "(inconnu)"))
        start_line = chunk.get("start_line", "?")
        end_line = chunk.get("end_line", "?")
        weight = chunk.get("weight", "?")
        lines.append(f"- {file_path}:{start_line}-{end_line} ({weight}%)")

    return "\n".join(lines)
