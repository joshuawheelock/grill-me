from __future__ import annotations

import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "grill-me" / "scripts" / "pick_quiz_file.py"
SPEC = importlib.util.spec_from_file_location("pick_quiz_file", SCRIPT)
assert SPEC and SPEC.loader
pick_quiz_file = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pick_quiz_file)


def substantive_text(label: str) -> str:
    return (f"def {label}():\n    return 'substantive repository behavior'\n" * 4)


class PickQuizFileTests(unittest.TestCase):
    def test_filesystem_discovery_filters_noise_and_preserves_unusual_path(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            expected = root / "src" / "useful file.py"
            expected.parent.mkdir()
            expected.write_text(substantive_text("useful"), encoding="utf-8")

            (root / "dist").mkdir()
            (root / "dist" / "generated.py").write_text(substantive_text("generated"), encoding="utf-8")
            (root / ".agents" / "skills" / "installed").mkdir(parents=True)
            (root / ".agents" / "skills" / "installed" / "SKILL.md").write_text(
                substantive_text("installed_skill"), encoding="utf-8"
            )
            (root / "package-lock.json").write_text(substantive_text("lockfile"), encoding="utf-8")
            (root / "client.min.js").write_text(substantive_text("minified"), encoding="utf-8")
            (root / "empty.py").write_text("", encoding="utf-8")
            (root / "binary.dat").write_bytes(b"\x00" + b"x" * 200)
            (root / "too-large.py").write_bytes(b"x" * (pick_quiz_file.MAX_FILE_BYTES + 1))

            self.assertEqual(pick_quiz_file.find_candidates(root), [Path("src/useful file.py")])

    def test_git_discovery_respects_ignore_rules(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            try:
                completed = subprocess.run(
                    ["git", "init", "--quiet", str(root)],
                    check=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except OSError:
                self.skipTest("Git is unavailable")
            if completed.returncode != 0:
                self.skipTest("Git repository initialization failed")

            (root / ".gitignore").write_text("ignored.py\n", encoding="utf-8")
            (root / "ignored.py").write_text(substantive_text("ignored"), encoding="utf-8")
            (root / "tracked or untracked.py").write_text(substantive_text("visible"), encoding="utf-8")

            self.assertEqual(pick_quiz_file.find_candidates(root), [Path("tracked or untracked.py")])

    def test_repeated_exclusions_accept_files_and_directories(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "src").mkdir()
            (root / "tests").mkdir()
            (root / "src" / "first.py").write_text(substantive_text("first"), encoding="utf-8")
            (root / "src" / "second.py").write_text(substantive_text("second"), encoding="utf-8")
            (root / "tests" / "third.py").write_text(substantive_text("third"), encoding="utf-8")

            candidates = pick_quiz_file.find_candidates(
                root,
                ["src", "tests/third.py"],
            )
            self.assertEqual(candidates, [])

    def test_selection_seed_is_repeatable(self) -> None:
        candidates = [Path("a.py"), Path("b.py"), Path("c.py")]
        self.assertEqual(
            pick_quiz_file.select_candidate(candidates, seed=42),
            pick_quiz_file.select_candidate(candidates, seed=42),
        )

    def test_symlink_outside_repository_is_not_followed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            with tempfile.TemporaryDirectory() as outside_directory:
                root = Path(temporary_directory)
                outside = Path(outside_directory) / "outside.py"
                outside.write_text(substantive_text("outside"), encoding="utf-8")
                try:
                    (root / "linked.py").symlink_to(outside)
                except OSError:
                    self.skipTest("file symlinks are unavailable")

                self.assertEqual(pick_quiz_file.find_candidates(root), [])

    def test_cli_prints_only_the_selected_relative_path(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            expected = root / "source with spaces.py"
            expected.write_text(substantive_text("source"), encoding="utf-8")

            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(root), "--seed", "1"],
                check=False,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "source with spaces.py\n")
            self.assertEqual(result.stderr, "")

    def test_empty_repository_fails_without_stdout(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            result = subprocess.run(
                [sys.executable, str(SCRIPT), temporary_directory],
                check=False,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, "")
            self.assertIn("no viable files found", result.stderr)


if __name__ == "__main__":
    unittest.main()
