# Design decisions

## Same issue

For each report, the tool extracts the deepest exception in a `Caused by` chain, its message, and app stack frames. It discards source line numbers, normalizes numeric values in messages, and ignores common platform frames. It compares reports only when deepest exception classes match; an inverted frame index narrows candidates, and the score uses overlap among the first eight app frames. At least 0.40 Jaccard overlap is required to join an existing issue. Up to five representative traces are retained per issue to help match renamed or moved code.

Exact full-stack equality was rejected because line shifts and wrappers are common. Exception-only matching was rejected because unrelated defects often share broad exception types. A learned model was rejected because no training set beyond the sample labels is assured and model decisions are harder to audit. On `labelled-sample.txt` (500 reports, 37 labelled issues), this implementation produced 36 clusters with pairwise precision 0.9466, recall 0.9828, and F1 0.9643. Pairwise precision and recall treat every pair of reports as a positive or negative match. The threshold was raised after evaluation to reduce false merges. The heuristic is explainable, but arbitrary code moves remain difficult.

## Importance

Issues are ordered by distinct known users in the latest imported file, then report count in that file. Cumulative distinct users and report count remain visible as historical statistics. This prioritizes current breadth of impact while still distinguishing frequent reports when user IDs are missing. Missing IDs never count as users. Raw cumulative volume alone was rejected because resolved issues could remain at the top. The ranking is deterministic and derived from available evidence; it does not claim to measure severity.

## Identity

The stable issue ID is a digest of the first normalized fingerprint and is retained in saved state. Subsequent imports match against up to five representative stacks, so line changes do not change identity and some renames can still match. The policy favors avoiding false merges: a heavily rewritten stack may become a separate issue. Production use should support manual merge/split decisions. Stack traces alone cannot prove arbitrary code movement.

## Scale

The first limit is likely full-state JSON persistence: each import loads and rewrites all stored report details. Matching uses an inverted index on normalized frames to narrow candidate issues, but popular frames can still create large candidate sets. At 1,000 times the volume, memory and state rewrite costs will rise first. SQLite can support indexed persistence and incremental updates; more selective indexes can reduce matching work while retaining the current scoring.
