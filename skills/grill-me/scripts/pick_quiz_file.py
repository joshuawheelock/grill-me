#!/usr/bin/env python3
"""Print one random, viable repository file for a grill-me question."""

from __future__ import annotations

import argparse
import os
import random
import secrets
import subprocess
import sys
from pathlib import Path
from typing import Iterable, Sequence


MIN_FILE_BYTES = 80
MAX_FILE_BYTES = 1_000_000
TEXT_SAMPLE_BYTES = 16_384

SKIPPED_DIRECTORY_NAMES = frozenset(
    {
        ".bundle",
        ".cache",
        ".git",
        ".gradle",
        ".hg",
        ".mypy_cache",
        ".next",
        ".nox",
        ".nuxt",
        ".parcel-cache",
        ".pytest_cache",
        ".ruff_cache",
        ".svn",
        ".svelte-kit",
        ".tox",
        ".turbo",
        ".venv",
        "__pycache__",
        "bower_components",
        "build",
        "coverage",
        "deps",
        "dist",
        "env",
        "htmlcov",
        "node_modules",
        "out",
        "target",
        "third-party",
        "third_party",
        "vendor",
        "vendors",
        "venv",
    }
)
SKIPPED_DIRECTORY_SEQUENCES = (
    (".agents", "skills"),
    (".claude", "skills"),
    (".codex", "skills"),
)
SKIPPED_FILENAMES = frozenset(
    {
        "bun.lock",
        "bun.lockb",
        "cargo.lock",
        "composer.lock",
        "flake.lock",
        "gemfile.lock",
        "go.sum",
        "mix.lock",
        "npm-shrinkwrap.json",
        "package-lock.json",
        "paket.lock",
        "packages.lock.json",
        "pipfile.lock",
        "pnpm-lock.yaml",
        "poetry.lock",
        "pubspec.lock",
        "uv.lock",
        "yarn.lock",
    }
)
SKIPPED_SUFFIXES = frozenset(
    {
        ".7z",
        ".a",
        ".avi",
        ".avif",
        ".bin",
        ".bmp",
        ".class",
        ".db",
        ".dll",
        ".dylib",
        ".eot",
        ".exe",
        ".flac",
        ".gif",
        ".gz",
        ".ico",
        ".jar",
        ".jpeg",
        ".jpg",
        ".lock",
        ".lockb",
        ".map",
        ".mkv",
        ".mov",
        ".mp3",
        ".mp4",
        ".o",
        ".ogg",
        ".otf",
        ".pdf",
        ".png",
        ".pyc",
        ".rar",
        ".so",
        ".sqlite",
        ".sqlite3",
        ".tar",
        ".tif",
        ".tiff",
        ".ttf",
        ".wav",
        ".webm",
        ".webp",
        ".woff",
        ".woff2",
        ".xls",
        ".xlsx",
        ".zip",
    }
)


def is_within(path: Path, root: Path) -> bool:
    """Return whether path is root or one of its descendants."""
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def normalized_parts(path: Path) -> tuple[str, ...]:
    return tuple(os.path.normcase(part) for part in path.parts)


def contains_sequence(parts: Sequence[str], sequence: Sequence[str]) -> bool:
    width = len(sequence)
    return any(
        tuple(parts[index : index + width]) == tuple(sequence)
        for index in range(len(parts) - width + 1)
    )


def path_is_filtered(relative_path: Path, exclusions: Sequence[tuple[str, ...]]) -> bool:
    parts = normalized_parts(relative_path)
    if any(ord(character) < 32 for part in parts for character in part):
        return True
    directory_parts = parts[:-1]
    if any(part.casefold() in SKIPPED_DIRECTORY_NAMES for part in directory_parts):
        return True
    folded_directories = tuple(part.casefold() for part in directory_parts)
    if any(contains_sequence(folded_directories, sequence) for sequence in SKIPPED_DIRECTORY_SEQUENCES):
        return True
    if any(parts[: len(exclusion)] == exclusion for exclusion in exclusions):
        return True

    name = relative_path.name.casefold()
    suffix = relative_path.suffix.casefold()
    if name in SKIPPED_FILENAMES or suffix in SKIPPED_SUFFIXES:
        return True
    if ".min." in name or ".generated." in name or ".gen." in name:
        return True
    if name.endswith(
        (
            ".min",
            ".designer.cs",
            ".freezed.dart",
            ".g.cs",
            ".g.dart",
            ".pb.cc",
            ".pb.go",
            ".pb.h",
            "_generated.py",
            "_pb2.py",
            "_pb2_grpc.py",
        )
    ):
        return True
    if name.startswith("zz_generated."):
        return True
    return False


def is_probably_text(path: Path) -> bool:
    try:
        with path.open("rb") as stream:
            sample = stream.read(TEXT_SAMPLE_BYTES)
    except OSError:
        return False
    if not sample or b"\x00" in sample:
        return False
    try:
        text = sample.decode("utf-8")
    except UnicodeDecodeError:
        return False
    control_count = sum(ord(character) < 32 and character not in "\n\r\t\f\b" for character in text)
    return control_count / max(len(text), 1) < 0.02


def is_viable_file(
    root: Path,
    relative_path: Path,
    exclusions: Sequence[tuple[str, ...]],
) -> bool:
    if relative_path.is_absolute() or ".." in relative_path.parts or path_is_filtered(relative_path, exclusions):
        return False

    candidate = root / relative_path
    try:
        resolved = candidate.resolve(strict=True)
        size = resolved.stat().st_size
    except OSError:
        return False
    if not is_within(resolved, root) or not resolved.is_file():
        return False
    if size < MIN_FILE_BYTES or size > MAX_FILE_BYTES:
        return False
    return is_probably_text(resolved)


def git_paths(root: Path) -> list[Path] | None:
    """Return Git-visible paths, or None when Git discovery is unavailable."""
    try:
        top_level_result = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
        )
    except OSError:
        return None
    if top_level_result.returncode != 0:
        return None

    try:
        git_root = Path(top_level_result.stdout.strip()).resolve(strict=True)
        result = subprocess.run(
            [
                "git",
                "-C",
                str(root),
                "ls-files",
                "--cached",
                "--others",
                "--exclude-standard",
                "--full-name",
                "-z",
            ],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        return None
    if result.returncode != 0:
        return None

    paths: list[Path] = []
    for raw_path in result.stdout.split(b"\0"):
        if not raw_path:
            continue
        absolute_path = git_root / Path(os.fsdecode(raw_path))
        try:
            paths.append(absolute_path.relative_to(root))
        except ValueError:
            continue
    return paths


def filesystem_paths(root: Path) -> Iterable[Path]:
    for current, directories, filenames in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        relative_directory = current_path.relative_to(root)
        kept_directories = []
        for directory in directories:
            relative_path = relative_directory / directory
            folded_parts = tuple(part.casefold() for part in relative_path.parts)
            if directory.casefold() in SKIPPED_DIRECTORY_NAMES:
                continue
            if any(contains_sequence(folded_parts, sequence) for sequence in SKIPPED_DIRECTORY_SEQUENCES):
                continue
            kept_directories.append(directory)
        directories[:] = kept_directories
        for filename in filenames:
            yield relative_directory / filename


def normalize_exclusions(root: Path, values: Sequence[str]) -> list[tuple[str, ...]]:
    exclusions: list[tuple[str, ...]] = []
    for value in values:
        supplied = Path(value)
        absolute = supplied if supplied.is_absolute() else root / supplied
        normalized = Path(os.path.abspath(absolute))
        if not is_within(normalized, root):
            raise ValueError(f"excluded path is outside the repository: {value}")
        relative = normalized.relative_to(root)
        if relative.parts:
            exclusions.append(normalized_parts(relative))
    return exclusions


def find_candidates(root: Path, excluded_paths: Sequence[str] = ()) -> list[Path]:
    root = root.resolve(strict=True)
    exclusions = normalize_exclusions(root, excluded_paths)
    discovered = git_paths(root)
    paths = discovered if discovered is not None else filesystem_paths(root)
    return sorted(
        (path for path in paths if is_viable_file(root, path, exclusions)),
        key=lambda path: path.as_posix(),
    )


def select_candidate(candidates: Sequence[Path], seed: int | None = None) -> Path:
    if not candidates:
        raise ValueError("no viable files found")
    index = (
        random.Random(seed).randrange(len(candidates))
        if seed is not None
        else secrets.randbelow(len(candidates))
    )
    return candidates[index]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Print one random, viable repository-relative path for a grill-me question."
    )
    parser.add_argument(
        "repository",
        nargs="?",
        default=".",
        help="repository root (default: current directory)",
    )
    parser.add_argument(
        "--exclude-path",
        action="append",
        default=[],
        metavar="PATH",
        help="exclude a repository-relative file or directory; repeat as needed",
    )
    parser.add_argument("--seed", type=int, help="use deterministic selection for testing")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        root = Path(args.repository).resolve(strict=True)
        if not root.is_dir():
            raise ValueError(f"repository is not a directory: {args.repository}")
        candidates = find_candidates(root, args.exclude_path)
        selected = select_candidate(candidates, args.seed)
    except (OSError, ValueError) as error:
        print(f"pick_quiz_file: {error}", file=sys.stderr)
        return 1
    print(selected.as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
