"""Configuration centralisée du backend.

Ce module lit les variables d'environnement et expose un objet Settings
utilisé par les routes et services (ingest, session, RAG).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _env_int(name: str, default_value: int) -> int:
    """Lit une variable d'environnement entière avec fallback.

    Args:
        - name (str): nom de la variable d'environnement.
        - default_value (int): valeur de secours si absente/invalide.

    Returns:
        - int: valeur convertie ou valeur par défaut.
    """
    raw = os.getenv(name)
    if raw is None:
        return default_value
    try:
        return int(raw)
    except ValueError:
        return default_value


@dataclass(frozen=True)
class Settings:
    """Ensemble des paramètres runtime du backend.

    Attributs:
        - temp_root (Path): racine des dossiers temporaires de session.
        - max_repo_size_bytes (int): taille max du repo cloné.
        - max_source_files (int): nombre max de fichiers source conservés.
        - max_source_bytes (int): volume max total des sources conservées.
        - max_single_file_bytes (int): taille max autorisée par fichier.
        - session_ttl_minutes (int): durée de vie d'une session inactive.
        - rag_top_k (int): nombre max de chunks retournés par recherche.
        - chunk_size_lines (int): taille d'un chunk en nombre de lignes.
        - chunk_overlap_lines (int): chevauchement entre chunks consécutifs.
        - cors_origins (list[str]): origines autorisées par CORS.
    """

    temp_root: Path
    max_repo_size_bytes: int
    max_source_files: int
    max_source_bytes: int
    max_single_file_bytes: int
    session_ttl_minutes: int
    rag_top_k: int
    chunk_size_lines: int
    chunk_overlap_lines: int
    cors_origins: list[str]


def load_settings() -> Settings:
    """Construit la configuration à partir de l'environnement.

    Returns:
        - Settings: instance immutable prête à être utilisée.
    """
    temp_root = Path(os.getenv("BRIDGE_TEMP_ROOT", "/tmp/eliza_bridge"))
    temp_root.mkdir(parents=True, exist_ok=True)

    origins_raw = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    )
    origins = [origin.strip() for origin in origins_raw.split(",") if origin.strip()]

    chunk_size_lines = max(10, _env_int("CHUNK_SIZE_LINES", 80))
    overlap_raw = _env_int("CHUNK_OVERLAP_LINES", 15)
    chunk_overlap_lines = max(0, min(overlap_raw, chunk_size_lines - 1))

    return Settings(
        temp_root=temp_root,
        max_repo_size_bytes=_env_int("MAX_REPO_SIZE_MB", 75) * 1024 * 1024,
        max_source_files=_env_int("MAX_SOURCE_FILES", 2000),
        max_source_bytes=_env_int("MAX_SOURCE_BYTES_MB", 30) * 1024 * 1024,
        max_single_file_bytes=_env_int("MAX_SINGLE_FILE_MB", 3) * 1024 * 1024,
        session_ttl_minutes=_env_int("SESSION_TTL_MINUTES", 180),
        rag_top_k=max(1, _env_int("RAG_TOP_K", 3)),
        chunk_size_lines=chunk_size_lines,
        chunk_overlap_lines=chunk_overlap_lines,
        cors_origins=origins,
    )


settings = load_settings()