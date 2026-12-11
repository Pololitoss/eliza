from __future__ import annotations

import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from git import GitCommandError, Repo

from app.config import Settings

GITHUB_URL_REGEX = re.compile(
    r"^https://(www\.)?github\.com/[^/\s]+/[^/\s]+/?$",
    re.IGNORECASE,
)

IGNORED_DIRS = {
    ".git",
    "node_modules",
    "dist",
    "build",
    "target",
    ".next",
    "__pycache__",
    "venv",
    ".venv",
    ".idea",
    ".vscode",
    "coverage",
}

IGNORED_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".bmp",
    ".svg",
    ".ico",
    ".mp4",
    ".mp3",
    ".wav",
    ".pdf",
    ".zip",
    ".tar",
    ".gz",
    ".7z",
    ".exe",
    ".dll",
    ".so",
}

SOURCE_EXTENSIONS = {
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".java",
    ".c",
    ".cc",
    ".cpp",
    ".h",
    ".hpp",
    ".cs",
    ".go",
    ".rs",
    ".rb",
    ".php",
    ".swift",
    ".kt",
    ".kts",
    ".scala",
    ".html",
    ".css",
    ".scss",
    ".sql",
    ".json",
    ".yml",
    ".yaml",
    ".xml",
    ".toml",
    ".md",
    ".sh",
    ".bash",
    ".zsh",
}

SOURCE_FILENAMES = {
    "Dockerfile",
    "Makefile",
    "CMakeLists.txt",
    "README",
    "README.md",
}


@dataclass
class IngestResult:
    workspace_dir: Path
    source_dir: Path
    file_count: int
    total_bytes: int


def normalize_and_validate_github_url(raw_url: str) -> str:
    candidate = raw_url.strip()
    if candidate.endswith(".git"):
        candidate = candidate[:-4]
    candidate = candidate.rstrip("/")

    if not GITHUB_URL_REGEX.match(candidate):
        raise ValueError("Invalid GitHub URL. Expected format: https://github.com/<owner>/<repo>")

    return candidate


def clone_and_filter_repository(
    github_url: str,
    session_id: str,
    settings: Settings,
) -> IngestResult:
    workspace_dir = Path(
        tempfile.mkdtemp(prefix=f"session_{session_id}_", dir=settings.temp_root)
    )
    clone_dir = workspace_dir / "repo"
    source_dir = workspace_dir / "source"

    try:
        Repo.clone_from(
            github_url,
            clone_dir.as_posix(),
            depth=1,
            single_branch=True,
        )
    except GitCommandError as exc:
        shutil.rmtree(workspace_dir, ignore_errors=True)
        raise ValueError(f"Unable to clone repository: {exc.stderr or exc}") from exc

    cloned_size = _directory_size(clone_dir)
    if cloned_size > settings.max_repo_size_bytes:
        shutil.rmtree(workspace_dir, ignore_errors=True)
        raise ValueError(
            "Repository is too large for this server. "
            f"Limit: {settings.max_repo_size_bytes // (1024 * 1024)} MB"
        )

    source_dir.mkdir(parents=True, exist_ok=True)
    file_count, total_bytes = _copy_source_files(clone_dir, source_dir, settings)

    if file_count == 0:
        shutil.rmtree(workspace_dir, ignore_errors=True)
        raise ValueError("No source files found after filtering")

    return IngestResult(
        workspace_dir=workspace_dir,
        source_dir=source_dir,
        file_count=file_count,
        total_bytes=total_bytes,
    )


def _copy_source_files(clone_dir: Path, source_dir: Path, settings: Settings) -> tuple[int, int]:
    kept_files = 0
    kept_bytes = 0

    for root, dirs, files in os.walk(clone_dir):
        dirs[:] = [directory for directory in dirs if directory not in IGNORED_DIRS]

        root_path = Path(root)
        relative_root = root_path.relative_to(clone_dir)
        if any(part in IGNORED_DIRS for part in relative_root.parts):
            continue

        for filename in files:
            source_file = root_path / filename

            if not _is_source_file(source_file):
                continue

            file_size = source_file.stat().st_size
            if file_size == 0 or file_size > settings.max_single_file_bytes:
                continue

            if kept_files + 1 > settings.max_source_files:
                raise ValueError(
                    "Repository has too many source files for this server. "
                    f"Limit: {settings.max_source_files}"
                )

            if kept_bytes + file_size > settings.max_source_bytes:
                raise ValueError(
                    "Source payload exceeds server limits after filtering. "
                    f"Limit: {settings.max_source_bytes // (1024 * 1024)} MB"
                )

            if not _is_utf8_text_file(source_file):
                continue

            target_file = source_dir / relative_root / filename
            target_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_file, target_file)
            kept_files += 1
            kept_bytes += file_size

    return kept_files, kept_bytes


def _is_source_file(path: Path) -> bool:
    suffix = path.suffix.lower()
    basename = path.name

    if suffix in IGNORED_EXTENSIONS:
        return False

    if basename in SOURCE_FILENAMES:
        return True

    if suffix in SOURCE_EXTENSIONS:
        return True

    return False


def _is_utf8_text_file(path: Path) -> bool:
    try:
        with path.open("r", encoding="utf-8") as handle:
            handle.read(2048)
    except UnicodeDecodeError:
        return False
    except OSError:
        return False
    return True


def _directory_size(root_dir: Path) -> int:
    total = 0
    for root, _, files in os.walk(root_dir):
        for filename in files:
            full_path = Path(root) / filename
            try:
                total += full_path.stat().st_size
            except OSError:
                continue
    return total
