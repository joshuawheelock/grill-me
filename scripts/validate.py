#!/usr/bin/env python3
"""Validate the distributable grill-me skill and plugin metadata."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
JSON_FILES = (
    ROOT / ".codex-plugin" / "plugin.json",
    ROOT / ".claude-plugin" / "plugin.json",
    ROOT / ".claude-plugin" / "marketplace.json",
    ROOT / ".cursor-plugin" / "plugin.json",
    ROOT / "plugin.json",
)
SKILL = ROOT / "skills" / "grill-me" / "SKILL.md"
OPENAI_YAML = ROOT / "skills" / "grill-me" / "agents" / "openai.yaml"
PICKER_SOURCE = ROOT / "cmd" / "pick-quiz-file" / "main.go"
PICKER_TEST = ROOT / "cmd" / "pick-quiz-file" / "main_test.go"
PICKER_BUILDER = ROOT / "tools" / "build-picker" / "main.go"
PICKER_BINARIES = {
    "pick-quiz-file-windows-amd64.exe": b"MZ",
    "pick-quiz-file-windows-arm64.exe": b"MZ",
    "pick-quiz-file-darwin-amd64": b"\xcf\xfa\xed\xfe",
    "pick-quiz-file-darwin-arm64": b"\xcf\xfa\xed\xfe",
    "pick-quiz-file-linux-amd64": b"\x7fELF",
    "pick-quiz-file-linux-arm64": b"\x7fELF",
}


def fail(message: str) -> None:
    raise ValueError(message)


def load_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        fail(f"{path.relative_to(ROOT)}: {error}")


def require_file(path: Path, label: str) -> None:
    if not path.is_file():
        fail(f"{label} points to missing file: {path.relative_to(ROOT)}")


def resolve_manifest_path(value: str) -> Path:
    if not value.startswith("./"):
        fail(f"plugin path must start with './': {value}")
    resolved = (ROOT / value[2:]).resolve()
    if ROOT not in resolved.parents and resolved != ROOT:
        fail(f"plugin path escapes repository: {value}")
    return resolved


def validate() -> None:
    documents = {path: load_json(path) for path in JSON_FILES}
    codex = documents[ROOT / ".codex-plugin" / "plugin.json"]
    claude = documents[ROOT / ".claude-plugin" / "plugin.json"]
    marketplace = documents[ROOT / ".claude-plugin" / "marketplace.json"]
    cursor = documents[ROOT / ".cursor-plugin" / "plugin.json"]
    antigravity = documents[ROOT / "plugin.json"]

    for manifest_name, manifest in (("Codex", codex), ("Claude", claude), ("Cursor", cursor)):
        if manifest.get("name") != "grill-me":
            fail(f"{manifest_name} manifest name must be 'grill-me'")
        if not re.fullmatch(r"\d+\.\d+\.\d+", str(manifest.get("version", ""))):
            fail(f"{manifest_name} manifest must use a strict semantic version")
        if not manifest.get("description"):
            fail(f"{manifest_name} manifest is missing a description")

    if len({codex["version"], claude["version"], cursor["version"]}) != 1:
        fail("Codex, Claude, and Cursor plugin versions must match")

    if codex.get("skills") != "./skills/":
        fail("Codex manifest must expose ./skills/")
    require_file(SKILL, "Codex skills directory")

    if cursor.get("skills") != "./skills/":
        fail("Cursor manifest must expose ./skills/")
    if cursor.get("displayName") != "Grill Me":
        fail("Cursor manifest displayName must be 'Grill Me'")
    if cursor.get("category") != "developer-tools":
        fail("Cursor manifest category must be 'developer-tools'")
    cursor_logo = cursor.get("logo")
    if not isinstance(cursor_logo, str) or not cursor_logo:
        fail("Cursor manifest is missing its logo")
    require_file(resolve_manifest_path("./" + cursor_logo), "Cursor logo")

    if antigravity != {
        "$schema": "https://antigravity.google/schemas/v1/plugin.json",
        "name": "grill-me",
        "description": codex["description"],
    }:
        fail("Antigravity manifest must use the supported schema and shared plugin identity")

    interface = codex.get("interface", {})
    for field in ("displayName", "shortDescription", "longDescription", "developerName", "category"):
        if not interface.get(field):
            fail(f"Codex interface is missing {field}")
    for field in ("composerIcon", "logo"):
        require_file(resolve_manifest_path(interface.get(field, "")), field)

    prompts = interface.get("defaultPrompt", [])
    if not 1 <= len(prompts) <= 3 or any(len(prompt) > 128 for prompt in prompts):
        fail("Codex defaultPrompt must contain 1-3 entries of at most 128 characters")

    entries = marketplace.get("plugins", [])
    if marketplace.get("name") != "grill-me" or not any(
        entry.get("name") == "grill-me" and entry.get("source") == "./" for entry in entries
    ):
        fail("Claude marketplace must expose the repository-root grill-me plugin")

    skill_text = SKILL.read_text(encoding="utf-8")
    frontmatter = re.match(r"\A---\n(.*?)\n---\n", skill_text, re.DOTALL)
    if not frontmatter:
        fail("SKILL.md is missing YAML frontmatter")
    metadata = frontmatter.group(1)
    if not re.search(r"^name:\s*grill-me\s*$", metadata, re.MULTILINE):
        fail("SKILL.md frontmatter name must be grill-me")
    if not re.search(r"^description:\s*\S", metadata, re.MULTILINE):
        fail("SKILL.md frontmatter is missing a description")
    require_file(PICKER_SOURCE, "grill-me file selector source")
    require_file(PICKER_TEST, "grill-me file selector tests")
    require_file(PICKER_BUILDER, "grill-me file selector builder")
    for filename, signature in PICKER_BINARIES.items():
        binary = SKILL.parent / "bin" / filename
        require_file(binary, f"grill-me native helper {filename}")
        data = binary.read_bytes()
        if len(data) < 500_000 or not data.startswith(signature):
            fail(f"invalid native helper: {binary.relative_to(ROOT)}")
    if "bin/pick-quiz-file-<os>-<arch>" not in skill_text:
        fail("SKILL.md must route quiz selection through the bundled file selector")

    yaml_text = OPENAI_YAML.read_text(encoding="utf-8")
    for relative_asset in re.findall(r'icon_(?:small|large):\s*"([^"]+)"', yaml_text):
        require_file((SKILL.parent / relative_asset).resolve(), "openai.yaml icon")
    if "$grill-me" not in yaml_text:
        fail("openai.yaml default_prompt must mention $grill-me")

    tracked_text = [
        ROOT / "README.md",
        ROOT / "LICENSE",
        SKILL,
        OPENAI_YAML,
        ROOT / "docs" / "token-efficient-question-selection.md",
        ROOT / "go.mod",
        PICKER_SOURCE,
        PICKER_TEST,
        PICKER_BUILDER,
        *JSON_FILES,
    ]
    for path in tracked_text:
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if line.rstrip() != line:
                fail(f"{path.relative_to(ROOT)}:{number}: trailing whitespace")


if __name__ == "__main__":
    try:
        validate()
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"Validation failed: {error}", file=sys.stderr)
        raise SystemExit(1)
    print("Validation passed.")
