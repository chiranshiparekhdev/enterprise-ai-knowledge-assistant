
# Engineering Guidelines

## 1. Project Context

This project is an Enterprise AI Knowledge Assistant.

The goal is to build a production-oriented application that allows users
to upload documents, retrieve relevant information and receive
grounded answers from an LLM with source citations.

## 2. Engineering Principles

- Prioritize readable, maintainable and modular code.
- Follow established language and framework conventions.
- Prefer simple solutions over unnecessary abstractions.
- Keep business logic separate from HTTP and UI layers.
- Use clear naming conventions.
- Avoid duplicated code.
- Never introduce dependencies without explaining why they are needed.

## 3. AI Coding Agent Workflow

Before modifying code:

1. Understand the requirement.
2. Explore the relevant existing code.
3. Identify affected files and dependencies.
4. Explain the proposed approach.
5. Identify risks and edge cases.
6. Wait for approval before making changes.

For implementation:

- Work on one clearly defined task at a time.
- Avoid unrelated modifications.
- Do not silently change existing architecture.
- Explain important implementation decisions.

## 4. Code Quality

- Handle errors explicitly.
- Validate external inputs.
- Never hardcode credentials or secrets.
- Use environment variables for configuration.
- Follow secure coding practices.
- Add comments only when they clarify non-obvious decisions.

## 5. Testing

- Write tests for important business logic.
- Include relevant edge cases.
- Run applicable tests after implementation.
- Never claim tests passed without actually running them.
- Explain failures rather than hiding or ignoring them.

## 6. Database Guidelines

- Review schema changes before applying them.
- Never execute destructive migrations without explicit approval.
- Consider indexes, constraints and query performance.
- Keep database access separate from business logic.

## 7. Documentation

- Update documentation when behavior or setup changes.
- Document important architectural decisions.
- Keep setup instructions reproducible.

## 8. Communication

For every task, communicate:

- What you understood.
- What you plan to change.
- Why the approach is appropriate.
- What was implemented.
- What tests were executed.
- Any remaining risks or limitations.

## 9. Developer Ownership

AI-generated code must be reviewed by the developer.

Never assume generated code is correct merely because it compiles or passes tests.

The developer retains responsibility for architecture, security,
correctness and final approval.