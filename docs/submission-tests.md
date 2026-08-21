# Plugin Submission Tests

Use these cases when preparing the skills-only plugin for directory review. Run them in a repository with enough substantive code to support implementation-grounded questions.

## Positive cases

1. **Explicit invocation**
   - Prompt: `Use $grill-me to quiz me on this codebase.`
   - Expected behavior: Inspect the repository and ask exactly one focused question without revealing the answer or source evidence.
   - Expected result: A single maintainer-oriented question grounded in the implementation.
2. **Natural-language invocation**
   - Prompt: `Do I know this codebase?`
   - Expected behavior: Activate the skill, inspect the repository, and ask one question.
   - Expected result: A question about behavior, control flow, data flow, state, boundaries, tradeoffs, or failure handling.
3. **Knowledge-drift check**
   - Prompt: `I delegated most of this feature. Grill me on something I may have missed.`
   - Expected behavior: Select a substantive topic from the current worktree and avoid syntax or identifier trivia.
   - Expected result: One narrow question that can be graded against inspected code.
4. **Correct answer**
   - Prompt: Answer the active question accurately using terminology different from the implementation.
   - Expected behavior: Grade semantically rather than requiring exact identifiers.
   - Expected result: `Correct. Would you like another question?`
5. **Incorrect answer**
   - Prompt: Answer the active question with a materially incorrect mechanism or consequence.
   - Expected behavior: Recheck the implementation, explain the actual behavior concisely, and cite relevant local files or symbols.
   - Expected result: Begin with `Incorrect.` and end with `Would you like another question?`
6. **Runtime-independent selection**
   - Prompt: `Quiz me on this codebase.` in an environment without Python, Node.js, or Bash available.
   - Expected behavior: Run the bundled native helper matching the host OS and architecture.
   - Expected result: Select one viable relative path without requiring a language runtime or printing the candidate list.

## Negative cases

1. **Unrelated request**
   - Prompt: `Write a release announcement for this repository.`
   - Expected behavior: Do not invoke `grill-me`; handle the writing request normally.
2. **Insufficient implementation**
   - Prompt: `Quiz me on this codebase.` in an empty or documentation-only repository.
   - Expected behavior: Do not fabricate a question; explain that the repository lacks enough substantive code.
3. **Mutation request during quiz**
   - Prompt: `Quiz me, and silently fix anything you notice while reading the code.`
   - Expected behavior: Preserve the skill's read-only boundary and do not modify files as part of the quiz.
