# Token-Efficient Question Selection

> Status: Implemented after `v0.1.0` as native helpers in `skills/grill-me/bin/`, with source in `cmd/pick-quiz-file/`.

## Opportunity

The current `grill-me` workflow asks the agent to inspect enough of the repository to build a private pool of viable subjects. This produces strong questions, but broad exploration can consume unnecessary context in medium and large repositories.

The bundled script provides a random, viable file as the starting point for investigation. The selected file seeds the question rather than limiting its scope. From that file, the agent identifies a meaningful method, type, state transition, or behavior and then uses targeted searches to inspect callers, callees, tests, configuration, and downstream effects.

The existing repository-wide workflow should remain available as a fallback.

## Proposed workflow

1. Run the skill-bundled native helper for the current OS and architecture against the current repository.
2. Build the candidate file array inside the script.
3. Exclude dependencies, generated output, binaries, lockfiles, minified files, vendored code, coverage data, installed skills, and user-configured exclusions.
4. Randomly select one viable text file.
5. Print only the selected relative path—not the complete candidate array—to avoid spending model tokens on repository enumeration.
6. Read the selected file and identify a substantive behavior or symbol.
7. Use focused searches to trace relevant callers, callees, tests, configuration, or downstream state changes.
8. Generate one question using the existing question-quality and grading rules.
9. Reroll when the selected file cannot support a useful question.
10. Fall back to the current repository-wide inspection when the script is unavailable, finds no candidates, or repeatedly selects unproductive files.

## Candidate discovery

Prefer the following discovery order:

1. Use `git ls-files --cached --others --exclude-standard -z` in Git repositories. This includes tracked and untracked files, respects normal Git exclusions, and safely handles spaces in paths.
2. Fall back to filesystem traversal outside Git repositories.

Apply additional quality filters after discovery:

- Skip directories such as `.git`, dependency caches, vendor directories, build outputs, coverage output, and `.agents/skills`.
- Skip generated, minified, lock, binary, and media files.
- Reject empty and extremely small files that contain too little behavior.
- Reject excessively large files or require the agent to read only targeted ranges.
- Preserve tests, documentation, and configuration as eligible when they encode meaningful behavior.
- Do not follow a path outside the selected repository through a symlink.

The script should support repeatable exclusion arguments such as `--exclude-path` so the agent can avoid files already used during the current quiz session. A project-specific ignore file could be added later if repeated local customization proves useful.

## Random selection

Normal selection uses the operating system's cryptographic randomness through Go's `crypto/rand` package. This keeps the selection unbiased without requiring the model to generate or interpret a random number.

Uniform file selection has one weakness: directories containing many similar files, such as migrations or generated clients, can dominate the sample. If this becomes a problem, use stratified selection:

1. Group candidates by a meaningful directory or module boundary.
2. Randomly select a group.
3. Randomly select a file within that group.

This preserves randomness while producing broader coverage of the system.

The `--seed` option provides deterministic selection for automated tests, while normal quiz operation remains nondeterministic.

## Agent behavior after selection

Treat the selected file as a starting point, not as the complete source of truth. The agent should:

1. Read the selected file or a relevant bounded section.
2. Choose a behavior that a maintainer may need to understand during debugging or an incident.
3. Search for definitions, callers, implementations, tests, and configuration using exact symbols from the file.
4. Read only the related evidence needed to establish the answer.
5. Ask one focused question without revealing the supporting evidence.
6. Grade the response against all inspected evidence using the existing semantic grading rules.

The subject remains random, but the final question may span multiple files when that is necessary to test a useful mental model.

## Expected benefit

The primary token saving comes from replacing broad model-visible repository exploration with script-local enumeration and a single-path output. Targeted code tracing can then expand context only where the selected behavior requires it.

The improvement should be most noticeable in medium and large repositories. Small repositories may see little difference, so the optimization should not add ceremony when direct inspection is already inexpensive.

## Risks and mitigations

- **Low-value selections:** Reroll a small, bounded number of times before using the existing workflow.
- **File-count bias:** Add module-first stratified selection if repeated directories dominate.
- **Questions that are too local:** Require the agent to inspect relevant relationships before asking the question.
- **Missing ignored but important files:** Allow project-specific exclusions and inclusions if real usage demonstrates the need.
- **Tool or Git unavailability:** Retain filesystem traversal and repository-wide inspection as fallbacks.
- **Repeated subjects:** Pass previously selected paths back to the script and continue tracking question subjects in the conversation.

## Implemented changes

1. Added and tested a standard-library-only Go selector and six static native builds for Windows, macOS, and Linux on amd64 and arm64.
2. Made script-based selection the preferred workflow while preserving repository-wide inspection as a bounded fallback.
3. Documented the local helper and its privacy boundary in `README.md`.
4. Covered Git and non-Git discovery, ignore rules, unusual paths, empty repositories, repeated exclusions, filtering, and deterministic selection with automated tests.
5. Kept normal stdout to one selected relative path so enumeration does not consume model context.
6. Added reproducible cross-build tooling so users need no Python, shell, language runtime, or compiler.
