# Reading PostgreSQL Execution Plans

Read this when a plan is in front of you and the cause is not obvious. It covers how to read the numbers, what each node means, and which fix each pattern points to.

## Getting a useful plan

```sql
BEGIN;
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) <statement>;
ROLLBACK;   -- ANALYZE really executes the statement, including its writes
```

Run it twice. The first run measures a cold cache, the second a warm one. Use the same parameter values as the slow call, because a query on a common value and the same query on a rare one can have different plans.

## Reading the numbers

- **Plans execute from the inside out.** The most indented node runs first and feeds its parent.
- **`actual time=a..b` is per loop.** Multiply `b` by `loops` for the total. A node showing 0.02 ms with `loops=50000` took a full second.
- **`rows` is also per loop.** Compare estimated and actual rows at each node, starting from the innermost. The first node where they differ by 10x or more is where the plan went wrong; everything above it inherited the error.
- **Time includes children.** A node's own cost is its time minus its children's time.
- **`Buffers: shared read` is data fetched from outside shared buffers; `hit` is data already there.** One buffer is 8 KB. High `hit` counts still cost CPU.

## Nodes

| Node | What it does | When it is a problem |
| --- | --- | --- |
| Seq Scan | Reads the whole table | Large table with a high `Rows Removed by Filter` |
| Index Scan | Walks the index, then visits the table for each match | Many matches: each one is a random read |
| Index Only Scan | Answers from the index alone | High `Heap Fetches`: the table needs a vacuum |
| Bitmap Heap Scan | Collects matches, then reads table pages in order | `lossy` blocks: `work_mem` is too small |
| Nested Loop | Runs the inner side once per outer row | High `loops`, usually from an underestimate |
| Hash Join | Builds a hash of one side, probes with the other | `Batches` above 1: it spilled to disk |
| Merge Join | Walks two sorted inputs together | A large Sort underneath that an index could replace |
| Sort | Sorts its input | `external merge Disk`: it spilled to disk |
| Memoize | Caches inner-side results by key | Many `Evictions`: the cache is not helping |

## Pattern to fix

| What the plan shows | Likely cause | Fix |
| --- | --- | --- |
| Seq Scan, most rows removed by filter | No index matches the filter | Index the equality columns first, then the range or sort column |
| Index Scan, many rows removed by filter | The index covers only part of the condition | Add the missing column, or use a partial index |
| Estimate far below actual on one table | Stale or coarse statistics | `ANALYZE table`; raise the column's statistics target |
| Estimate far below actual with two filters | The columns are correlated, the planner assumes they are not | `CREATE STATISTICS` on the pair |
| Index exists, not used | The column is wrapped in a function or cast | Rewrite the condition, or index the expression |
| Index exists, not used, filter matches much of the table | The planner is right | Nothing. Reading most of a table by index is slower |
| Sort above an index scan, with a `LIMIT` | The index does not match the `ORDER BY` | Put the sort column last in the index, after the equality columns |
| Fast in `psql`, slow from the application | A generic plan for a prepared statement | Compare with `plan_cache_mode = force_custom_plan` |
| Plan is fast, request is slow | The time is not in the plan | Check lock waits, pool waits, and rows transferred |

## Index types

| Type | Use for |
| --- | --- |
| B-tree | Equality, ranges, sorting. The default, and nearly always the answer |
| GIN | Values inside a value: JSONB containment, arrays, full-text search, `pg_trgm` for `LIKE '%x%'` |
| GiST | Overlap and distance: ranges, geometry, exclusion constraints |
| BRIN | Very large tables stored in the order of the column, such as append-only logs by time. Tiny, and useless if the order does not hold |

## Before adding the index

- Check whether an existing index already starts with the same columns. Extend it instead of adding another.
- Create it with `CONCURRENTLY`, outside a transaction, and check `pg_index.indisvalid` afterwards.
- Run the plan again and confirm the index is used and the time fell. An index that does not change the plan is write cost for nothing.
