
# Enterprise AI Knowledge Assistant

An AI-powered knowledge assistant that allows users to upload documents,
retrieve relevant information and ask questions using a Large Language
Model (LLM).

The goal is to build a production-oriented application with grounded
answers, source citations and reliable document retrieval.

> Status: Initial project setup. Application development has not started.

## Project Goals

- Upload and manage knowledge documents.
- Extract and process document content.
- Split documents into meaningful chunks.
- Generate embeddings for semantic retrieval.
- Retrieve relevant information using vector and hybrid search.
- Generate answers grounded in retrieved content.
- Display source citations for generated answers.
- Support conversation history and multiple users.
- Evaluate retrieval quality and answer accuracy.

## Planned Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React, TypeScript |
| Backend API | Python, FastAPI |
| Database | PostgreSQL, pgvector |
| LLM Runtime | Ollama |
| Embedding Model | nomic-embed-text |
| Initial LLM | qwen2.5:7b |
| Version Control | Git, GitHub |

Technology choices may evolve as the project progresses.

## Engineering Approach

This project prioritizes understanding the underlying concepts before
introducing abstractions or frameworks.

Initial implementation will explore:

1. Document ingestion and text extraction.
2. Chunking strategies.
3. Embeddings and vector similarity.
4. Manual semantic retrieval.
5. Retrieval-Augmented Generation (RAG).
6. Hybrid retrieval and evaluation.
7. Production architecture and security.

## AI-Assisted Development

Claude Code and Codex will be used as development assistants.

The developer remains responsible for architecture, implementation
decisions, code review, security and verification.

See:

- `AGENTS.md` - Shared engineering guidelines.
- `CLAUDE.md` - Claude Code project instructions.
- `AI_ENGINEERING_LOG.md` - Record of AI-assisted engineering work.

## Project Status

Currently completed:

- [x] Git repository initialized.
- [x] Personal Git identity configured locally.
- [x] Initial branch configured as `main`.
- [x] Engineering instruction files created.
- [ ] Initial commit and GitHub push.
- [ ] Application architecture and implementation.

## License

License not yet selected.