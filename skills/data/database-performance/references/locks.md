# PostgreSQL Locks: Who Blocks Whom

Read this when queries are fast alone and slow in production, or before running DDL on a busy table.

## Find the blocker

```sql
SELECT
  waiting.pid                          AS waiting_pid,
  now() - waiting.query_start          AS waiting_for,
  left(waiting.query, 60)              AS waiting_query,
  blocker.pid                          AS blocking_pid,
  blocker.state                        AS blocking_state,
  now() - blocker.xact_start           AS blocking_transaction_age,
  left(blocker.query, 60)              AS blocking_last_query
FROM pg_stat_activity AS waiting
CROSS JOIN LATERAL unnest(pg_blocking_pids(waiting.pid)) AS b(pid)
JOIN pg_stat_activity AS blocker ON blocker.pid = b.pid
ORDER BY waiting_for DESC;
```

A `blocking_state` of `idle in transaction` means the application opened a transaction and stopped talking. The last query shown is not the problem; the missing commit is. Look for an HTTP call or an exception path inside the transaction.

End a blocker with `SELECT pg_cancel_backend(pid)` first, which cancels its query. `pg_terminate_backend(pid)` closes the connection and rolls back its transaction, and is the only one that works on an idle transaction.

## What DDL blocks

| Statement | Lock | Blocks reads | Blocks writes |
| --- | --- | --- | --- |
| `CREATE INDEX` | SHARE | No | Yes |
| `CREATE INDEX CONCURRENTLY` | SHARE UPDATE EXCLUSIVE | No | No |
| `ALTER TABLE ... ADD COLUMN`, constant default | ACCESS EXCLUSIVE, brief | Yes, briefly | Yes, briefly |
| `ALTER TABLE ... ADD COLUMN`, volatile default | ACCESS EXCLUSIVE, full rewrite | Yes | Yes |
| `ALTER TABLE ... ALTER COLUMN TYPE`, most changes | ACCESS EXCLUSIVE, full rewrite | Yes | Yes |
| `ADD FOREIGN KEY ... NOT VALID` | SHARE ROW EXCLUSIVE on both tables, brief | No | Yes, briefly |
| `ADD CHECK ... NOT VALID` | ACCESS EXCLUSIVE, brief | Yes, briefly | Yes, briefly |
| `VALIDATE CONSTRAINT` | SHARE UPDATE EXCLUSIVE | No | No |
| `SET NOT NULL` | ACCESS EXCLUSIVE, full scan | Yes | Yes |
| `VACUUM` | SHARE UPDATE EXCLUSIVE | No | No |
| `VACUUM FULL`, `CLUSTER` | ACCESS EXCLUSIVE, full rewrite | Yes | Yes |

`SET NOT NULL` skips the scan when a validated `CHECK (column IS NOT NULL)` already proves it. Add the check as `NOT VALID`, validate it, set `NOT NULL`, then drop the check.

## The queue is the outage

Locks are granted in order. An `ALTER TABLE` waiting behind one long report makes every later query on that table wait behind the `ALTER`, including plain reads. A statement that needs its lock for a millisecond can therefore stop the table for as long as the report runs. Always set `lock_timeout` before DDL, and retry on failure.

## Deadlocks

Two transactions each hold a lock the other needs. Postgres detects it after `deadlock_timeout`, one second by default, and cancels one of them.

- Lock rows in a fixed order everywhere, usually by primary key: `SELECT ... WHERE id = ANY($1) ORDER BY id FOR UPDATE`.
- Sort the rows of a bulk `UPDATE` or upsert before sending it.
- Retry the cancelled transaction from the start. Retrying makes a rare deadlock harmless; it does not fix a frequent one.

## Queues in a table

Use `FOR UPDATE SKIP LOCKED` so each worker takes rows no other worker holds. Without `SKIP LOCKED`, every worker waits for the same first row and the queue runs at the speed of one.
