# NTU Events — Agent Instructions

## 1. Objective

Improve the existing NTU Events system for the NTU Database Management (115-1) final project.

Priority: database correctness, relational modeling, normalization, data integrity, transactions, concurrency control, indexing, SQL analytics, NoSQL integration, and reproducibility. UI/UX is secondary.

Extend the existing implementation. Do not rebuild the project or introduce unnecessary complexity.

## 2. Execution Protocol

For every task:

1. Read this file and its progress section.
2. Inspect Git status, existing schema, migrations, relevant code and tests.
3. Identify gaps between existing implementation and the assigned phase.
4. Reuse working functionality; implement only necessary changes.
5. Run relevant tests and verify acceptance criteria.
6. Update the progress section in this file.
7. Stop after the assigned phase. Do not automatically start another phase.

Rules:

- Preserve existing architecture, technology stack, naming conventions and working features unless changes are necessary.
- Inspect relevant files only; avoid loading unrelated code or documentation.
- Do not duplicate existing implementations or create unnecessary tables.
- Prefer minimal, maintainable changes over large refactors.
- Implement database changes through migrations.
- Preserve existing data and other developers' changes.
- No destructive migrations, database resets, force pushes, destructive Git commands, remote pushes or merges without explicit authorization.
- Enforce permissions and business rules on the backend, not only the frontend.
- Use database constraints and transactions where appropriate.
- Implement necessary concurrency protection during feature development; do not defer correctness until the testing phase.
- Never fabricate test results, performance metrics or completion status.
- Do not commit credentials or secrets.
- Avoid unrelated features and documentation.
- If requirements conflict with existing implementation, prefer minimal compatible changes and record the decision. Ask before making irreversible or major architectural changes.

## 3. Course Requirements

Source: DB115-1_project.pdf.

Required or explicitly expected:

- Client-server architecture; frontend/backend separation via API.
- One frontend application supporting different user permissions.
- At least two frontend instances connected to the same backend for synchronization and concurrency demonstration.
- General users and business operators.
- Normally at least 10 meaningful relational tables.
- At least 1 relational table with over 10,000 records; 1–2 naturally large tables.
- Relational DB for transactional data; NoSQL DB for behavioral data.
- At least 1 NoSQL analytical workload.
- Real or realistically generated data.
- ERD, relational schema diagram, data dictionary.
- Normalization analysis and design trade-offs.
- Explicit ON DELETE / ON UPDATE actions for all FKs.
- Appropriate hard-delete / soft-delete policies.
- Transaction management and concurrency control.
- At least 5 core operational SQL/NoSQL functions.
- At least 5 meaningful analytical functions, including at least 1 involving NoSQL.
- Multi-table queries and advanced SQL.
- Actual indexing and SQL optimization experiments.
- Source code, database backups, README and reproducible installation.
- Final report ≤20 A4 pages; demo video approximately 10–15 minutes.

Analysts and technical system administrators do not require dedicated frontend interfaces.

Teacher feedback:

1. Popularity ranking claims to use recent unique views, but the original design lacks corresponding view records.
2. Fully define referential triggers/actions.

Recommended targets, not mandatory thresholds:

- 12–14 meaningful relational tables.
- 1–2 NoSQL collections.
- 3–4 transaction/concurrency cases.
- 2–3 performance experiments.

## 4. Roles and Authorization

Display names:

- User: 一般使用者
- Member: 組織成員
- Manager: 組織負責人
- Operator: 平台營運者

Existing internal role codes may be retained.

Platform role and organization role must be separate. Organization membership is an M:N relationship between users and organizations.

A user may be Manager in organization A and Member in organization B simultaneously.

Manager includes Member privileges; do not create duplicate membership records.

Permissions:

- User: browse, register, favorite, create personal events, apply to create/join organizations.
- Member: User privileges, organization-exclusive registration, apply for promotion, leave organization.
- Manager: Member privileges, manage own organization and its events, review join/promotion requests, resign, request organization closure.
- Operator: review organization creation/closure, manage platform business operations. No student registration or membership applications.

Organization permissions are scoped to the relevant organization. Event creator is an event-level relationship, not a global role.

## 5. Organization Requirements

### 5.1 Creation

User submits organization creation request to Operator.

Fields: proposed name, type, description, applicant position, qualification explanation, contact email, verification URL or supporting explanation.

No existing organization selection.

States: pending, approved, rejected, withdrawn.

Approval must atomically:

- Create organization.
- Create applicant's active Manager membership.
- Mark request approved and record reviewer/time.

Reject duplicate approvals and conflicting organization creation. Check normalized organization names for potential duplicates.

### 5.2 Join and Promotion

User applies to an existing organization; reviewed by its active Managers, not Operator.

Allow:

- Join as Member.
- Join directly as Manager with qualification explanation.
- Existing Member applies for Manager promotion.

Join/promotion may share one application table.

Rules:

- At most one pending membership application per user/organization.
- No duplicate active membership.
- No self-review or cross-organization review.
- Only pending applications may be approved/rejected/withdrawn.
- Rejection requires reason.
- Approval atomically updates application and membership.
- Concurrent reviews: first successful review wins.
- Manager approval never grants Operator privileges.

### 5.3 Membership and Resignation

One current membership per user/organization.

Role: member / manager.

Status: active / left; removed if already supported.

Manager may resign to Member or leave organization.

Active organizations must retain at least one effective Manager. Effective = active membership + manager role + active account.

Block voluntary resignation, departure or account deactivation that would remove the final effective Manager.

Concurrent departures must not bypass this rule.

Management transfer uses existing promotion approval; no separate invitation or transfer workflow required.

Preserve membership records when users leave. Reactivate existing membership upon rejoining.

Membership change history is recommended if no equivalent history exists. Record role/status changes, actor and timestamp.

If forced account suspension is already supported, do not block legitimate platform moderation. Disable affected organization management and handle recovery manually.

### 5.4 Organization Closure

Manager submits closure request to Operator.

States: pending, approved, rejected, withdrawn.

Organization lifecycle: active, closing, closed.

Rules:

- At most one pending closure request per organization.
- While closing: no new event publication or membership approval; existing events may be managed/cancelled.
- Reject closure approval if published, uncancelled, unfinished events exist.
- Rejection/withdrawal restores active state.
- Approval atomically closes organization and terminates pending membership requests.
- Closed organizations grant no effective organization permissions.
- Preserve organizations, events, registrations, memberships and application history.
- No cascading deletion of business history.

No mandatory invitation system, supplementary-document workflow, voting, advanced recovery, suspension/reinstatement workflow or full audit system.

## 6. Events and Registration

### 6.1 Ownership

Support personal and organization events.

Conceptually:

- created_by: user who created event.
- organization_id: nullable organization reference.

Only active Managers of an eligible organization can create organization events.

Organization events belong to the organization and remain manageable by its current Managers after the original creator leaves.

Do not convert organization events into personal events through FK deletion.

### 6.2 Event Rules

- Support public and organization-member-only registration.
- Member-only eligibility refers exclusively to the hosting organization.
- Active Members and Managers qualify.
- Pending applicants do not qualify.
- Original event creator cannot register for their own event.
- Personal events cannot require organization membership.
- Validate start/end time, registration period and capacity.
- No unauthorized creation, editing or cancellation.
- Capacity cannot be reduced below effective registration count.
- Published event ownership and eligibility must not be changed in ways that invalidate existing registrations.
- Preserve cancelled events and registrations.

Store explicit publication/cancellation status. Derive upcoming/ongoing/completed and registration availability from timestamps and relevant data where appropriate.

Reuse existing visibility rules if supported; no mandatory private-event expansion.

### 6.3 Registration Rules

Validate account, event state, registration period, organization eligibility, creator restriction, duplicates and capacity.

One current registration per user/event, enforced by PK or UNIQUE.

Cancellation updates status; re-registration revalidates all current requirements.

Leaving an organization does not automatically cancel previously successful registrations. Re-registration requires current eligibility.

Registration, cancellation, capacity changes and event cancellation must follow consistent transaction/locking rules.

Prevent concurrent overbooking.

Preserve registration history as required by existing business rules.

### 6.4 Favorites

One favorite per user/event. Hard delete is acceptable for removing favorites.

Attendance tracking is recommended; waitlisting is optional. Do not add either if core requirements remain incomplete.

## 7. Database Requirements

Inspect existing schema before proposing additions. Reuse equivalent tables.

Potential relational entities:

- users
- organizations
- organization_types
- organization_memberships
- organization_applications
- membership_applications
- organization_closure_requests
- membership_history
- events
- event_categories
- event_registrations
- event_favorites
- tags / event_tags (optional)

Names are conceptual; do not rename existing tables unnecessarily.

Ensure:

- Appropriate PK, FK, UNIQUE, NOT NULL, CHECK and DEFAULT.
- Membership, Registration and Favorite uniqueness.
- Unique pending applications where applicable.
- Valid role/status domains and temporal constraints.
- 3NF or justified normalization trade-offs.
- No redundant derived attributes unless justified.
- Explicit referential actions for every FK.
- RESTRICT/NO ACTION for historical business records where appropriate.
- CASCADE only for genuinely dependent/disposable data.
- Soft delete or status transitions for accounts, organizations, published events and business history.
- No blanket CASCADE or SET NULL policies.
- Constraints for declarative rules; transactions/functions/triggers for appropriate cross-row or cross-table rules.
- Parameterized queries.
- Indexes based on actual query patterns, not arbitrary columns.

Update ERD, schema and data dictionary to match actual implementation.

## 8. NoSQL and Popularity Ranking

Use existing NoSQL technology if suitable; otherwise select an appropriate behavioral-data DB.

Store event detail views:

- document/view ID
- event_id
- user_id
- viewed_at

Log authenticated user views. No unnecessary personal tracking data.

Ranking definition:

- Rolling previous 7 × 24 hours.
- One unique viewer per event per window.
- Rank by distinct user count, not total view count.
- Include only currently eligible, published, public, uncancelled, upcoming events.
- Exclude ineligible accounts and hosting organizations.
- Exclude event creator and active Managers of the hosting organization from popularity counts.
- Use deterministic tie-breaking or shared ranks.

Implement actual view writes and NoSQL aggregation.

Integrate results with relational event data. Do not truncate candidates before filtering if this produces incorrect top-N results.

Cross-database references are not actual FKs; enforce consistency through backend validation, stable identifiers and query-time filtering.

Test duplicate views, expired views, cancelled events and ineligible users/events.

## 9. Transaction and Concurrency Cases

Required project cases:

- T1: organization creation approval — atomic creation, first Manager and application update.
- T2: concurrent registration for final available seat — no overbooking.
- T3: concurrent review of same application — exactly one successful final decision.
- T4: final two Managers concurrently resign/leave — at least one effective Manager remains.

Also validate concurrent event cancellation, registration and capacity changes where applicable.

Use appropriate locking/isolation/conditional updates. Ensure all operations affecting the same invariant follow compatible concurrency rules.

Test with independent connections and overlapping transactions, not sequential API calls.

Record initial state, isolation level, operation sequence, actual results and final state.

Demonstrate at least one concurrency case through two frontend instances connected to the same backend.

## 10. Data Generation

Use legally accessible public organization/activity/category data where practical. Generate synthetic transaction and behavioral data.

Suggested volumes:

| Data | Target |
|---|---:|
| Users | 10k–30k |
| Organizations | 100–300 |
| Memberships | 10k–30k |
| Events | 5k–15k |
| Registrations | 100k–300k |
| Favorites | 30k–100k |
| NoSQL Views | 500k–2M |

Targets are adjustable. Course expectation: at least one relational table with over 10k records.

Use reproducible seed scripts and fixed random seed.

Maintain realistic FK relationships, timestamps, membership eligibility, capacities, lifecycle states and non-uniform activity popularity.

Distinguish real and synthetic data. Never use unauthorized student personal data.

Record data sources, generation rules and actual row counts.

Use a separate benchmark dataset if larger volumes are needed. Do not contaminate existing development data.

## 11. SQL and Analytics

P7 queries and reproducible execution are documented in [docs/p7-analysis.md](p7-analysis.md) and [p7_analysis.py](../tools/p7_analysis.py).

Provide executable, schema-compatible queries even if runtime implementation uses ORM.

At least 5 core operations:

- O1: event search/filter.
- O2: registration with eligibility/capacity validation.
- O3: organization creation approval.
- O4: membership join/promotion approval.
- O5: organization closure.

Equivalent important existing operations may substitute when justified.

At least 5 analytical workloads:

- A1: seven-day unique-view popularity ranking (NoSQL).
- A2: average capacity utilization and full-event rate by category.
- A3: organization activity performance, member participation rate and ranking.
- A4: monthly activity/registration trends, growth and moving averages.
- A5: membership application approval rate, review duration and overdue requests.

Use meaningful multi-table queries, aggregation, CTEs and window functions where appropriate.

Define analysis periods, denominators, eligible records, NULL handling and zero-data cases.

Avoid counting registrations as actual attendance unless attendance data exists.

Use consistent populations when calculating participation or conversion rates.

Analytical SQL/scripts and results are sufficient; frontend dashboards are optional.

## 12. Performance Evaluation

P8 experiments E1–E3 are reproducible with `python3 tools/p8_benchmark.py`. See [docs/p8-performance.md](p8-performance.md) for the first measurements and trade-offs. Re-run on the final P6 dataset before quoting delivery numbers.

Perform 2–3 reproducible experiments:

- E1: registration history lookup by user.
- E2: event search by category/time/status.
- E3: complex analytical query on large data.

Compare relevant index strategies and/or equivalent SQL formulations.

Use EXPLAIN ANALYZE and BUFFERS or DBMS equivalents.

Record:

- Actual dataset size and environment.
- Baseline query and execution plan.
- Index DDL or optimized SQL.
- Actual timings across repeated runs.
- Result equivalence.
- Execution-plan differences.
- Performance improvement or regression.
- Storage/write overhead and trade-offs.

Do not duplicate existing PK/UNIQUE indexes without justification.

Do not fabricate results or force positive speedups.

## 13. Development Phases

Execute only the assigned phase. Skip already satisfied requirements after verification.

### P0 — Audit

Inspect existing architecture, schema, migrations, features, permissions, NoSQL, data volume, queries, tests and course compliance.

Identify gaps, dependencies and risks. Record existing table count and relevant file paths.

Acceptance: actionable gap analysis and phase-specific implementation scope.

No major code changes.

### P1 — Schema and Integrity

Implement necessary schema changes, constraints, role separation, normalization fixes, FK actions and deletion policies.

Acceptance: safe migrations, valid schema, no broken existing features, documented referential actions.

### P2 — Organization

Implement missing organization creation, join, promotion, review, resignation, departure and closure flows according to Section 5.

Acceptance: correct permissions, atomic approvals, unique memberships/applications, last-Manager protection, preserved history.

### P3 — Events and Registration

Implement missing event ownership, management, eligibility, registration, cancellation, capacity and favorite rules according to Section 6.

Acceptance: no unauthorized access, duplicate registration, invalid registration or overbooking.

### P4 — NoSQL

Implement event view logging, seven-day distinct-view aggregation, ranking integration and NoSQL indexes.

Acceptance: actual view records, correct unique counts, correct time window, valid event filtering, reproducible aggregation.

### P5 — Concurrency Verification

Verify and strengthen transaction cases T1–T4 and related race conditions.

Acceptance: reproducible concurrent tests, rollback tests, valid final DB states and dual-frontend demonstration.

Transactions must already be implemented during P2/P3.

### P6 — Data Generation

Implement realistic seed scripts, data validation, row counts and benchmark datasets.

Acceptance: course data-volume expectation satisfied; realistic and reproducible data with valid relationships.

### P7 — Analytics

Implement O1–O5 and A1–A5 or justified equivalents.

Acceptance: at least 5 operational and 5 analytical workloads; at least 1 NoSQL analysis; correct, reproducible outputs.

### P8 — Optimization

Implement and evaluate indexes and SQL improvements.

Acceptance: 2–3 actual performance experiments with execution plans, measurements and trade-offs.

### P9 — Integration and Delivery

Regression tests, clean installation test, database backups, README, ERD, relational schema, data dictionary, normalization, SQL/NoSQL scripts, performance evidence and concurrency demo.

Acceptance: reproducible installation, complete course requirements, consistent implementation/documentation, no secrets.

Dependencies:

P0 → P1 → P2 → P3

P4 may run after event identifiers/API are stable.

P5 requires P2/P3.

P6 requires stable relational and NoSQL schemas.

P7/P8 require suitable data and relevant queries.

P9 requires all mandatory phases.

## 14. Scope Control

Mandatory: course requirements and core organization/event/registration/ranking functionality.

Recommended: membership history, attendance tracking, additional useful analytics.

Optional: waitlist, tags, search logs, dashboards.

Do not introduce chat, payment, AI recommendation, complex notifications, multiple hosting organizations, hierarchical permissions or enterprise audit workflows unless explicitly requested.

Prioritize data correctness, analytics, transaction safety and measured performance over additional website features.

## 15. Completion and Handoff Protocol

A phase is COMPLETED only after its acceptance criteria are verified.

Status: TODO / IN_PROGRESS / PARTIAL / BLOCKED / COMPLETED.

After each task:

- Update phase status and current progress below.
- Record only significant changes, migrations, relevant paths, actual tests, decisions, blockers and next actions.
- Include Git branch and baseline commit.
- Explicitly note uncommitted changes and unverified work.
- Keep progress concise; replace obsolete summaries instead of appending verbose logs.
- Preserve unresolved decisions and important compatibility constraints.
- Use Git history for detailed implementation history.
- Do not rewrite the requirements unless authorized.

Final response to user: phase status, changes, actual tests, remaining issues and next phase. No unnecessary explanations.

---

## 16. Current Progress (Agent-maintained)

### Post-P9 feature — NTU official event directory (2026-12-09)

- Feature complete on `feature/ntu-event-sync`, based on `develop` at `e4c150e`. The server synchronizes the public NTU activity directory at startup and every six hours while running.
- The homepage reads an atomic SQLite snapshot via `/api/official-events`. External registration stays on the source site. The rebuildable cache is separate from the course schema and backups.
- Verification on macOS: 115 tests passed. The new tests cover duplicate fetches, changed and removed entries, rollback, and the six-hour retry interval using a simulated clock wait. Live server and browser verification showed 23 official activities and their source links. Continuous operation over six real hours was not observed.

- Follow-up on the same branch from `0bc54e9`: the date-sorted campus card grid includes the official snapshot with source badges, name/date search, stable pagination, and official links. A matching published platform entry retains its detail link and favorite control. The existing directory and platform-only rankings remain available.
- Verified 116 tests, JavaScript syntax, and the live homepage. Across all pages, the 23 source URLs appeared once each in 157 cards, including one matching platform entry.

- Bulletin source completed on `feature/ntu-event-sync` from `2718f69`. The six-hour worker reads the campus bulletin's recent activities RSS and uses its BeginDate/EndDate fields. Each source refreshes its own rows transactionally. Cards group exact titles and date ranges and retain the source links.
- Live verification: 81 bulletin records and 23 registration records produced 100 official cards. All 104 source links were present across the paged catalog. Browser verification showed the bulletin attribution and original link. All 117 tests passed.

- Login dialog update on `feature/ntu-event-sync` from `5a44e3e`: removed demo credentials, role shortcuts and explanatory footer. Verified JavaScript syntax and switched from login to signup and back in the local browser.

### Email verification for new accounts (2026-12-10)

- Completed on `feature/ntu-event-sync` from `4bc578d`. New registrations require a six-digit code before the account and its User role are created in one transaction. Pending challenges live in the server process, expire, and are invalidated on restart. No schema migration is required.
- Gmail SMTP credentials are configured at startup. A successful resend replaces the prior code. Failed delivery issues no new challenge or session. Full regression suite: 120 passed. HTTP signup, email composition, verification and login passed with simulated SMTP. Real Gmail delivery awaits sender configuration.

### Admin account deletion for signup demos (2026-12-10)

- Account management now offers confirmed, irreversible removal of a login. The existing account row retains its ID for historical foreign keys, with a non-login placeholder in place of its email. Search omits deleted accounts and status changes cannot restore them. Favorites are removed in the same transaction.
- Re-registration creates a new user ID after a fresh six-digit code. Verification consumes outstanding and in-flight challenges for that email and retains the global delivery limit. Regression coverage includes stale sessions and codes, immediate re-registration, permissions and last-manager protection.

Current phase: P9 — technical integration verified; course submission PARTIAL

Branch: `feature/p9-integration-delivery` from `develop` at `715754d`.

Last updated: 2026-12-07 (Asia/Taipei)

### Phase Status

| Phase | Status |
|---|---|
| P0 Audit | COMPLETED (existing audit evidence; verified against baseline) |
| P1 Schema | COMPLETED |
| P2 Organization | COMPLETED (integrated; legacy endpoints retained) |
| P3 Events/Registration | COMPLETED (integrated) |
| P4 NoSQL | COMPLETED (integrated; DBM views, popularity ranking, date index) |
| P5 Concurrency | COMPLETED |
| P6 Data Generation | COMPLETED |
| P7 Analytics | COMPLETED (O1–O5 covered by service tests; A1–A5 rerun on Large) |
| P8 Optimization | COMPLETED (three result-equivalence and query-plan experiments rerun on Large) |
| P9 Integration | PARTIAL (technical checks passed; final course materials and submission unverified) |

### P9 verification and handoff

- Clean worktree, default startup and student login returned HTTP 200. Full suite: 112 executions passed in 47.620 s on Python 3.14.0 / SQLite 3.51.1. Existing unclosed-connection ResourceWarnings remain.
- Restored the distributed v1 backup in a new directory and started it at v7. Two independent browser logins registered for event 1: one 200 and one 409, both showed 1/1 after refresh. After cancellation and rebooking, user 1 was Cancelled and user 4 Confirmed. SQLite integrity OK, no foreign-key violations.
- Regenerated Large with seed 11507 and reference date 2026-12-06. A1–A5 returned 10/6/153/12/153 rows; A5 total (150) matched the same-period SQL count. E1–E3 results matched exactly; raw plans and timings in `docs/p9-benchmark.txt`. Schema documentation regenerated in memory matched the tracked file.
- README contains reproduction commands and links to ERD, data dictionary, normalization, workload definitions and demo. Final report, individual contributions/reflections, video and course submission have not been verified. Historical handoffs below describe their respective snapshots.

### P6 verification and handoff

- `generate_data.py` creates Small, Medium and Large in a new isolated directory. It uses schema v7, existing event and membership helpers, existing DBM records and the existing portable backup format. Validation in `p6_validation.py` checks SQLite integrity, business rules, as-of membership and every generated view before completion. Runtime entry points retain their normal defaults.
- All three presets generated and verified. Large has 15,000 users, 153 organizations, 6,000 events, 15,000 memberships, 93,767 favorites, 204,195 registrations and 500,000 views. SQL integrity is OK, FK and business violations are zero. Two Large runs matched both logical fingerprints and SQL distributions. See `docs/p6-results.json` and `docs/p6-data-generation.md`.
- Baseline 106/106 (81.607 s), P6 6/6 (4.231 s), regression 112/112 (89.935 s) including all 7 P5 cases. Small portable backup/restore and P4 ranking passed. Headless Chrome 158 on a Medium copy verified search, login, registration/cancellation, ranking and organization page; SQL confirmed cancellation.
- P7 and P8 reference: `python3 tools/generate_data.py --size large --seed 11507 --date 2026-12-06 --output p6-data/large`. Use Medium (`p6-data/medium`) for quick website/analytics iteration and copies of the fixed Large snapshot for measurements. Reference date is Taipei midnight. No P7/P8 queries or optimization changes. Large portable backup/restore and production deployment were outside the verified scope; Small portable round trip was tested.
- Uncommitted changes: generator, validator, optional seed/storage inputs in `db.py`, `analytics.py`, `memberships.py`, P6 tests and evidence, README, Git ignore rules and this progress record. Generated datasets remain local and ignored. No commit, push, merge or branch switch.

### P5 verification and handoff

- Existing P2/P3 transactions are retained. Each request has an independent SQLite connection. WAL permits snapshot reads, and `BEGIN IMMEDIATE` serializes writers before permission, capacity, application state and effective Manager checks. The connection context commits success and rolls back on exceptions. No runtime code or schema changes were required by the verified cases.
- `test_p5_concurrency.py` injects a late history-write failure for creation approval and checks rollback, successful retry and duplicate rejection. T2–T4 and three event-related races hold a real HTTP request before commit, probe the competing connection for a real write-lock conflict, then check both responses and final database rows.
- Baseline snapshot: 99 passed. P5 specialized: 7 passed. Full regression: 106 passed (82.626 s; Python 3.9.6, SQLite 3.51.0). Each P5 case uses a fresh temporary data directory. Two independent Chrome frontend sessions confirmed one last-seat winner, visible full feedback and successful handover after cancellation on one backend. SQL showed user 4 Cancelled and user 1 Confirmed. See `docs/p5-concurrency.md` and `docs/tests-p5-*.txt`.
- P6 handoff: relational schema v7 and existing DBM interfaces are the starting point. Generate reproducible data in separate datasets and validate relationships and row counts during P6. Production migration/deployment, peak throughput and write timeout behavior were outside this verification. No P6 work was started during P5.
- Uncommitted changes: P5 tests, test output, concurrency/demo documentation, README and this progress record. No commit, push, merge or branch switch.

### P1 historical record

The following P1 notes describe baseline `583091b` and the local P1 implementation as of 2026-12-03. The P2–P4 increments below supersede the older phase gaps.

#### Architecture and Relevant Paths

- Python standard library HTTP backend (`server.py`, `api.py`), native frontend (`static/`), SQLite WAL (`db.py`), DBM behavior store (`analytics.py`); unchanged.
- Schema v5: 19 relational tables, 34 FK constraints (35 FK columns). Canonical DDL: `schema.sql`, `integrity.sql`, `integrity_v5.sql`; versioned upgrade: `migrations.py`; membership/history helper: `memberships.py`.
- P0 evidence: `docs/project-audit.md`, `docs/database-reliability.md`, `docs/organization-workflow.md`, baseline tests. The incoming AGENTS progress was all TODO despite existing audit and P1 code; reconciled against actual baseline rather than reimplementing.

#### Existing Implementation and Gaps

- Baseline already implemented v4: separate platform and scoped organization roles, three new application tables, membership history and cancellation metadata, PK/FK/UNIQUE/CHECK/status domains, explicit FK actions and atomic upgrades. Existing legacy APIs, event registration/capacity, favorites, analytics and backups retained. Initial regression: 79 executions passed.
- Remaining P1 gaps found: core history could be hard-deleted by direct SQL; v4 startup validated columns only; generated schema reference failed on implicit PK targets and docs reflected older table counts.

#### Completed Changes

- `integrity_v5.sql`: five BEFORE DELETE guards protect accounts, organizations, events, registrations and legacy organization applications. `db.py` enables recursive triggers so REPLACE cannot bypass these guards through application connections. Dispensable associations (e.g. favorites) retain existing behavior.
- `migrations.py`: additive v4→v5 migration, supported legacy v1–v3→v5 path, required column/PK/FK metadata and named index/trigger definition validation for v4/v5, rollback on schema drift. No new table or API endpoint.
- `test_phase1.py`: added v4 additive migration preservation/idempotency, missing-guard rollback, and direct SQL history/REPLACE/favorite checks; existing constraint/migration tests retained.
- `schema_docs.py`: uses canonical DDL and resolves implicit FK target PK names; regenerated `docs/schema-reference.md` (ERD/data dictionary/DDL), `docs/referential-actions.md` (all 34 FK actions), updated `docs/database-design.md` (19-table normalization, exceptions), README upgrade/rollback instructions.

#### Database Migrations

- v1/v2/v3→v5: existing transactional rebuild and row-copy mechanism retained, including v4 tables and v5 guards. Existing rows kept; historical membership baseline created only on these older versions or fresh seed. Duplicate normalized names or unexpected legacy schema refuse migration, not silently rewrite data.
- v4→v5: only five additive DELETE triggers and user_version change inside a transaction; no table rebuild, reseed or duplicate baseline history. Required schema mismatch rolls back. v5 initialization is idempotent. Original `demo-backup.zip` unchanged (SHA-256 `a9ef0d29fa571d6d11498584378f509778ee05b196eee19de194ddbf2830e187`).
- No live user database upgraded here: upload had no live `data/`; all checks used disposable fixtures/restored copies. Back up both stores and verify on a copy before upgrading a real deployment.

#### Test Results

- Baseline `python3 -m unittest discover -v`: 79 executions, all passed.
- Final `python3 -m unittest discover -v`: 82 executions, all passed, 47.146 s, Python 3.13 / SQLite 3.46.1 environment; `docs/tests-p1-final.txt` records output (includes pre-existing unclosed-connection ResourceWarnings, not failures). Counts are unittest executions; inherited cases may repeat.
- Full suite includes legacy migration, constraints, HTTP/API, registration concurrency, backup/restore and new v5 regression. Supplemental real demo-backup restore: v1→v5, original 11 table counts unchanged; registrations 14,346→14,346; `integrity_check=ok`, `foreign_key_check=[]`, four baseline membership histories. Existing regression also compares legacy row values. Supplemental role check: same user Manager in organization 1, Member in organization 2, `is_admin=False`, then rolled back.
- Schema generation rerun yielded identical SHA-256; `git diff --check` passed. Manual dual-browser UI, production migration and live database not tested.

#### Design Decisions / Deviations

- Retain all 19 tables and existing identifiers/role names (Admin maps to Operator). Conditional unique indexes and snapshots/history redundancies documented; 3NF claims depend on stated functional dependencies, not inferred from sample rows.
- Preserve all events including Draft: current editor can return published events to Draft and there is no reliable ever-published flag. This is deliberately stricter than only retaining published events; UI does not offer hard delete. Favorites remain physically removable.
- Application SQLite connections enable FK and recursive triggers. External tools must enable both; DBA/schema tampering is outside this guarantee. Schema verification detects missing/changed named objects and key metadata, not every possible adversarial CHECK alteration. Equivalent but textually changed named definitions may require manual review.
- Keep legacy role assignments and workflow compatibility; P1 verifies data-model isolation, not complete new Operator permission/business rules. Do not retroactively fabricate legacy review or cancellation history.

#### Blockers / Known Issues and Next Actions

- No blocker for starting P2 on the tested copy. P2 must implement section 5 creation/join/promotion/review/resignation/departure/closure services, atomic approvals, last effective Manager protection, state transitions, Operator separation and legacy endpoint compatibility. Existing request API is not proof that these new requirements are satisfied. P3 owns full event lifecycle/eligibility/registration flow updates. Other phases not executed.
- Before a real migration, verify team branch has not diverged from snapshot `583091b`, back up and test restored copies. Remote state was not fetched; live database, real deployment and dual-browser demonstration are unverified. Address existing connection ResourceWarnings during appropriate regression work.

#### Uncommitted Changes

- Local branch `feature/p1-schema-integrity`; modified `AGENTS.md`, `README.md`, `db.py`, `migrations.py`, `schema_docs.py`, `test_phase1.py`, three database documentation files; new `integrity_v5.sql` and `docs/tests-p1-final.txt`. No commit, push or merge. Stop after P1.

### P2 increment — Applications (Sections 5.1–5.2)

- Status: implemented creation, joining, promotion, review and applicant withdrawal using the v5 application tables. Sections 5.3–5.4 remain pending.
- The organization page uses the new application API. Operators review creation requests. Active Managers review membership requests for their own organization. Legacy endpoints and history remain available for compatibility.
- The existing `BEGIN IMMEDIATE` request transaction covers application decisions, organization creation, membership and membership history. `test_p2_applications.py` exercises simultaneous approval, rollback after a failed history write, reviewer permissions, promotion, creation and withdrawal.

### P2 increment — Membership changes (Section 5.3)

- Members can leave and Managers can resign to Member or leave from the organization page. The existing membership service preserves history and reactivates the same row on approved rejoin.
- The request write transaction serializes departures and protects the last effective Manager in approved or closing organizations. It also protects the existing account deactivation endpoint. Legacy forced suspension and administrative revocation remain available for moderation. There was no existing self-deactivation endpoint.
- Added coverage for last-Manager checks, simultaneous departures, resignation and rejoining. Organization closure (Section 5.4) remains pending.

### P2 increment — Organization closure (Section 5.4)

- Managers can request closure and applicants can withdraw. Operators can approve or reject. The write transaction covers the lifecycle transition and termination of pending new and legacy membership requests.
- Closing blocks membership approvals and publishing. Existing events can be cancelled or saved as drafts. Saving edits while keeping an event Published is blocked during Closing by the existing publication constraint.
- Tests cover blocked approval when a published event has not ended, cancellation followed by closure, preserved history, and withdrawal/rejection restoring Approved status.

### P3 increment — Published event handover (Section 6.1)

- The request authorizes the current Manager. The v6 publication trigger checks the hosting organization and active Manager availability without tying publication to the immutable original creator. The upgrade replaces the trigger in a transaction and preserves historical rows.
- Regression coverage exercises the complete API handover, former Manager denial, registration preservation and v5 upgrade.
- This increment covers handover for approved organizations. Editing while keeping an event published during organization closure and the rest of the P3 acceptance review remain pending.

### P3 increment — Published event editing during organization closure

- Schema v7 allows existing published events in a closing organization to remain published after edits by an effective Manager. A draft still cannot become published while Closing.
- The update retains published state in the write transaction, adds replacement categories before deleting obsolete ones, and keeps existing registrations. Closing organizations' activities remain listed under the current Manager's managed activities.
- Regression coverage checks Manager authorization, retained status/category/registration, API and database draft publication denial, and v6 upgrade without historical row changes.

### P3 increment — Operator registration boundary

- Operator accounts may browse and view attendee lists. The API rejects new or renewed platform registrations by Operators, and the event detail explains the restriction. Existing confirmed registrations may still be cancelled.
- Regression coverage verifies the denied request does not take the last seat and a regular user can still register.

### P4 increment — NoSQL popularity ranking

- Authenticated event detail views remain in the portable DBM log. The popularity endpoint counts distinct eligible active accounts over a rolling 168-hour window, excludes creators and current organization Managers, filters public upcoming published events before pagination, and uses stable ties.
- Legacy/anonymous behavior remains available for reports. Fresh demo logs reference synthetic or demo accounts; existing data is not reseeded.
- DBM date buckets index raw log keys by Taipei date. Queries read only overlapping buckets and apply precise boundaries. Existing and restored logs rebuild lazily; an interrupted write invalidates the index for automatic rebuild. Portable backups contain raw records only.
- Tests cover actual writes, deduplication, window boundaries, eligibility, cancellation, pagination and analytics outage behavior.
