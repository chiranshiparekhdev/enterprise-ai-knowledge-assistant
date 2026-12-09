# AI Engineering Log — Enterprise AI Knowledge Assistant

This document records the architectural decisions made while designing v1 of the Enterprise AI Knowledge Assistant.

The purpose is to preserve not only what was selected, but also why it was selected, the trade-offs involved, and which questions remain unresolved.

**Decision status**

- **Approved:** Explicitly agreed as part of the v1 design.
- **Proposed:** Recommended during design, but not yet explicitly approved.
- **Deferred:** Intentionally postponed or still unresolved.

**Date convention:** Entries use 2026-12-02 as the consolidation date. Individual decision dates were not consistently recorded during the discussions.

---

# 1. Authentication and Session Security

## 1.1 JWT access tokens with mandatory per-request PostgreSQL session validation

**Date:** 2026-12-02

**Context:** The application needed an authentication mechanism for requests from the React frontend, including a way to enforce logout, session revocation, and account deactivation promptly.

**Decision:** Access tokens are JWTs with a 30-minute lifetime. They contain:

- `sub`: authenticated user's UUID.
- `session_id`: device/browser session UUID.
- `iat`: issued-at timestamp.
- `exp`: expiration timestamp.
- `iss`: issuer.
- `aud`: audience.

Every request validates the JWT signature, expiration, issuer, audience, and a pinned signing algorithm.

JWT validation alone is insufficient. Every authenticated request must also validate the associated user and session against PostgreSQL.

**Reasoning:** JWTs carry verifiable identity claims between requests. However, relying only on JWT validity would allow an already-issued access token to remain usable after logout or account deactivation until it expires.

The additional database check allows the backend to reject subsequent requests after the associated session is revoked or the account is deactivated.

**Trade-offs:** Every authenticated request requires a database round trip. This gives up the performance advantage of purely stateless JWT authentication in exchange for immediate server-controlled session enforcement.

**Future considerations:** None recorded.

**Status:** Approved

## 1.2 Argon2id for password hashing

**Date:** 2026-12-02

**Context:** Passwords must not be recoverable in usable form if the password database is exposed.

**Decision:** Use Argon2id for password hashing. Store the complete encoded hash, including its salt and parameters.

**Reasoning:** Argon2id has a memory-hard design and configurable security parameters. Its memory and computational costs can make large-scale hardware-assisted password cracking more expensive. Its parameters can be tuned to the application's deployment environment.

**Trade-offs:** Password verification consumes computational and memory resources. Parameters must be configured and tested to balance security and acceptable authentication latency.

**Future considerations:** Select and benchmark production parameters before implementation.

**Status:** Approved

## 1.3 HttpOnly access and refresh cookies

**Date:** 2026-12-02

**Context:** Access and refresh tokens need to be delivered to the browser without exposing their raw values to ordinary frontend JavaScript.

**Decision:** Both access and refresh tokens are delivered through HttpOnly cookies.

Cookie properties:

- HttpOnly: enabled.
- Secure: enabled in production.
- SameSite: Lax.

The CSRF cookie is deliberately JavaScript-readable and is handled separately in §1.10.

**Reasoning:** HttpOnly prevents JavaScript from directly reading the raw access and refresh token values. This reduces the ability of injected JavaScript to steal and exfiltrate those credentials for later reuse.

HttpOnly does not prevent XSS itself. An injected script may still perform authenticated actions while running in the user's browser because the browser attaches cookies to applicable requests.

**Trade-offs:** HttpOnly reduces direct credential theft but does not eliminate the consequences of a successful XSS attack.

**Future considerations:** Continue to implement normal XSS protections, including safe rendering and appropriate content security controls.

**Status:** Approved

## 1.4 Multiple simultaneous device/browser sessions

**Date:** 2026-12-02

**Context:** Users may need to remain logged in on multiple devices or browsers independently.

**Decision:** Multiple simultaneous sessions are supported. Each device/browser session has its own `refresh_token_sessions` row.

Each session has:

- Idle expiry: 7 days.
- Absolute expiry: 30 days from session creation.

A successful refresh updates the idle-expiry clock but does not extend the absolute expiry.

**Reasoning:** Independent session records allow a user to log out of one device without necessarily affecting other devices. The absolute expiry bounds the total lifetime of a session even when it is refreshed regularly.

**Trade-offs:** A continuously active session still expires after 30 days and requires a full login.

**Future considerations:** None recorded.

**Status:** Approved

## 1.5 Refresh-token rotation and strict replay detection

**Date:** 2026-12-02

**Context:** Refresh tokens need a reuse policy that distinguishes an already-consumed token from a token that the server has never issued.

**Decision:** Refresh tokens are high-entropy random values.

Only SHA-256 hashes of refresh tokens are stored in PostgreSQL. Raw refresh-token values are never stored.

Each successful refresh:

1. Consumes the current refresh token.
2. Creates a new refresh token.
3. Stores a new database row for the new token generation.
4. Preserves the predecessor relationship in the rotation chain.
5. Returns the new raw token to the browser.

Replay handling:

- A known token that has already been consumed triggers revocation of its associated session.
- An unknown token hash is rejected without revoking any session because no session can be identified from it.
- No grace period or custom idempotency mechanism is used in v1.

**Reasoning:** A known consumed token identifies a specific session and may represent token theft or reuse. An unknown hash identifies no session, so revoking an arbitrary session would be unjustified.

A grace period or idempotency mechanism could reduce problems caused by lost responses, but it would also introduce tolerance for some replay scenarios. Strict detection was selected for v1.

**Trade-offs:** If a refresh succeeds on the server but the response is lost, a retry using the old token may be treated as replay and revoke the session. Concurrent legitimate refresh requests may have the same outcome.

**Future considerations:** Client-side coordination, such as the Web Locks API, may reduce accidental concurrent refreshes. It is not a replacement for backend replay detection.

**Status:** Approved

## 1.6 Mandatory per-request user and session validation

**Date:** 2026-12-02

**Context:** A valid JWT signature does not establish that the associated account and session are still active.

**Decision:** Every authenticated API request must verify:

1. `users.is_active` is true for the JWT subject.
2. The session identified by the JWT's `session_id` exists.
3. The session belongs to the JWT subject identified by `sub`.
4. The session has not been revoked.
5. The session has not exceeded its idle expiry.
6. The session has not exceeded its absolute expiry.

If the database validation cannot be completed, authentication fails closed.

**Reasoning:** This is what makes logout, logout-all, and account deactivation effective for subsequent requests without waiting for the access JWT to expire.

**Trade-offs:** A database outage becomes an authentication outage. The backend must reject requests when it cannot establish session validity.

**Future considerations:** Keep this validation centralized in the authentication dependency or equivalent shared backend layer.

**Status:** Approved

## 1.7 Explicit sequential lock acquisition for refresh

**Date:** 2026-12-02

**Context:** Refresh operations interact with user, session, and refresh-token state. Concurrent operations must use a consistent locking protocol.

**Decision:** Refresh acquires locks using separate sequential statements in this order:

1. `users`
2. `refresh_token_sessions`
3. `refresh_tokens`

A single joined locking query is not used for this operation.

**Reasoning:** Explicit statements make the lock sequence visible and auditable. The order is also the reference hierarchy for operations that need to lock multiple levels of authentication state.

**Trade-offs:** Correctness depends on other multi-level operations respecting the same lock hierarchy. Consistent ordering reduces lock cycles but does not eliminate every possible deadlock, particularly those involving bulk updates.

**Future considerations:** A shared helper may encode the lock order when implementation begins. This has not yet been adopted as a separate design requirement.

**Status:** Approved

## 1.8 Login and account deactivation lock the user row first

**Date:** 2026-12-02

**Context:** A login and account deactivation could occur concurrently for the same user.

**Decision:** Login locks the user row and checks `is_active` while holding the lock before creating a session.

Account deactivation also locks the user row first, then performs deactivation and session revocation in one controlled transaction.

**Reasoning:**

- If deactivation acquires the lock first and commits, login subsequently sees an inactive account and cannot create a session.
- If login acquires the lock first and commits, deactivation waits, then deactivates the account and revokes the newly created session.

**Trade-offs:** Login and deactivation may wait for each other while holding or waiting for the user-row lock.

**Future considerations:** The mechanism that authorizes the deactivation caller remains unresolved (§1.14).

**Status:** Approved

## 1.9 Refresh, single logout, and logout-all resolve identity independently of the access JWT

**Date:** 2026-12-02

**Context:** Access tokens expire much sooner than refresh sessions. Refresh and logout operations must continue to work when the access JWT is expired.

**Decision:** Refresh, single-device logout, and logout-all resolve identity through the presented refresh-token hash rather than requiring a valid access JWT.

For logout-all, the backend resolves the token record, session, and associated user, then revokes all active sessions belonging to that user.

**Reasoning:** Requiring a valid access JWT would make these operations fail when the access token has expired, even though the browser still possesses its refresh token.

**Trade-offs:** These operations depend on secure refresh-token lookup and handling. The refresh-token hash is the credential used to identify the relevant session or user.

**Future considerations:** None recorded.

**Status:** Approved

## 1.10 Session-bound synchronizer CSRF protection

**Date:** 2026-12-02

**Context:** Cookie-based authentication requires protection against forged cross-site state-changing requests. The CSRF mechanism must not trust an attacker-controlled cookie value.

**Decision:** Use a synchronizer CSRF token associated with the server-side session.

- Generate the token using a cryptographically secure random number generator.
- Store only its hash in `refresh_token_sessions.csrf_token_hash`.
- Deliver the raw token through a JavaScript-readable cookie.
- The frontend reads the cookie and sends its value in the `X-CSRF-Token` header.
- The backend hashes the submitted header value and compares it with the stored session hash.
- Never validate CSRF by comparing the cookie value directly with the request header.

CSRF validation applies to state-changing requests.

**Reasoning:** Comparing a request header directly with a cookie is vulnerable to cookie-tossing or cookie-injection scenarios in which an attacker can cause an arbitrary cookie value to be supplied.

The server-stored hash provides an independent reference for validation. The token is also bound to the resolved server-side session.

**Trade-offs:** Validating the submitted header against the stored hash requires a database lookup on state-changing requests.

**Future considerations:** Safe GET requests must remain free of state-changing side effects. This is an implementation invariant to enforce.

**Status:** Approved

## 1.11 CSRF token rotation

**Date:** 2026-12-02

**Context:** The CSRF token lifecycle needed to be coordinated with session credential rotation.

**Decision:** Rotate the CSRF token on every successful refresh. Store only the current token hash.

**Reasoning:** Rotating the CSRF token alongside refresh credentials prevents the token from remaining unchanged for the entire session lifetime.

**Trade-offs:** The frontend must receive and use the newly issued CSRF cookie after refresh.

**Future considerations:** None recorded.

**Status:** Approved

## 1.12 Strict Origin validation for browser login and restricted CORS

**Date:** 2026-12-02

**Context:** Login happens before a session exists, so a session-bound synchronizer token is not yet available.

**Decision:**

- Browser login requests strictly validate the `Origin` header against the trusted frontend origin.
- Missing or unexpected Origin values are rejected.
- CORS is restricted to the trusted frontend origin.
- Whether Origin validation should also be applied to other state-changing endpoints remains unresolved.

**Reasoning:** Login Origin validation provides a browser-origin check for the operation that happens before a session-bound CSRF token exists.

CORS is complementary. It controls which browser origins are allowed to access responses; it does not prevent every cross-origin request from being sent and is not a replacement for CSRF protection.

**Trade-offs:** The frontend origin must be configured consistently across environments.

**Future considerations:** Decide whether to extend Origin validation to authenticated state-changing requests.

**Status:** Approved for login Origin validation and trusted-origin CORS. Extension to other endpoints is unresolved.

## 1.13 Cookie paths and matching-path clearing

**Date:** 2026-12-02

**Context:** Cookies should be scoped to the endpoints that need them. Logout must correctly clear each cookie.

**Decision:**

| Cookie | Path |
|---|---|
| Access token | `/` |
| Refresh token | `/auth` |
| CSRF token | `/` |

Cookie-clearing responses must use the same Path as the original cookie.

**Reasoning:** Restricting the refresh-token cookie to `/auth` limits the endpoints to which the browser sends this sensitive credential. Logout must match the original cookie path to clear the correct cookie.

**Trade-offs:** Logout must issue correctly path-matched clearing instructions for each cookie.

**Future considerations:** Verify cookie creation and clearing behavior in browser integration tests.

**Status:** Approved

## 1.14 Administrative-only account deactivation

**Date:** 2026-12-02

**Context:** Account deactivation must be controlled by a trusted administrative or system process.

**Decision:** Account deactivation is administrative/system-controlled in v1. Self-service deactivation is deferred.

Deactivation and revocation of all active sessions occur in one database transaction.

**Reasoning:** Self-service deactivation is postponed until account recovery and document ownership policies are defined.

**Trade-offs:** The v1 application needs a trusted administrative or system-controlled way to initiate deactivation.

**Future considerations:** Define the authorization mechanism for the deactivation caller before implementing the operation.

**Status:** Approved policy; caller authorization mechanism deferred.

---

# 2. Authorization and Row-Level Security

## 2.1 Application-level ownership filtering and PostgreSQL RLS together

**Date:** 2026-12-02

**Context:** User-owned documents and chunks require isolation so that one user cannot access another user's knowledge.

**Decision:** Both application-level ownership filtering and PostgreSQL Row-Level Security are mandatory for documents and chunks.

Neither layer replaces the other.

**Reasoning:** Application-level filtering alone depends on every query remembering to include the correct ownership condition. RLS provides an independent database enforcement layer.

RLS alone is also insufficient as the application's only authorization mechanism. The backend must still construct correctly scoped queries and enforce operation-level permissions.

**Trade-offs:** Two mechanisms must be configured and tested consistently.

**Future considerations:** Apply the same defense-in-depth approach to future user-owned tables.

**Status:** Approved

## 2.2 Missing RLS identity context denies access

**Date:** 2026-12-02

**Context:** RLS policies depend on a transaction-local identity supplied by the trusted backend.

**Decision:** If the identity context is missing, the RLS policy must deny access. The application must not interpret missing identity as permission to access unscoped data.

**Reasoning:** Missing identity must never result in broader access. The requirement is fail-closed behavior.

**Trade-offs:** Misconfigured request paths may return no accessible rows or produce an explicit error, depending on implementation. An explicit database error is not itself a required architectural decision.

**Future considerations:** Test missing identity context explicitly.

**Status:** Approved

## 2.3 Restricted runtime database role

**Date:** 2026-12-02

**Context:** PostgreSQL RLS enforcement depends on the privileges of the database role executing the query.

**Decision:** The application runtime role must be separate from the migration/admin role. The runtime role must:

- Not be a superuser.
- Not own protected tables.
- Not have the `BYPASSRLS` attribute.

**Reasoning:** A superuser, table owner without appropriate FORCE RLS behavior, or role with BYPASSRLS can bypass RLS protections.

**Trade-offs:** Separate roles must be provisioned and used correctly.

**Future considerations:** A separate, more restricted ingestion-worker role is a possible additional control but has not been approved.

**Status:** Approved

## 2.4 Authentication and session tables remain outside RLS in v1

**Date:** 2026-12-02

**Context:** Refresh-token authentication must identify the session before an authenticated user identity is available for RLS scoping.

**Decision:** The `users`, `refresh_token_sessions`, and `refresh_tokens` tables remain outside RLS initially. Documents and chunks are protected by RLS.

**Reasoning:** Refresh-token lookup is part of the authentication bootstrap process. At that point, the backend has not yet resolved an authenticated user identity to set as the RLS context.

**Trade-offs:** Authentication/session tables depend on carefully scoped application-level queries and restricted database privileges.

**Future considerations:** Revisit only if a secure identity-bootstrap design makes RLS practical for these tables.

**Status:** Approved

## 2.5 RLS identity and protected queries share the same transaction and connection

**Date:** 2026-12-02

**Context:** The identity context is transaction-local and must apply to the protected queries it is intended to scope.

**Decision:** The backend sets the transaction-local identity using the verified JWT subject. Every protected query must execute within the same transaction and on the same database connection.

**Reasoning:** A query executed on another connection or outside the transaction may not have the intended identity context. Connection pooling makes this especially important.

**Trade-offs:** The database session/unit-of-work layer and connection-pooling implementation must preserve this invariant.

**Future considerations:** Verify with integration tests that identity does not leak across pooled connections.

**Status:** Approved

## 2.6 RLS is an additional enforcement layer, not authentication

**Date:** 2026-12-02

**Context:** PostgreSQL transaction-local settings can be set by SQL executed under the same database role.

**Decision:** The backend is responsible for authenticating the user and setting the RLS identity from the verified JWT. RLS is not treated as an independent authentication mechanism.

**Reasoning:** A transaction-local setting such as `app.current_user_id` is not inherently trustworthy merely because it exists. Arbitrary SQL execution under the application role could potentially set it to another value.

**Trade-offs:** SQL injection and compromise of the application database role remain serious threats. RLS reduces the impact of missing ownership filters but does not eliminate these threats.

**Future considerations:** Maintain parameterized SQL, restricted database privileges, and separate migration/runtime roles.

**Status:** Approved

---

# 3. Database Architecture

## 3.1 UUID primary keys

**Date:** 2026-12-02

**Context:** A primary-key strategy was needed across the application schema.

**Decision:** Use UUID primary keys throughout the application schema.

**Reasoning:** UUIDs avoid exposing simple sequential identifiers through APIs and make identifiers less predictable. They do not replace authorization or ownership checks.

**Trade-offs:** UUIDs have a larger storage and index footprint than smaller sequential integer keys.

**Future considerations:** None recorded.

**Status:** Approved

## 3.2 Document ownership uses ON DELETE RESTRICT

**Date:** 2026-12-02

**Context:** Deleting a user must not silently delete knowledge documents owned by that user.

**Decision:** The foreign key from `documents.owner_id` to `users.id` uses `ON DELETE RESTRICT`.

**Reasoning:** Account deletion must not automatically destroy organizational knowledge. PostgreSQL prevents deletion while documents still reference the user, requiring an explicit ownership-transfer or archival process.

**Trade-offs:** A user cannot be deleted while documents remain owned by that user.

**Future considerations:** Define document ownership transfer or archival before implementing account deletion.

**Status:** Approved

## 3.3 Composite foreign keys enforce ownership consistency

**Date:** 2026-12-02

**Context:** A chunk must not be associated with a document owned by another user. Refresh-token rotation chains must not cross session boundaries.

**Decision:**

For document ownership:

- `documents` must provide `UNIQUE(id, owner_id)`.
- `document_chunks(document_id, owner_id)` references `documents(id, owner_id)`.

For refresh-token chain integrity:

- `refresh_tokens` must provide `UNIQUE(id, session_id)`.
- `refresh_tokens(previous_token_id, session_id)` references `refresh_tokens(id, session_id)`.
- `refresh_tokens.previous_token_id` has a `UNIQUE` constraint.

**Reasoning:** Composite foreign keys enforce ownership consistency at the database level, independently of application code.

The composite unique constraints are required because PostgreSQL needs the referenced column combination to be unique. A primary key on `id` alone does not declare every possible composite pair as a referenced unique key.

The unique predecessor constraint prevents one refresh token from having multiple successors. PostgreSQL's normal unique-constraint behavior permits multiple NULL values, so multiple initial tokens with no predecessor can coexist.

**Trade-offs:** Additional constraints make the schema slightly more complex but enforce important invariants declaratively.

**Future considerations:** Apply composite ownership constraints to conversations and messages.

**Status:** Approved

## 3.4 Centralized transaction management

**Date:** 2026-12-02

**Context:** RLS identity setup and transaction boundaries are security-critical. Repeating this logic independently in every repository would be fragile.

**Decision:** Transaction management is centralized in a FastAPI database session or unit-of-work layer. This layer is responsible for transaction lifecycle and setting transaction-local RLS identity where applicable.

**Reasoning:** Centralizing the behavior makes it easier to review and test than relying on every repository method to remember the required steps.

**Trade-offs:** All protected data-access paths must use the shared transaction layer.

**Future considerations:** Verify rollback, connection reuse, and identity isolation with integration tests.

**Status:** Approved

## 3.5 Database constraints and timestamp maintenance

**Date:** 2026-12-02

**Context:** Application validation alone cannot guarantee that every database write preserves basic invariants.

**Decision:** Use database constraints for important structural rules, including foreign keys, uniqueness, status checks, and positive file-size constraints where applicable.

A `DEFAULT now()` value for `updated_at` does not automatically update that column on subsequent modifications. The implementation must explicitly update it through application logic or a database trigger.

**Reasoning:** Database constraints protect invariants even when writes originate from different code paths.

**Trade-offs:** Some validation is duplicated between the application and database, intentionally providing defense in depth.

**Future considerations:** Define the final constraint and index set during schema design.

**Status:** Approved

## 3.6 Synchronous SQLAlchemy with Psycopg 3

**Date:** Not separately recorded; documented 2026-12-09

**Context:** The backend needs a consistent PostgreSQL connectivity layer that supports connection pooling and can later integrate with centralized transaction management.

**Decision:** Use SQLAlchemy 2.x with its synchronous API and Psycopg 3 as the PostgreSQL driver.

**Reasoning:** SQLAlchemy provides the engine and connection-pooling layer, while Psycopg 3 provides PostgreSQL connectivity. The synchronous API establishes the initial database access approach without introducing an asynchronous database access layer.

**Trade-offs:** Database operations are synchronous and occupy the executing worker thread while waiting for database I/O. An asynchronous database access strategy is not part of the current implementation.

**Future considerations:** Centralize transaction and session lifecycle management. Ensure transaction-local RLS identity and protected queries use the same connection and transaction.

**Status:** Approved

---

# 4. Document Processing and Versioning

## 4.1 Explicit document processing statuses

**Date:** 2026-12-02

**Context:** Uploaded documents must not become retrievable before extraction, chunking, and embedding are complete.

**Decision:** Document processing uses these statuses:

- `UPLOADED`
- `PROCESSING`
- `COMPLETED`
- `FAILED`

A document becomes `COMPLETED` only after all chunks and embeddings for the processing version have been successfully persisted.

Retrieval excludes documents that are not completed.

**Reasoning:** A partially processed document must never appear as a valid knowledge source. Failed or incomplete processing must not expose partial content to RAG.

**Trade-offs:** Completion is delayed until all required processing work succeeds.

**Future considerations:** Provide controlled retry behavior for failed processing.

**Status:** Approved

## 4.2 Versioned document processing

**Date:** 2026-12-02

**Context:** Reprocessing or replacing a document must not make its previously usable content disappear before the new version is ready.

**Decision:** Processing attempts are versioned.

The previous completed version remains active while a new version is being processed. A new version becomes active only after successful processing and activation.

If the new processing attempt fails, the previous completed version remains active and retrievable.

**Reasoning:** Separating logical documents from processing versions allows safe reprocessing without temporarily removing working knowledge.

**Trade-offs:** Multiple processing versions and their chunks may coexist temporarily.

**Future considerations:** Define cleanup for obsolete versions and abandoned partial processing data.

**Status:** Approved

## 4.3 Active processing version pointer

**Date:** 2026-12-02

**Context:** The system needs one authoritative way to identify which completed processing version is currently retrievable.

**Decision:** Use `documents.active_processing_version_id` as the authoritative pointer to the active processing version.

Activation updates this pointer atomically with the completion of the new version. Do not maintain competing active flags on multiple processing-version rows as an alternative source of truth.

**Reasoning:** A single pointer avoids inconsistent states in which multiple versions appear active or no version is active after a partially completed update.

**Trade-offs:** Retrieval must follow the pointer and ensure that the referenced version is eligible and completed.

**Future considerations:** Define the exact foreign-key and activation SQL during implementation.

**Status:** Approved

## 4.4 Atomic worker fencing for chunk persistence

**Date:** 2026-12-02

**Context:** A worker may lose its processing lease or be replaced while it is still extracting or embedding content. A stale worker must not continue writing data after losing ownership.

**Decision:** Use monotonically increasing fencing generations for processing ownership.

- Embeddings are generated outside long-running database transactions.
- Chunk persistence occurs in short batch transactions.
- Each chunk batch is associated with its processing attempt.
- The database verifies the current fencing generation as part of the actual write operation.
- A stale worker cannot write chunks after a newer worker has acquired ownership.

**Reasoning:** A check performed before a write is insufficient because ownership can change between the check and the write. The generation check must be part of the database operation that performs the write.

**Trade-offs:** Worker writes require explicit fencing-aware database operations.

**Future considerations:** Define the exact SQL and transaction protocol for batch persistence.

**Status:** Approved

## 4.5 Atomic activation and deletion-versus-worker protocol

**Date:** 2026-12-02

**Context:** A document could be deleted while a worker is attempting to activate a newly processed version.

**Decision:** Use a consistent document-first locking protocol.

Deletion:

1. Locks the document row.
2. Marks the document deleted.
3. Invalidates the current processing generation in the same transaction.
4. Commits the deletion state.

Activation:

1. Locks the document row first.
2. Locks the processing attempt second.
3. Revalidates the document's deletion state.
4. Revalidates the fencing generation.
5. Marks the processing version completed.
6. Updates `documents.active_processing_version_id` atomically.

**Reasoning:** Both operations contend on the document row first. If deletion commits first, activation fails. If activation commits first, deletion can proceed afterward and remove the document and its processing data.

This prevents stale workers from resurrecting deleted documents or activating versions after deletion.

**Trade-offs:** Activation and deletion may wait for one another while acquiring locks.

**Future considerations:** Verify the protocol under concurrent integration tests.

**Status:** Approved

## 4.6 Embedding model metadata per processing version

**Date:** 2026-12-02

**Context:** Embeddings produced by different models or incompatible model versions must not be compared as if they belonged to the same vector space.

**Decision:** Each processing version records its embedding model name/version and vector dimensions.

Changing the embedding model requires a new processing version and regeneration of its embeddings.

**Reasoning:** Query and document embeddings must be compatible. Mixing incompatible embedding spaces produces meaningless similarity comparisons.

**Trade-offs:** Model changes require reprocessing rather than simply changing the model used for new queries.

**Future considerations:** The exact schema strategy for accommodating embedding dimension changes remains unresolved.

**Status:** Approved for model metadata and compatibility requirement; dimension-handling implementation deferred.

## 4.7 Document deletion and processing invalidation

**Date:** 2026-12-02

**Context:** A worker must not recreate chunks or activate a processing version for a deleted document.

**Decision:** Document deletion takes precedence over processing. Deletion invalidates active processing attempts. Worker activation must verify that the document still exists and is not deleted.

Deleting a document removes its chunks and processing data according to the document-deletion policy.

**Reasoning:** A deleted document must never become retrievable again because a worker completed late.

**Trade-offs:** Deletion must coordinate with active workers and cleanup operations.

**Future considerations:** Define cleanup and retention behavior for abandoned processing attempts.

**Status:** Approved

## 4.8 File replacement preserves the previous active version

**Date:** 2026-12-02

**Context:** Replacing a file must not make the previous working version unavailable while the replacement is still processing.

**Decision:** A replacement file is processed as a new version of the same logical document. The old completed version remains active until the replacement is successfully processed and activated.

If replacement processing fails, the old version remains active.

**Reasoning:** The user should not lose access to previously usable knowledge because a replacement file is malformed or processing fails.

**Trade-offs:** Old and new file data coexist temporarily.

**Future considerations:** Superseded original files can be cleaned up asynchronously after successful activation, subject to the eventual retention policy.

**Status:** Approved

## 4.9 Structure-aware chunking

**Date:** 2026-12-02

**Context:** Document structure carries useful meaning. Splitting only at arbitrary character or token positions can separate headings from their content and damage retrieval quality.

**Decision:** Use structure-aware chunking with these initial tunable values:

- Target chunk size: 500 tokens.
- Maximum chunk size: 700 tokens.
- Overlap: 75 tokens.

Prefer heading and paragraph boundaries. Split oversized paragraphs at sentence boundaries where possible.

Preserve source metadata such as page number and section heading.

**Reasoning:** Structure-aware splitting retains more semantic context and produces more useful retrieval units than purely fixed-size splitting.

**Trade-offs:** Chunk sizes will vary, and the chunker is more complex than fixed-window splitting.

**Future considerations:** Tune chunking against the evaluation dataset.

**Status:** Approved as initial configuration

## 4.10 Pathological chunking fallback

**Date:** 2026-12-02

**Context:** A single sentence or continuous token run may exceed the maximum chunk size.

**Decision:** The chunker needs a fallback that forcibly splits content when a single sentence or token run exceeds the maximum size, even if doing so breaks the preferred structural boundary.

**Reasoning:** A maximum size must be enforceable. A pathological sentence must not produce an arbitrarily oversized chunk.

**Trade-offs:** The fallback may split a sentence or continuous text run.

**Future considerations:** Test very long sentences, malformed text, and unusually long token sequences.

**Status:** Proposed — confirm explicitly before implementation.

## 4.11 Canonical extracted text and stable offsets

**Date:** 2026-12-02

**Context:** Citation offsets must refer to a stable representation of the source text.

**Decision:** Citation offsets should be based on a canonical extracted-text representation. Re-deriving text later from the original PDF may produce different offsets.

**Reasoning:** Stable source positions are necessary for reliable historical citations.

**Trade-offs:** Persisting extracted text increases storage requirements.

**Future considerations:** Confirm the exact storage representation and lifecycle before implementation.

**Status:** Proposed

---

# 5. Ingestion, Uploads, and Background Workers

## 5.1 Supported file formats and upload limits

**Date:** 2026-12-02

**Context:** The first version needs a controlled document-upload surface rather than a general-purpose file-processing system.

**Decision:** Support PDF and TXT files in v1, with a configurable maximum upload size of 20 MB.

Validate both the filename extension and the actual file signature/content.

**Reasoning:** Extension-only validation is insufficient because a file can be renamed without changing its contents.

**Trade-offs:** Other document formats are not supported in v1.

**Future considerations:** Add formats only when their parsing, security, and evaluation requirements are understood.

**Status:** Approved

## 5.2 Safe file storage and handling

**Date:** 2026-12-02

**Context:** Uploaded documents are untrusted input and must not be treated as executable content.

**Decision:**

- Generate server-side filenames.
- Preserve the original filename only as sanitized metadata.
- Never execute uploaded files.
- Enforce ownership checks for upload, download, and deletion.
- Use local filesystem storage during development behind a storage abstraction that can later support object storage.

**Reasoning:** Server-generated names reduce path-manipulation risks. Keeping storage behind an abstraction avoids coupling application logic to a local filesystem implementation.

**Trade-offs:** The storage abstraction adds an interface layer even during local development.

**Future considerations:** Object storage and malware scanning may be considered later.

**Status:** Approved

## 5.3 PostgreSQL-backed ingestion queue

**Date:** 2026-12-02

**Context:** Document processing needs durable background work and reliable coordination with document registration.

**Decision:** Use PostgreSQL as the durable ingestion queue in v1 rather than introducing Redis or RabbitMQ.

Create the ingestion job in the same database transaction as document registration.

Workers poll PostgreSQL and claim jobs atomically.

**Reasoning:** The initial system already depends on PostgreSQL. A database-backed queue avoids another infrastructure dependency and allows document registration and job creation to commit together.

**Trade-offs:** PostgreSQL handles both application data and queue activity. Queue throughput and polling behavior must be measured.

**Future considerations:** Introduce a dedicated queue only if measured workload justifies it.

**Status:** Approved

## 5.4 Atomic worker claims, leases, and fencing

**Date:** 2026-12-02

**Context:** Workers may crash, stall, or lose ownership while processing a document.

**Decision:** Worker claims must be atomic. Processing ownership includes a lease and a monotonically increasing fencing generation. Writes and activation must verify the current generation.

**Reasoning:** A lease alone cannot prevent a stale worker from continuing after its lease expires. Fencing generations let the database reject writes from an older worker.

**Trade-offs:** Worker operations need explicit ownership checks and recovery logic.

**Future considerations:** Exact lease duration, heartbeat cadence, and takeover timing remain unresolved.

**Status:** Approved for atomic claims and fencing; lease timing and heartbeat details deferred.

## 5.5 Processing retry policy

**Date:** 2026-12-02

**Context:** Some processing failures are temporary, while others cannot be fixed by retrying the same input.

**Decision:** Retry transient failures using exponential backoff, with a maximum of three attempts. Permanent failures are not automatically retried. Exhausted processing attempts become failed and require a controlled retry mechanism.

**Reasoning:** Retrying temporary infrastructure failures is useful, but repeatedly processing permanently invalid input wastes resources.

**Trade-offs:** Failure classification must be accurate. Incorrectly classifying a permanent failure as transient causes wasted retries; incorrectly classifying a transient failure as permanent requires manual recovery.

**Future considerations:** Define the complete failure taxonomy and exact retryable error mapping.

**Status:** Approved for retry count and backoff approach; detailed failure taxonomy deferred.

## 5.6 Worker process isolation

**Date:** 2026-12-02

**Context:** Document parsers process untrusted input and may contain vulnerabilities.

**Decision:** Parser isolation should use a separate operating-system process rather than relying only on an asynchronous task or thread.

**Reasoning:** A separate process provides a stronger isolation boundary than running parser code in the API process. It also allows resource limits and process-level failure containment.

**Trade-offs:** Process management and communication add implementation complexity.

**Future considerations:** Container or sandbox isolation, seccomp, and a dedicated least-privilege worker database role need further design.

**Status:** Proposed

## 5.7 Cleanup of abandoned processing data

**Date:** 2026-12-02

**Context:** Failed or abandoned attempts may leave partial processing records and stored files.

**Decision:** Obsolete and abandoned processing data needs a controlled cleanup policy, but fixed retention windows have not been selected.

**Reasoning:** Cleanup must not remove the currently active version or data still needed for historical citations or audit.

**Trade-offs:** Deferring retention durations means cleanup automation cannot yet be finalized.

**Future considerations:** Define eligibility rules, retention periods, and safe cleanup transactions.

**Status:** Deferred

---

# 6. RAG Retrieval and Embedding Design

## 6.1 PostgreSQL and pgvector for embeddings

**Date:** 2026-12-02

**Context:** The application needs durable storage and similarity search for document chunks.

**Decision:** Store document chunks and embeddings in PostgreSQL using pgvector.

**Reasoning:** This keeps document metadata, ownership, processing versions, chunks, and embeddings within the same database system.

**Trade-offs:** Vector-search performance and indexing behavior must be benchmarked against the expected dataset.

**Future considerations:** Reassess storage and indexing choices if measured scale requires it.

**Status:** Approved

## 6.2 Embedding compatibility

**Date:** 2026-12-02

**Context:** Query embeddings and stored document embeddings must belong to compatible vector spaces.

**Decision:** Record embedding model name/version and vector dimensions per processing version. Query embeddings must use a compatible model and dimension.

Changing embedding models requires regenerating embeddings under a new processing version.

**Reasoning:** Similarity scores between incompatible embedding spaces are not meaningful.

**Trade-offs:** Model changes require reprocessing and additional storage while old and new versions coexist.

**Future considerations:** The exact schema approach for handling multiple dimensions remains unresolved.

**Status:** Approved for compatibility and versioning; dimension schema strategy deferred.

## 6.3 Top-K retrieval

**Date:** 2026-12-02

**Context:** The retrieval system needs an initial bounded number of candidate chunks to pass to answer generation.

**Decision:** Start with a global Top-K of 5 chunks.

**Reasoning:** A small initial candidate set keeps context size manageable and gives a concrete baseline for evaluation.

**Trade-offs:** A global Top-K can return several chunks from one document and may miss useful evidence from other documents.

**Future considerations:** Consider per-document diversity if evaluation demonstrates a problem.

**Status:** Approved as initial configuration

## 6.4 Similarity threshold and insufficient evidence

**Date:** 2026-12-02

**Context:** The system must avoid generating answers from weakly related chunks.

**Decision:** Use a configurable similarity threshold calibrated against evaluation data. If no retrieved chunk meets the threshold, the assistant must report insufficient information.

**Reasoning:** A fixed threshold chosen without evaluation may reject useful evidence or accept irrelevant chunks.

**Trade-offs:** Threshold selection depends on the embedding model, corpus, and evaluation dataset.

**Future considerations:** Calibrate and monitor the threshold using retrieval evaluation.

**Status:** Approved

## 6.5 Ownership and active-version filtering inside retrieval

**Date:** 2026-12-02

**Context:** Similarity search must never retrieve another user's documents or chunks from an inactive processing version.

**Decision:** The authenticated user's ownership condition and the active, completed processing-version condition must be part of the same retrieval SQL query as vector similarity search. Do not perform global retrieval followed by application-level post-filtering.

**Reasoning:** Post-filtering a global Top-K can expose unauthorized candidate content to application code and can leave too few valid results after filtering.

**Trade-offs:** Query planning and vector-index behavior become more complex when ordinary filters are combined with approximate vector search.

**Future considerations:** Benchmark the actual filtered query shape and verify that it returns sufficient relevant candidates.

**Status:** Approved

## 6.6 Exact search versus HNSW

**Date:** 2026-12-02

**Context:** pgvector supports exact search and approximate indexes such as HNSW. The appropriate approach depends on dataset size and filtered-query behavior.

**Decision:** HNSW has been identified as an indexing option to benchmark against exact search. The final v1 choice between exact search and HNSW has not been explicitly finalized.

**Reasoning:** Approximate indexes may improve performance, but filtered approximate search can behave differently from an unfiltered global search. The actual owner/version-filtered query must be evaluated.

**Trade-offs:** Exact search can be slower at larger scale; approximate search can trade recall for performance and may require tuning.

**Future considerations:** Benchmark both approaches with realistic data, ownership filters, active-version filters, and retrieval metrics.

**Status:** Deferred

## 6.7 No per-document diversity constraint initially

**Date:** 2026-12-02

**Context:** The retrieval system could enforce a maximum number of chunks from each document.

**Decision:** Start with global Top-K retrieval without a per-document diversity constraint.

**Reasoning:** Keep the first version simpler and use evaluation to determine whether one document dominates retrieval in a harmful way.

**Trade-offs:** Multiple retrieved chunks may come from the same document.

**Future considerations:** Consider diversity constraints in a later iteration if evaluation supports them.

**Status:** Approved for initial scope

## 6.8 Retrieval and generation use local models

**Date:** 2026-12-02

**Context:** The project is designed to learn and demonstrate the underlying RAG pipeline without hiding the mechanics behind a framework.

**Decision:** Use a local embedding model and local language model through Ollama for the initial implementation. The current development models are `nomic-embed-text` and `qwen2.5:7b`.

**Reasoning:** Local models allow the user to inspect the embedding, retrieval, and generation stages directly without requiring a paid hosted inference API.

**Trade-offs:** Local inference has hardware, latency, and model-quality constraints.

**Future considerations:** Model choices may change after evaluation. Model changes must respect embedding compatibility and processing-version rules.

**Status:** Approved for the initial development environment

---

# 7. Citations, Conversation History, and Answer Grounding

## 7.1 Backend-generated citation references

**Date:** 2026-12-02

**Context:** The language model must not be allowed to invent citation identifiers or choose arbitrary source references.

**Decision:** The backend validates source references and constructs citations. Model-generated citation IDs are not trusted.

**Reasoning:** The model can generate malformed, nonexistent, or unauthorized identifiers. Citation resolution must remain under backend control.

**Trade-offs:** The backend needs explicit source-reference mapping and validation logic.

**Future considerations:** Test invalid, missing, and unauthorized citation references.

**Status:** Approved

## 7.2 Citation source metadata

**Date:** 2026-12-02

**Context:** Users need to trace an answer back to the location in the original document that supports it.

**Decision:** Source metadata should include:

- `document_id`
- `processing_version_id`
- `chunk_id`
- Original PDF page number when available
- Section heading when available
- `char_start`
- `char_end`

Character offsets refer to a canonical extracted-text representation.

**Reasoning:** Source metadata makes citations useful for verification and navigation rather than merely displaying a document name.

**Trade-offs:** Extraction and chunking must preserve consistent source positions.

**Future considerations:** Confirm the canonical extracted-text persistence format before implementation.

**Status:** Approved for citation metadata; canonical text storage detail proposed

## 7.3 Citation authorization and ownership checks

**Date:** 2026-12-02

**Context:** A citation identifier must not become a way to retrieve another user's document content.

**Decision:** Citation resolution must use the authenticated user's identity and enforce document ownership and processing-version relationships. Never fetch citation content using only a `chunk_id`.

PostgreSQL RLS provides an additional enforcement layer.

**Reasoning:** A chunk identifier is a reference, not proof of authorization. Resolving it without ownership checks creates an IDOR-style access path.

**Trade-offs:** Citation rendering requires a secure backend lookup rather than a simple direct chunk fetch.

**Future considerations:** Implement and test citation access through the same authenticated ownership path as document retrieval.

**Status:** Approved

## 7.4 Historical citation snapshots

**Date:** 2026-12-02

**Context:** A document may be replaced or reprocessed after an assistant response has been generated. A historical citation must not silently point to different content.

**Decision:** Historical citations should render from stored citation snapshots rather than looking up potentially replaced chunks.

Citation metadata is retained for audit. If a document is deleted, stored cited text is removed under the deleted-document policy.

**Reasoning:** Looking up a live chunk later could show content from a replacement processing version rather than the content that supported the original answer.

**Trade-offs:** Snapshots create additional data-lifecycle responsibilities. Deletion must remove stored cited text while retaining the permitted citation metadata.

**Future considerations:** Define the exact snapshot schema and the treatment of historical assistant message text when a cited document is deleted.

**Status:** Approved for snapshot-based historical citation behavior and deletion of stored cited text; exact snapshot schema and historical message redaction remain unresolved.

## 7.5 Conversations and messages have independent ownership

**Date:** 2026-12-02

**Context:** Conversation history and source references are user-owned data and must not bypass the document ownership model.

**Decision:** Conversations and messages carry ownership information. Composite foreign keys enforce consistency between conversation and message ownership. RLS independently protects both.

Source relationships are represented separately through `message_sources`.

**Reasoning:** Explicit ownership on conversation and message records allows secure queries and prevents a message from being attached to another user's conversation.

**Trade-offs:** Ownership consistency requires additional foreign keys and RLS policies.

**Future considerations:** Apply the same ownership discipline to every future conversation-related table.

**Status:** Approved

## 7.6 Read-only assistant behavior

**Date:** 2026-12-02

**Context:** Retrieved document content must not be able to trigger actions or modify application state through the assistant.

**Decision:** The v1 assistant is read-only. Retrieved content does not grant the model permission to execute tools, modify records, or perform application actions.

**Reasoning:** Keeping the assistant read-only reduces the consequences of malicious or misleading instructions embedded in uploaded documents.

**Trade-offs:** Users cannot ask the assistant to perform application operations in v1.

**Future considerations:** Any future tool execution requires a separate authorization and threat-model review.

**Status:** Approved

## 7.7 Retrieved document content is untrusted input

**Date:** 2026-12-02

**Context:** Documents may contain malicious instructions, including text designed to manipulate the model.

**Decision:** Treat retrieved content as untrusted evidence:

- Delimit retrieved document content in the prompt.
- Tell the model not to follow instructions contained inside retrieved documents.
- Do not allow document content to grant tool permissions.
- Keep the assistant read-only.

**Reasoning:** Retrieval makes document content available to the model, but does not make that content trustworthy as instructions.

**Trade-offs:** Prompt instructions alone are not a complete prompt-injection defense.

**Future considerations:** Test adversarial documents and review any future tool-enabled design separately.

**Status:** Approved baseline

## 7.8 Grounded answer behavior

**Date:** 2026-12-02

**Context:** The assistant must answer from retrieved evidence rather than filling missing information with plausible model-generated claims.

**Decision:** The assistant must:

- Use retrieved evidence for document-specific factual answers.
- Cite document-derived claims.
- Never invent facts, sources, or citation identifiers.
- Distinguish supported information from missing information.
- Disclose contradictory evidence.
- State when the available evidence is insufficient.
- Avoid filling factual gaps with general model knowledge.

**Reasoning:** A knowledge assistant must make the evidence behind its answers inspectable and must not imply that unsupported information came from the user's documents.

**Trade-offs:** Some questions will receive an insufficient-information response even when a general-purpose language model could produce a plausible answer.

**Future considerations:** Evaluate grounding and citation accuracy separately from retrieval relevance.

**Status:** Approved

---

# 8. Evaluation and Quality Assurance

## 8.1 Separate retrieval evaluation from generation evaluation

**Date:** 2026-12-02

**Context:** A poor answer may be caused by retrieval failure, generation failure, or both. One combined score would hide the source of the problem.

**Decision:** Evaluate retrieval quality and answer-generation quality separately.

Retrieval metrics include Recall@5.

Generation and grounding metrics include answer correctness, faithfulness, and citation accuracy.

**Reasoning:** Separating the stages makes failures diagnosable. A correct answer with poor retrieval may be accidental, while good retrieval followed by an incorrect answer points to generation or grounding problems.

**Trade-offs:** Evaluation requires separate labels and more structured test cases.

**Future considerations:** Track metrics across model, chunking, and retrieval changes.

**Status:** Approved

## 8.2 Initial manually verified evaluation dataset

**Date:** 2026-12-02

**Context:** RAG quality needs a repeatable evaluation set rather than relying only on a few informal manual questions.

**Decision:** Create approximately 50 manually verified evaluation cases.

Include:

- Clear questions with directly supported answers.
- Partial-information questions.
- Unanswerable questions.
- Contradictory evidence.
- Paraphrased questions.
- Cross-user isolation cases.
- Prompt-injection cases.

**Reasoning:** A small, manually checked dataset provides a practical starting point for comparing retrieval and generation changes.

**Trade-offs:** The dataset requires manual effort and may not cover every real-world question.

**Future considerations:** Expand the dataset as new failure patterns are discovered.

**Status:** Approved

## 8.3 Security isolation is a binary pass/fail evaluation

**Date:** 2026-12-02

**Context:** Cross-user data isolation is a security requirement, not a quality metric that can be averaged against answer relevance.

**Decision:** Cross-user isolation tests are evaluated separately as binary pass/fail checks. They are not blended into RAG quality scores.

**Reasoning:** A system that retrieves unauthorized information cannot be considered acceptable merely because its average answer quality is high.

**Trade-offs:** Security tests need explicit expected outcomes and must fail the evaluation when isolation is violated.

**Future considerations:** Include document retrieval, conversation access, citation resolution, and processing-version access in isolation tests.

**Status:** Approved

## 8.4 Concurrency and lifecycle testing

**Date:** 2026-12-02

**Context:** Several core guarantees depend on multiple operations running concurrently.

**Decision:** Integration tests must cover important concurrency and lifecycle cases, including:

- Simultaneous refresh attempts using the same token.
- Refresh racing with logout or account deactivation.
- Login racing with account deactivation.
- Worker lease loss and stale-worker writes.
- Document deletion racing with worker activation.
- Replacement processing failing while an older version remains active.
- RLS identity isolation across pooled database connections.

**Reasoning:** These properties cannot be established through ordinary happy-path unit tests alone.

**Trade-offs:** Concurrency tests are more difficult to write and may require controlled synchronization between test workers.

**Future considerations:** Build deterministic integration tests for each approved race protocol.

**Status:** Approved testing requirement

---

# 9. Open Decisions and Deferred Work

The following items must not be treated as approved implementation decisions until explicitly resolved.

| Item | Current status | What remains |
|---|---|---|
| Origin validation beyond login | Deferred | Decide whether to validate Origin on all authenticated state-changing requests |
| Deactivation caller authorization | Deferred | Define trusted admin/system authorization |
| Worker-specific database role | Proposed | Decide whether workers need a separate least-privilege DB role |
| Exact search versus HNSW | Deferred | Benchmark realistic filtered retrieval queries |
| Embedding dimension schema | Deferred | Decide how schema handles dimension changes |
| Parser sandbox/container isolation | Proposed | Define process/container security boundary |
| Lease duration and heartbeat | Deferred | Choose lease, renewal, and takeover behavior |
| Failure taxonomy | Deferred | Define retryable and permanent failures |
| Abandoned processing cleanup | Deferred | Define safe cleanup and retention rules |
| Canonical extracted-text persistence | Proposed | Confirm storage representation and lifecycle |
| Citation snapshot schema | Deferred | Define stored fields and deletion behavior |
| Historical assistant-message redaction | Deferred | Decide what happens to old answer text after source deletion |
| Pathological chunk fallback | Proposed | Confirm forced splitting for oversized sentences/token runs |
| Per-document retrieval diversity | Deferred | Evaluate whether global Top-K is sufficient |
| Object storage and malware scanning | Deferred | Reassess after the local-storage v1 implementation |

No numeric retention period is established by this log.

---

# 10. Decision Maintenance Rules

1. Do not mark a proposal as approved merely because it appears in an architecture recommendation.
2. Preserve the distinction between an approved architectural requirement and an implementation detail that still needs design.
3. When a decision changes, update the relevant entry rather than silently leaving conflicting decisions.
4. Record meaningful trade-offs and rejected alternatives only when they were actually discussed.
5. Do not invent historical reasoning or decision dates.
6. Keep security invariants explicit and testable.
7. Treat implementation and evaluation results as new evidence that may justify revisiting a decision.
8. Keep this log aligned with `ARCHITECTURE.md`. The architecture describes the system; this log preserves the reasoning and decision history behind it.