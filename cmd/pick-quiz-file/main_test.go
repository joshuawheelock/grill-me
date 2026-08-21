package main

import (
	"bytes"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
)

func substantiveText(label string) []byte {
	return []byte(strings.Repeat("func "+label+"() string { return \"substantive repository behavior\" }\n", 4))
}

func writeTestFile(t *testing.T, path string, content []byte) {
	t.Helper()
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, content, 0o644); err != nil {
		t.Fatal(err)
	}
}

func TestFilesystemDiscoveryFiltersNoiseAndPreservesUnusualPath(t *testing.T) {
	root := t.TempDir()
	writeTestFile(t, filepath.Join(root, "src", "useful file.go"), substantiveText("useful"))
	writeTestFile(t, filepath.Join(root, "dist", "generated.go"), substantiveText("generated"))
	writeTestFile(t, filepath.Join(root, ".agents", "skills", "installed", "SKILL.md"), substantiveText("installed"))
	writeTestFile(t, filepath.Join(root, "package-lock.json"), substantiveText("lockfile"))
	writeTestFile(t, filepath.Join(root, "client.min.js"), substantiveText("minified"))
	writeTestFile(t, filepath.Join(root, "empty.go"), nil)
	writeTestFile(t, filepath.Join(root, "binary.dat"), append([]byte{0}, bytes.Repeat([]byte{'x'}, 200)...))
	writeTestFile(t, filepath.Join(root, "too-large.go"), bytes.Repeat([]byte{'x'}, int(maxFileBytes+1)))

	candidates, err := findCandidates(root, nil)
	if err != nil {
		t.Fatal(err)
	}
	if len(candidates) != 1 || filepath.ToSlash(candidates[0]) != "src/useful file.go" {
		t.Fatalf("unexpected candidates: %v", candidates)
	}
}

func TestGitDiscoveryRespectsIgnoreRules(t *testing.T) {
	root := t.TempDir()
	command := exec.Command("git", "init", "--quiet", root)
	if err := command.Run(); err != nil {
		t.Skip("Git repository initialization is unavailable")
	}
	writeTestFile(t, filepath.Join(root, ".gitignore"), []byte("ignored.go\n"))
	writeTestFile(t, filepath.Join(root, "ignored.go"), substantiveText("ignored"))
	writeTestFile(t, filepath.Join(root, "tracked or untracked.go"), substantiveText("visible"))

	candidates, err := findCandidates(root, nil)
	if err != nil {
		t.Fatal(err)
	}
	if len(candidates) != 1 || candidates[0] != "tracked or untracked.go" {
		t.Fatalf("unexpected candidates: %v", candidates)
	}
}

func TestRepeatedExclusionsAcceptFilesAndDirectories(t *testing.T) {
	root := t.TempDir()
	writeTestFile(t, filepath.Join(root, "src", "first.go"), substantiveText("first"))
	writeTestFile(t, filepath.Join(root, "src", "second.go"), substantiveText("second"))
	writeTestFile(t, filepath.Join(root, "tests", "third.go"), substantiveText("third"))

	candidates, err := findCandidates(root, []string{"src", filepath.Join("tests", "third.go")})
	if err != nil {
		t.Fatal(err)
	}
	if len(candidates) != 0 {
		t.Fatalf("expected no candidates, got %v", candidates)
	}
}

func TestSelectionSeedIsRepeatable(t *testing.T) {
	seed := int64(42)
	candidates := []string{"a.go", "b.go", "c.go"}
	first, err := selectCandidate(candidates, &seed)
	if err != nil {
		t.Fatal(err)
	}
	second, err := selectCandidate(candidates, &seed)
	if err != nil {
		t.Fatal(err)
	}
	if first != second {
		t.Fatalf("seeded selection changed: %q != %q", first, second)
	}
}

func TestSymlinkOutsideRepositoryIsNotFollowed(t *testing.T) {
	root := t.TempDir()
	outside := filepath.Join(t.TempDir(), "outside.go")
	writeTestFile(t, outside, substantiveText("outside"))
	if err := os.Symlink(outside, filepath.Join(root, "linked.go")); err != nil {
		t.Skip("file symlinks are unavailable")
	}
	candidates, err := findCandidates(root, nil)
	if err != nil {
		t.Fatal(err)
	}
	if len(candidates) != 0 {
		t.Fatalf("expected external symlink to be rejected, got %v", candidates)
	}
}

func TestRunPrintsOnlySelectedRelativePath(t *testing.T) {
	root := t.TempDir()
	writeTestFile(t, filepath.Join(root, "source with spaces.go"), substantiveText("source"))
	var stdout bytes.Buffer
	var stderr bytes.Buffer
	exitCode := run([]string{root, "--seed", "1"}, &stdout, &stderr)
	if exitCode != 0 || stdout.String() != "source with spaces.go\n" || stderr.Len() != 0 {
		t.Fatalf("exit=%d stdout=%q stderr=%q", exitCode, stdout.String(), stderr.String())
	}
}

func TestRunEmptyRepositoryFailsWithoutStdout(t *testing.T) {
	var stdout bytes.Buffer
	var stderr bytes.Buffer
	exitCode := run([]string{t.TempDir()}, &stdout, &stderr)
	if exitCode != 1 || stdout.Len() != 0 || !strings.Contains(stderr.String(), "no viable files found") {
		t.Fatalf("exit=%d stdout=%q stderr=%q", exitCode, stdout.String(), stderr.String())
	}
}

func TestPathKeyUsesRuntimeCaseRules(t *testing.T) {
	key := pathKey(filepath.Join("Some", "Path.go"))
	if runtime.GOOS == "windows" && key != strings.ToLower(key) {
		t.Fatalf("Windows path key was not case-folded: %q", key)
	}
}
