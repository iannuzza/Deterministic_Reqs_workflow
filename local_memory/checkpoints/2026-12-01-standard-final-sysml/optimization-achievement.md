# Standard Final SysML optimization achievement

Official Standard GUI rerun on December 1, 2026, using approved snapshot `snap-6a47e77dca389db93ffa61a5`. This is a performance and regression checkpoint, not a readiness or publication approval.

| Phase | 19:59 run | 21:05 corrected run |
|---|---:|---:|
| Snapshot resolution through final gate | 381.969 s | 327.796 s |
| SysML generation | 79.141 s | 55.430 s |
| Structural review | 6.372 s | 6.546 s |
| Initial readiness assessment | 91.337 s | 84.767 s |
| Reports and stamping | 85.596 s | 79.436 s |
| Independent writer verification (included above) | 77.261 s | 71.751 s |
| Final central coherence | 117.972 s | 98.838 s |
| Declaration verification (included above) | 14.760 s | 10.800 s |

Elapsed time improved by **54.173 s (14.2%)** between the two official runs. This is an observed wall-clock comparison, not a controlled estimate of cache impact: both runs logged 8 projection computations and 16 hits, and generation timing also changed.

The corrected run passed generation and structural review. Its final coherence still returned exit 1 / `BLOCK_DOWNSTREAM`; readiness stayed `NOT_READY`, publication `BLOCKED`. Its **204 ordered findings matched the original pre-port official run exactly**. The intermediate run had added eight `SYSML_GOVERNED_DESCRIPTION_AUDIT_CHANGED` findings; the corrected run had none. The full audit is checked against the manifest; persistent reuse of that audit requires the exact snapshot and functional input. Across snapshots, only readiness sections and residuals can be reused; the final gate never trusts a previous report or verdict.

Earlier controlled comparisons, not official GUI timings: first isolated port 1672.300 s to 740.285 s (55.7%, end-to-end); same-invocation projection reuse 166.84 s to 141.79 s (15.0%, readiness); persistent cold/warm readiness 113.68 s to 82.23 s (27.7%, before the full-audit correction); corrected full-audit component 48.111 s to 11.660 s (75.8%). The corrected patch passed 21 targeted tests. Cross-snapshot invalidation was regression-tested with fixtures; the official comparison used a single snapshot.

The annotated tag marks this documentation checkpoint. The exact local runtime/test files were frozen separately in the private session archive `standard-final-sysml-optimization-achievement-2026-12-01.zip` (11 files, SHA-256 `381f6e1e9b011fbcfcd9404cb5f826f772147281d8cd753094ab5100e4e56ecf`). The archive is not part of the commit and is not a standalone checkout. No generated artifacts, canonical databases, logs, or unrelated worktree changes are included in the tag's commit.
