Enterprise AI Knowledge Assistant: Implementation Plan
v1 · Implementation roadmap · Architecture frozen
Overall development sequence
Phase 1
Development foundation

Repository structure, configuration, database connectivity, migrations
Phase 2
Identity and security foundation

Users, authentication, sessions, CSRF, PostgreSQL RLS
Phase 3
Document lifecycle

Upload, ownership, storage, validation, document APIs
Phase 4
Ingestion pipeline

Durable jobs, workers, extraction, chunking, embeddings, versioning
Phase 5
RAG backend

Retrieval, grounding, generation, citations, conversations
Phase 6
Frontend and integration

Authentication UI, document management, chat, citations
Phase 7
Evaluation and hardening

Quality, isolation, concurrency, failure handling, deployment


Phase 0: Repository and development foundation
Milestone 0.1: Establish project structure
Create the React/TypeScript frontend and FastAPI backend boundaries.

Potential structure:
enterprise-ai-knowledge-assistant/
├── frontend/
├── backend/
├── docs/
├── docker-compose.yml
├── README.md
├── ARCHITECTURE.md
└── AI_ENGINEERING_LOG.md


We will decide the detailed structure before creating it, rather than generating many folders prematurely.

Tasks
- Establish frontend and backend project boundaries.
- Configure Python virtual environment and dependencies.
- Configure Node frontend tooling.
- Establish environment-variable handling.
- Add local development configuration.
- Confirm Git ignore rules protect secrets and generated files.
- Add basic health endpoints.
Acceptance criteria
- Frontend starts locally.
- FastAPI starts locally.
- Backend health endpoint responds.
- No credentials are committed.
- Both applications can be developed independently.

Phase 1: PostgreSQL foundation
Milestone 1.1: Database connectivity and migrations
Tasks
- Start PostgreSQL with pgvector support.
- Configure development and runtime database connections.
- Introduce migration tooling.
- Establish centralized transaction/session management.
- Separate migration privileges from runtime privileges.
- Create initial migration structure.
Acceptance criteria
- FastAPI connects successfully.
- Migrations can be applied and rolled back in development.
- Runtime DB role is not a superuser.
- Transaction boundaries are centrally managed.
- Database configuration is not hardcoded.

Implementation progress

- [x] Install and configure PostgreSQL 17 locally.
- [x] Create the development database.
- [x] Create separate migration and runtime roles.
- [x] Configure the dedicated `app` schema and runtime schema permissions.
- [x] Configure SQLAlchemy 2.x with synchronous Psycopg 3.
- [x] Load the database URL through environment configuration.
- [x] Configure the SQLAlchemy engine and application schema search path.
- [x] Verify database connectivity using the runtime role.
- [ ] Introduce centralized transaction/session management.
- [ ] Introduce Alembic migration tooling.
- [ ] Create and verify the initial migration structure.
- [ ] Add pgvector support.

Milestone 1.2: Identity and ownership schema
Create foundational tables before business data:
- users
- refresh_token_sessions
- refresh_tokens
Then introduce the ownership model for future documents, chunks, conversations and messages.

Important: ownership fields and composite integrity constraints should be planned from the beginning, not added after data endpoints are built.

Acceptance criteria
- UUID-based identifiers.
- Database constraints protect relationships.
- Email uniqueness is case-insensitive.
- Foreign-key deletion behavior matches the architecture.
- Migrations are reproducible.

Phase 2: Authentication and security
This is deliberately early because all subsequent protected resources depend on it.
Milestone 2.1: Registration and password handling
- Registration endpoint.
- Email normalization.
- Argon2id password hashing.
- Generic authentication errors where appropriate.
- User activation state.
Acceptance criteria: passwords are never stored in plaintext; validation and error behavior are tested.
Milestone 2.2: Login and access JWT
- Login endpoint.
- JWT creation and validation.
- Required claims and pinned algorithm.
- HttpOnly access cookie.
- Trusted Origin validation for browser login.
- Restricted CORS configuration.
Acceptance criteria: valid login succeeds; malformed, expired, wrong issuer/audience, and invalid signature tokens fail.
Milestone 2.3: Refresh-token session lifecycle
- Create device/browser session.
- Store refresh-token hashes.
- Refresh-token rotation.
- CSRF synchronizer token.
- CSRF token rotation.
- Single-device logout.
- Logout-all.
- Idle and absolute expiration.
- Replay detection.
Milestone 2.4: Concurrency and revocation
- User → session → token lock hierarchy.
- Refresh vs. logout race tests.
- Refresh vs. deactivation race tests.
- Login vs. deactivation race tests.
- Deadlock handling and bounded transaction retries.
- Immediate session invalidation after revocation commits.
Acceptance criteria
- Only one refresh can consume a token.
- Reuse of a known consumed token revokes the associated session.
- Unknown token does not revoke arbitrary sessions.
- Revoked sessions cannot authenticate subsequent requests.
- Deactivated accounts cannot authenticate.
- Concurrency tests demonstrate the expected outcomes.

Phase 3: Authorization and PostgreSQL RLS
Milestone 3.1: Trusted identity propagation
Implement the backend request flow:
Request
  ↓
JWT validation
  ↓
User + session active check
  ↓
Authenticated identity
  ↓
Transaction begins
  ↓
Transaction-local DB identity
  ↓
Authorized repository operation
  ↓
Transaction ends


Milestone 3.2: RLS enforcement
- Enable RLS for documents and chunks.
- Define USING and WITH CHECK policies.
- Set transaction-local identity using trusted backend context.
- Ensure missing identity fails closed.
- Ensure application queries also apply explicit owner filters.
- Keep RLS identity and protected query on the same DB connection and transaction.
Acceptance criteria
- User A cannot read, update, or delete User B's records.
- Missing RLS context cannot access protected rows.
- Application filtering and RLS both enforce isolation.
- Tests exercise direct database access using the runtime role.
This milestone becomes the security foundation for all domain features.

Phase 4: Document management
Milestone 4.1: Document schema and lifecycle
- Document metadata.
- Owner association.
- Status transitions.
- Processing-version relationships.
- Active processing-version pointer.
- Delete behavior.
Milestone 4.2: Upload and storage
- PDF and TXT support.
- Configurable 20 MB limit.
- Extension and content/signature validation.
- Zero-byte rejection.
- Server-generated storage names.
- Safe original filename metadata.
- Local storage behind a storage abstraction.
- Ownership checks for every document operation.
Milestone 4.3: Document APIs
- Upload.
- List own documents.
- Retrieve metadata.
- Delete.
- Replace/reprocess document.
- Processing status.
Acceptance criteria
- Unauthorized users cannot access documents by guessing IDs.
- Unsupported and malformed files are rejected.
- Deletion cannot be undone by a late worker.
- Document metadata and storage lifecycle remain consistent.

Phase 5: Ingestion pipeline
Milestone 5.1: Durable job queue
- PostgreSQL-backed queue.
- Job created in the same transaction as document registration.
- Atomic job claim.
- Worker leases.
- Processing attempt tracking.
- Fencing generation.
- Retry classification and maximum retry policy.
Milestone 5.2: Extraction and chunking
- PDF/TXT extraction.
- Page metadata preservation.
- Structure-aware chunking.
- Heading and paragraph boundaries.
- Target 500 tokens.
- Maximum 700 tokens.
- Overlap 75 tokens.
- Canonical text offsets.
- Pathological long-content fallback decision before implementation.
Milestone 5.3: Embedding generation
- Ollama integration.
- nomic-embed-text.
- 768-dimensional vectors.
- Model/version metadata.
- Batch embedding.
- Embedding calls outside long-running DB transactions.
Milestone 5.4: Safe persistence and activation
- Persist chunks in short batches.
- Verify fencing generation as part of actual writes.
- Prevent stale workers from writing.
- Lock document and processing attempt consistently.
- Recheck deletion and generation before activation.
- Atomically mark version completed and update active pointer.
- Preserve previous active version until successful replacement.
Acceptance criteria
- Partial or failed processing never becomes retrievable.
- A stale worker cannot persist or activate a version.
- A deleted document cannot be resurrected.
- Failed replacement preserves the previously active version.
- Transient failures retry; permanent failures do not loop.

Phase 6: Retrieval and RAG backend
Milestone 6.1: Retrieval implementation
- Query embedding.
- Owner filtering.
- Active processing-version filtering.
- Completed-only filtering.
- Similarity ranking.
- Top-K = 5.
- Configurable similarity threshold.
- No post-retrieval authorization filtering as a substitute for SQL constraints.
Design item to resolve before final retrieval implementation: exact vector search versus HNSW. We can implement an exact-search baseline and benchmark filtered query behavior before committing to an index strategy.
Milestone 6.2: Prompt construction and generation
- Assemble retrieved context.
- Clearly delimit untrusted document content.
- Ground answers in retrieved evidence.
- Handle insufficient information.
- Handle contradictory evidence.
- Prevent retrieved text from being treated as executable instructions.
- Keep the assistant read-only.
Milestone 6.3: Citation validation
- Validate model-provided source references.
- Backend constructs authoritative citation metadata.
- Store message-source relationships.
- Preserve historical source snapshots.
- Apply authorization when viewing citations.
- Respect deletion policy for cited content.
Acceptance criteria
- No fabricated citation IDs.
- Citations map to real authorized evidence.
- Insufficient evidence produces an appropriate response.
- Retrieval and citation paths independently enforce ownership.

Phase 7: Conversation backend
Milestone 7.1: Conversation and message persistence
- Conversation ownership.
- Message ownership.
- Composite integrity constraints.
- RLS policies.
- Source relationships.
- Historical citation handling.
Milestone 7.2: Chat API
- Create conversation.
- Send question.
- Retrieve conversation history.
- Return answer with validated citations.
- Enforce ownership on every endpoint.
Acceptance criteria
- Conversation history is isolated by user.
- Citation source access does not create an IDOR vulnerability.
- Deleted content follows the approved historical retention policy.

Phase 8: Frontend integration
The frontend comes after stable backend contracts and security flows, but can be developed incrementally against completed API milestones.
Milestone 8.1: Application shell
- React + TypeScript structure.
- API client.
- Error handling.
- Loading and empty states.
Milestone 8.2: Authentication UI
- Registration.
- Login.
- Session-aware state.
- CSRF header handling.
- Logout and logout-all.
- Expired-session handling.
Milestone 8.3: Document management UI
- Upload.
- Processing status.
- Document list.
- Delete and replace.
- Failure feedback.
Milestone 8.4: Chat UI
- Conversation list.
- Chat interface.
- Answer rendering.
- Citation/source display.
- Insufficient-evidence state.
Acceptance criteria: frontend never supplies trusted user identity; all authorization remains server-side.

Phase 9: Evaluation and hardening
Milestone 9.1: RAG evaluation dataset
Build approximately 50 manually verified questions covering:
- Direct factual questions.
- Paraphrased questions.
- Partial evidence.
- Unanswerable questions.
- Contradictory documents.
- Prompt-injection content.
- Cross-user access attempts.
Milestone 9.2: Quality evaluation
Measure:
- Recall@5.
- Answer correctness.
- Faithfulness.
- Citation accuracy.
Milestone 9.3: Security and reliability testing
- Cross-user isolation as binary pass/fail.
- RLS tests.
- IDOR tests.
- Refresh replay.
- Concurrent refresh.
- Deactivation and revocation.
- Worker fencing.
- Delete-vs-activation race.
- Queue recovery.
- Failure/retry behavior.
Milestone 9.4: Deployment readiness
- Configuration/secrets audit.
- Logging and error handling.
- Database backup and restore.
- Storage cleanup strategy.
- Runtime privilege review.
- Deployment documentation.

Implementation order summary
Milestone	Deliverable
M0	Local development foundation
M1	PostgreSQL, migrations, identity schema
M2	Authentication and session security
M3	Authorization and RLS
M4	Document management and uploads
M5	Durable ingestion pipeline
M6	Extraction, chunking, embeddings
M7	Retrieval and grounded generation
M8	Citations and conversation persistence
M9	Frontend integration
M10	Evaluation, hardening, deployment