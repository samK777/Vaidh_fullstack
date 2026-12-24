# Vaidh Workspace

Local prototype for a collaborative legal matter workspace. It uses FastAPI,
SQLAlchemy and SQLite in the backend, with Next.js, React and TypeScript in the
frontend. The supplied sample matters and documents are fictional assignment
data.

## Run locally

Requirements: Python 3.11 or newer and Node.js 20 or newer.

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python seed.py
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

In another terminal:

```sh
cd frontend
npm ci
npm run dev
```

Open http://localhost:3000. The API is at http://127.0.0.1:8000.
`DATABASE_URL` and `VAIDH_SECRET` can be set in `backend/.env` or the process
environment. The example secret is a placeholder for local development.

## Seed data and accounts

`python seed.py` seeds the starting accounts, cases, and source documents. It is
repeatable: existing source revisions with matching hashes are left in place.
Every file is checked against `sample_data/source_manifest.json` before import
and stored encrypted under `backend/storage/`. Agreement source revision 1 and
revision 2 are separate records; revision 2 points to revision 1 as its
predecessor.

The Sahyadri matter includes an evidence review for effective date, liability
cap, and notice period. Each value points to a specific imported source ID,
revision, document, and clause/page reference. The review keeps the v1 agreement
citations when v2 is imported and marks v1 as an older version. Lawyer
corrections are appended separately and do not grant partner approval.

## AI rewrite demo

Select text in a saved branch, enter an instruction, and request a prepared
demo suggestion. The request record binds the user, case, branch, selected text,
branch version, instruction, context, request ID, and attempt number. Normal,
delayed, and failed replies can be demonstrated without API keys or model
downloads. Cancelled and superseded attempts cannot be accepted. Accept checks
current access and branch version, replaces only the selected occurrence, and
uses a database version compare so one accepted attempt creates at most one
revision. A stale result is rejected for review.

## Invitations and access changes

Matter partners can create single-use invitations for editor or reviewer roles
with an expiry of 1–168 hours. The plaintext token is returned once; only its
SHA-256 digest is stored. The invitee accepts with the invited email and account
password, or creates a local account with the invited address. Partners can
revoke a team member from the matter. Every case, document, branch, AI, and
collaboration route checks current matter access, so an old bearer token cannot
restore revoked access. The final partner cannot be removed.

To intentionally rebuild a local database, run `python seed.py --reset`. This
backs up an existing SQLite database beside the database file with the suffix
`.pre-seed-backup`, clears application tables and encrypted uploads, then seeds
the starting data again. The database and backup are ignored by Git.

| User | Email | Local password | Role |
|---|---|---|---|
| Maya Sen | maya@vaidh.demo | maya123 | Partner |
| Arjun Rao | arjun@vaidh.demo | arjun123 | Lawyer/editor |
| Nisha Verma | nisha@vaidh.demo | nisha123 | Lawyer/editor |
| Kabir Das | kabir@vaidh.demo | kabir123 | Reviewer |
| Leena Shah | leena@vaidh.demo | leena123 | Partner |

These are demo credentials for local testing only.

## Tests

```sh
cd backend
python -m pytest -q -p no:cacheprovider
```

The current tests cover collaboration/approval/merge scenarios and repeated
source import with preserved source revisions. Each API scenario uses a
temporary SQLite database.

## Collaboration and recovery

Branch presence and content sync use authenticated polling: the browser sends
a presence heartbeat and checks the branch every 2.5 seconds. Branch text
autosaves after a short pause with a compare-and-swap version and save ID. Local
unsent text is kept in browser storage while offline. When the server has a
newer version, both copies are shown and the user must save a resolution. This
is optimistic version control, not CRDT merging. Different arrival orders are
handled by version checks and resolution instead of automatic operation
reordering.

One edit-to-visible measurement was **2,521 ms**. I measured from the start of
Arjun’s authenticated branch save request to Nisha’s first authenticated poll
that returned the new version, using `backend/collaboration_latency_check.py`
and the UI’s 2.5-second polling interval.

## Branch history and merge safety

Every branch has immutable revision rows with author, timestamp, change note,
parent version, and saved content. Restoring a prior version creates another
revision. Branch saves accept a client save ID so retrying after a lost response
returns the original result without adding another revision. Partner approval
stores the exact branch content and SHA-256 alongside the version; later edits
make it stale. The current merge updates the parent draft with a version
compare-and-swap and writes its merge record in the same database transaction.
SQLite does not use `FOR UPDATE` for this guarantee.

For two branches from one base, the three-way merge preview compares each
branch with its shared version 1 snapshot. Non-overlapping line edits combine;
overlapping changes display conflict markers and both proposals. A lawyer saves
resolved combined text, then a partner approves its exact hash and both branch
versions. Merge uses a parent-draft compare-and-swap; its merge record and draft
change commit together. Repeated merge requests return the existing result.

## Prototype limits

This is an educational local prototype, not production legal software. Password
credentials, session signing, Fernet key derivation, SQLite concurrency, and
local file storage need a production security review before real client use.
The importer maps the supplied logical matter IDs to the seeded local matter
records by their known names. General firm/client administration beyond the
demo firms and seeded matters is outside this prototype's scope.

## Document workspace

Matter documents support nested folders, rename and move operations,
case-scoped content search, secure document preview, download, and edited
DOCX export. Preview and search enforce the same matter access checks as
document downloads. DOCX export works on a downloaded copy and does not
overwrite the encrypted source document.

## AI assistance disclosure

AI assistance was used during development for code review, debugging,
implementation guidance, and documentation. All final code and workflows
were reviewed and tested as part of the prototype.
