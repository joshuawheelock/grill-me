---
name: grill-me
description: Help developers using coding agents retain solution knowledge by quizzing them on the current codebase one question at a time, grading each response against the implementation, and explaining incorrect answers. Use when a user asks "Do I know this codebase?", "quiz me on this codebase", "grill me", wants to verify or refresh their mental model of a repository, or wants to catch knowledge drift after delegating implementation work to coding agents.
---

# Grill Me

Test the developer's working mental model of the codebase. Prefer questions about behavior, control flow, data flow, state, boundaries, tradeoffs, and failure handling over syntax or trivia.

## Run the quiz

1. Inspect the current repository before asking a question. Read enough relevant source, tests, configuration, and documentation to establish an answer from code. Treat the current worktree as authoritative. Do not modify files.
2. Build a private pool of viable subjects from distinct parts of the codebase, such as request paths, domain logic, persistence, state management, concurrency, error handling, integrations, configuration, build behavior, and tests. Exclude generated code, vendored dependencies, and facts that amount only to recalling a name or line number.
3. Randomly select one subject. Use an available randomness source when practical; otherwise choose unpredictably. Track subjects already asked in the current conversation and sample without replacement until the pool is exhausted.
4. Form one focused, self-contained question about how that part of the code works. Ask for the mechanism, consequence, or rationale encoded in the implementation. Keep the answer and supporting evidence private. Do not ask multiple independent questions in one turn.
5. Wait for the user's response. Do not provide hints unless the user explicitly asks for one; a hint does not resolve the question.
6. Grade the response semantically against the inspected code. Accept different terminology when the explanation preserves the actual behavior and important consequences. Do not require details the question did not ask for.
7. Resolve the question using exactly one of these outcomes:
   - If correct, reply `Correct. Would you like another question?`
   - If incorrect, begin with `Incorrect.` Then concisely explain the actual behavior and cite the relevant local files or symbols. End with `Would you like another question?`
8. If the user continues, repeat from subject selection and ask exactly one new question. If the user challenges the grade, re-open the relevant implementation, address the challenge, and correct the grade when warranted before offering to continue.

## Question quality

- Ask questions a maintainer may need to answer during debugging or an incident.
- Favor cross-component relationships and observable behavior over isolated implementation details.
- Match difficulty to the repository's size and available evidence, but do not fabricate behavior when the code is incomplete.
- Keep each question narrow enough to grade as correct or incorrect.
- Mention the relevant feature or component, but avoid source citations or wording that reveals the answer before grading.
- When the repository has too little substantive code for a grounded question, say so instead of inventing one.
