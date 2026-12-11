from __future__ import annotations

from typing import Any

try:
    from .DataIngestor import ingest_repository
except ImportError:
    from DataIngestor import ingest_repository


def run_data_ingestor(github_url: str) -> tuple[dict[str, Any] | None, str | None]:
    cleaned_url = github_url.strip()
    if not cleaned_url:
        return None, "URL GitHub vide."

    try:
        payload = ingest_repository(cleaned_url)
    except Exception as exc:
        return None, f"Echec DataIngestor: {exc}"

    if not isinstance(payload, dict):
        return None, "Sortie inattendue de DataIngestor (objet JSON attendu)."

    return payload, None


def format_ingest_success(payload: dict[str, Any]) -> str:
    repo_url = str(payload.get("repository_url", "")).strip() or "(inconnu)"
    file_count = int(payload.get("file_count", 0))
    output_display = str(payload.get("json_path", "backend/app/json/<repo>.json"))

    return (
        "Ingestion terminee via DataIngestor.py\n"
        f"Repository: {repo_url}\n"
        f"Fichiers analyses: {file_count}\n"
        f"JSON: {output_display}"
    )
