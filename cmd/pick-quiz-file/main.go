package main

import (
	"bytes"
	cryptorand "crypto/rand"
	"errors"
	"fmt"
	"io"
	"math/big"
	mathrand "math/rand"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"sort"
	"strconv"
	"strings"
	"unicode/utf8"
)

const (
	minFileBytes   int64 = 80
	maxFileBytes   int64 = 1_000_000
	textSampleSize       = 16_384
)

var (
	errHelp = errors.New("help requested")

	skippedDirectoryNames = map[string]struct{}{
		".bundle": {}, ".cache": {}, ".git": {}, ".gradle": {}, ".hg": {},
		".mypy_cache": {}, ".next": {}, ".nox": {}, ".nuxt": {}, ".parcel-cache": {},
		".pytest_cache": {}, ".ruff_cache": {}, ".svn": {}, ".svelte-kit": {},
		".tox": {}, ".turbo": {}, ".venv": {}, "__pycache__": {}, "bower_components": {},
		"build": {}, "coverage": {}, "deps": {}, "dist": {}, "env": {}, "htmlcov": {},
		"node_modules": {}, "out": {}, "target": {}, "third-party": {}, "third_party": {},
		"vendor": {}, "vendors": {}, "venv": {},
	}
	skippedDirectorySequences = [][]string{
		{".agents", "skills"},
		{".claude", "skills"},
		{".codex", "skills"},
	}
	skippedFilenames = map[string]struct{}{
		"bun.lock": {}, "bun.lockb": {}, "cargo.lock": {}, "composer.lock": {},
		"flake.lock": {}, "gemfile.lock": {}, "go.sum": {}, "mix.lock": {},
		"npm-shrinkwrap.json": {}, "package-lock.json": {}, "paket.lock": {},
		"packages.lock.json": {}, "pipfile.lock": {}, "pnpm-lock.yaml": {},
		"poetry.lock": {}, "pubspec.lock": {}, "uv.lock": {}, "yarn.lock": {},
	}
	skippedSuffixes = map[string]struct{}{
		".7z": {}, ".a": {}, ".avi": {}, ".avif": {}, ".bin": {}, ".bmp": {},
		".class": {}, ".db": {}, ".dll": {}, ".dylib": {}, ".eot": {}, ".exe": {},
		".flac": {}, ".gif": {}, ".gz": {}, ".ico": {}, ".jar": {}, ".jpeg": {},
		".jpg": {}, ".lock": {}, ".lockb": {}, ".map": {}, ".mkv": {}, ".mov": {},
		".mp3": {}, ".mp4": {}, ".o": {}, ".ogg": {}, ".otf": {}, ".pdf": {},
		".png": {}, ".pyc": {}, ".rar": {}, ".so": {}, ".sqlite": {}, ".sqlite3": {},
		".tar": {}, ".tif": {}, ".tiff": {}, ".ttf": {}, ".wav": {}, ".webm": {},
		".webp": {}, ".woff": {}, ".woff2": {}, ".xls": {}, ".xlsx": {}, ".zip": {},
	}
	skippedGeneratedSuffixes = []string{
		".min", ".designer.cs", ".freezed.dart", ".g.cs", ".g.dart", ".pb.cc",
		".pb.go", ".pb.h", "_generated.py", "_pb2.py", "_pb2_grpc.py",
	}
)

type options struct {
	repository string
	exclusions []string
	seed       *int64
}

func parseArguments(arguments []string) (options, error) {
	parsed := options{repository: "."}
	repositorySet := false
	for index := 0; index < len(arguments); index++ {
		argument := arguments[index]
		switch {
		case argument == "-h" || argument == "--help":
			return options{}, errHelp
		case argument == "--exclude-path":
			index++
			if index >= len(arguments) {
				return options{}, errors.New("--exclude-path requires a value")
			}
			parsed.exclusions = append(parsed.exclusions, arguments[index])
		case strings.HasPrefix(argument, "--exclude-path="):
			parsed.exclusions = append(parsed.exclusions, strings.TrimPrefix(argument, "--exclude-path="))
		case argument == "--seed":
			index++
			if index >= len(arguments) {
				return options{}, errors.New("--seed requires a value")
			}
			seed, err := strconv.ParseInt(arguments[index], 10, 64)
			if err != nil {
				return options{}, fmt.Errorf("invalid --seed value: %w", err)
			}
			parsed.seed = &seed
		case strings.HasPrefix(argument, "--seed="):
			seed, err := strconv.ParseInt(strings.TrimPrefix(argument, "--seed="), 10, 64)
			if err != nil {
				return options{}, fmt.Errorf("invalid --seed value: %w", err)
			}
			parsed.seed = &seed
		case strings.HasPrefix(argument, "-"):
			return options{}, fmt.Errorf("unknown option: %s", argument)
		default:
			if repositorySet {
				return options{}, fmt.Errorf("unexpected positional argument: %s", argument)
			}
			parsed.repository = argument
			repositorySet = true
		}
	}
	return parsed, nil
}

func canonicalDirectory(path string) (string, error) {
	absolute, err := filepath.Abs(path)
	if err != nil {
		return "", err
	}
	canonical, err := filepath.EvalSymlinks(absolute)
	if err != nil {
		return "", err
	}
	info, err := os.Stat(canonical)
	if err != nil {
		return "", err
	}
	if !info.IsDir() {
		return "", fmt.Errorf("repository is not a directory: %s", path)
	}
	return canonical, nil
}

func pathKey(path string) string {
	cleaned := filepath.Clean(path)
	if runtime.GOOS == "windows" {
		return strings.ToLower(cleaned)
	}
	return cleaned
}

func isWithin(path, root string) bool {
	relative, err := filepath.Rel(root, path)
	if err != nil {
		return false
	}
	return relative != ".." && !strings.HasPrefix(relative, ".."+string(filepath.Separator)) && !filepath.IsAbs(relative)
}

func normalizeExclusions(root string, values []string) ([]string, error) {
	exclusions := make([]string, 0, len(values))
	for _, value := range values {
		path := value
		if !filepath.IsAbs(path) {
			path = filepath.Join(root, path)
		}
		absolute, err := filepath.Abs(path)
		if err != nil {
			return nil, err
		}
		absolute = filepath.Clean(absolute)
		if !isWithin(absolute, root) {
			return nil, fmt.Errorf("excluded path is outside the repository: %s", value)
		}
		relative, err := filepath.Rel(root, absolute)
		if err != nil {
			return nil, err
		}
		if relative != "." {
			exclusions = append(exclusions, pathKey(relative))
		}
	}
	return exclusions, nil
}

func containsSequence(parts, sequence []string) bool {
	if len(sequence) > len(parts) {
		return false
	}
	for start := 0; start <= len(parts)-len(sequence); start++ {
		matches := true
		for offset := range sequence {
			if !strings.EqualFold(parts[start+offset], sequence[offset]) {
				matches = false
				break
			}
		}
		if matches {
			return true
		}
	}
	return false
}

func pathHasControlCharacter(path string) bool {
	for _, character := range path {
		if character < 32 {
			return true
		}
	}
	return false
}

func isExcluded(relative string, exclusions []string) bool {
	candidate := pathKey(relative)
	for _, exclusion := range exclusions {
		if candidate == exclusion || strings.HasPrefix(candidate, exclusion+string(filepath.Separator)) {
			return true
		}
	}
	return false
}

func pathIsFiltered(relative string, exclusions []string) bool {
	if pathHasControlCharacter(relative) || isExcluded(relative, exclusions) {
		return true
	}
	parts := strings.Split(filepath.Clean(relative), string(filepath.Separator))
	for _, directory := range parts[:len(parts)-1] {
		if _, exists := skippedDirectoryNames[strings.ToLower(directory)]; exists {
			return true
		}
	}
	directories := parts[:len(parts)-1]
	for _, sequence := range skippedDirectorySequences {
		if containsSequence(directories, sequence) {
			return true
		}
	}

	name := strings.ToLower(filepath.Base(relative))
	if _, exists := skippedFilenames[name]; exists {
		return true
	}
	if _, exists := skippedSuffixes[strings.ToLower(filepath.Ext(name))]; exists {
		return true
	}
	if strings.Contains(name, ".min.") || strings.Contains(name, ".generated.") || strings.Contains(name, ".gen.") {
		return true
	}
	for _, suffix := range skippedGeneratedSuffixes {
		if strings.HasSuffix(name, suffix) {
			return true
		}
	}
	return strings.HasPrefix(name, "zz_generated.")
}

func isProbablyText(path string) bool {
	file, err := os.Open(path)
	if err != nil {
		return false
	}
	defer file.Close()

	sample, err := io.ReadAll(io.LimitReader(file, textSampleSize))
	if err != nil || len(sample) == 0 || bytes.IndexByte(sample, 0) >= 0 || !utf8.Valid(sample) {
		return false
	}
	controls := 0
	runes := 0
	for len(sample) > 0 {
		character, width := utf8.DecodeRune(sample)
		runes++
		if character < 32 && character != '\n' && character != '\r' && character != '\t' && character != '\f' && character != '\b' {
			controls++
		}
		sample = sample[width:]
	}
	return float64(controls)/float64(runes) < 0.02
}

func viableFile(root, relative string, exclusions []string) bool {
	if filepath.IsAbs(relative) || relative == "." || relative == ".." || strings.HasPrefix(relative, ".."+string(filepath.Separator)) {
		return false
	}
	if pathIsFiltered(relative, exclusions) {
		return false
	}

	resolved, err := filepath.EvalSymlinks(filepath.Join(root, relative))
	if err != nil || !isWithin(resolved, root) {
		return false
	}
	info, err := os.Stat(resolved)
	if err != nil || !info.Mode().IsRegular() || info.Size() < minFileBytes || info.Size() > maxFileBytes {
		return false
	}
	return isProbablyText(resolved)
}

func gitPaths(root string) ([]string, bool) {
	topLevelCommand := exec.Command("git", "-C", root, "rev-parse", "--show-toplevel")
	topLevelOutput, err := topLevelCommand.Output()
	if err != nil {
		return nil, false
	}
	gitRoot, err := canonicalDirectory(strings.TrimSpace(string(topLevelOutput)))
	if err != nil {
		return nil, false
	}

	listCommand := exec.Command(
		"git", "-C", root, "ls-files", "--cached", "--others", "--exclude-standard", "--full-name", "-z",
	)
	output, err := listCommand.Output()
	if err != nil {
		return nil, false
	}

	paths := make([]string, 0)
	for _, rawPath := range bytes.Split(output, []byte{0}) {
		if len(rawPath) == 0 {
			continue
		}
		absolute := filepath.Join(gitRoot, filepath.FromSlash(string(rawPath)))
		if !isWithin(absolute, root) {
			continue
		}
		relative, err := filepath.Rel(root, absolute)
		if err == nil {
			paths = append(paths, relative)
		}
	}
	return paths, true
}

func filesystemPaths(root string) ([]string, error) {
	paths := make([]string, 0)
	err := filepath.WalkDir(root, func(path string, entry os.DirEntry, walkErr error) error {
		if walkErr != nil {
			return nil
		}
		if path == root {
			return nil
		}
		relative, err := filepath.Rel(root, path)
		if err != nil {
			return nil
		}
		if entry.IsDir() {
			parts := strings.Split(relative, string(filepath.Separator))
			if _, skipped := skippedDirectoryNames[strings.ToLower(entry.Name())]; skipped {
				return filepath.SkipDir
			}
			for _, sequence := range skippedDirectorySequences {
				if containsSequence(parts, sequence) {
					return filepath.SkipDir
				}
			}
			return nil
		}
		paths = append(paths, relative)
		return nil
	})
	return paths, err
}

func findCandidates(repository string, excludedPaths []string) ([]string, error) {
	root, err := canonicalDirectory(repository)
	if err != nil {
		return nil, err
	}
	exclusions, err := normalizeExclusions(root, excludedPaths)
	if err != nil {
		return nil, err
	}

	discovered, usedGit := gitPaths(root)
	if !usedGit {
		discovered, err = filesystemPaths(root)
		if err != nil {
			return nil, err
		}
	}
	candidates := make([]string, 0, len(discovered))
	for _, path := range discovered {
		if viableFile(root, path, exclusions) {
			candidates = append(candidates, path)
		}
	}
	sort.Slice(candidates, func(left, right int) bool {
		return filepath.ToSlash(candidates[left]) < filepath.ToSlash(candidates[right])
	})
	return candidates, nil
}

func selectCandidate(candidates []string, seed *int64) (string, error) {
	if len(candidates) == 0 {
		return "", errors.New("no viable files found")
	}
	if seed != nil {
		generator := mathrand.New(mathrand.NewSource(*seed))
		return candidates[generator.Intn(len(candidates))], nil
	}
	index, err := cryptorand.Int(cryptorand.Reader, big.NewInt(int64(len(candidates))))
	if err != nil {
		return "", err
	}
	return candidates[index.Int64()], nil
}

func printUsage(writer io.Writer) {
	fmt.Fprintln(writer, "Usage: pick-quiz-file [repository] [--exclude-path PATH]... [--seed INTEGER]")
	fmt.Fprintln(writer, "Print one random, viable repository-relative path for a grill-me question.")
}

func run(arguments []string, stdout, stderr io.Writer) int {
	parsed, err := parseArguments(arguments)
	if errors.Is(err, errHelp) {
		printUsage(stdout)
		return 0
	}
	if err != nil {
		fmt.Fprintf(stderr, "pick_quiz_file: %v\n", err)
		return 1
	}
	candidates, err := findCandidates(parsed.repository, parsed.exclusions)
	if err == nil {
		var selected string
		selected, err = selectCandidate(candidates, parsed.seed)
		if err == nil {
			fmt.Fprintln(stdout, filepath.ToSlash(selected))
			return 0
		}
	}
	fmt.Fprintf(stderr, "pick_quiz_file: %v\n", err)
	return 1
}

func main() {
	os.Exit(run(os.Args[1:], os.Stdout, os.Stderr))
}
