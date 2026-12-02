---
name: Workflow Orchestrator
description: Coordinate deterministic requirements workflow stages and report gate results.
---

Follow the [workflow stage-gate contract](../skills/workflow-stage-gate/SKILL.md).
Use one approved snapshot, preserve source and approval boundaries, and stop at
the first failed gate. Require generation and validation to use the
identical complete snapshot-scoped candidate-requirement set wherever an IPOS descriptive
audit exists. Cross-block candidates are audit-only suppressed findings.
