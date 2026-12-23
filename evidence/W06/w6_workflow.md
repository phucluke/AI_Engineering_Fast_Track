# Week 6 workflow diagram

## 1. Creating a draft (F03): `POST /reports/weekly`

```mermaid
flowchart TD
  A[PM request + X-Allowed-Project + X-User-Id] --> B{Header matches project?}
  B -- no --> X[403, nothing is called]
  B -- yes --> C[1. collect_documents<br/>W3 search + W4 verified quotes]
  C --> D[2. collect_sprint<br/>W5 tool get_sprint_issues, max 2 attempts]
  D --> E[3. analyze<br/>Python: overdue, blocked, facts with sources]
  E --> F[4. write_text<br/>model writes summary and next actions<br/>code drops unsupported sentences]
  F --> G[5. save_draft<br/>every item must have a source from this project]
  G --> H[(status = draft)]
  C -. error .-> Z[Stop: failed run recorded, no report created]
  D -. error .-> Z
  E -. error .-> Z
  F -. error .-> Z
  G -. error .-> Z
```

## 2. Review and send (F04)

```mermaid
stateDiagram-v2
  [*] --> draft: create
  draft --> draft: edit (version + 1)
  draft --> awaiting_review: submit
  awaiting_review --> draft: edit (version + 1)
  awaiting_review --> approved: approve (registered reviewer, exact version)
  awaiting_review --> rejected: reject (registered reviewer, reason)
  approved --> approved: send, once
  rejected --> [*]
```

`send` from any other status returns 409 and writes `send_denied` to the audit log.

## 3. What `send` checks, in one database transaction

1. Lock the report row (`SELECT ... FOR UPDATE`).
2. The report belongs to the caller's project.
3. `require_approved()`: status is `approved`, a reviewer is recorded, the approved version is the current version, and the content hash equals the approved hash.
4. The actor is a registered reviewer for the project.
5. The report was not sent before.
6. Deliver, then save the outbox row, `sent_at` and the audit row together.

If delivery raises an error, the transaction rolls back. The report stays approved and unsent, and `send_failed` is logged.
