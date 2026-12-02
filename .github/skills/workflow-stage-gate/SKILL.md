---
name: workflow-stage-gate
description: Run the staged requirements workflow using its configured sources, approved snapshots and validation gates.
---

# Workflow stage gates

Follow the [workflow README](../../../README.md). Run forward through the real
gates and stop on failure. Select one approved snapshot for the downstream run;
do not use current review workbooks as downstream authority.

- For materialized IPOS Block Overviews, the approved snapshot and approved
  block inventory `Function`, `Inputs`, and `Outputs` remain primary authority.
  Same-block approved IPOS requirement evidence may support non-normative local
  refinements but cannot change ownership, responsibility or system-level behavior.
  Do not derive refinements from acronyms alone, signal lists alone, I/O names
  alone, or tables alone. Each retained refinement preserves its supported action and object
  and meaningful local qualifiers. Group only compatible refinements into ordered semantic units.
  A suppressed candidate stays audit-only; do not emit a generic action-family placeholder.

- Shared IPOS refinement-audit input contract: generation and gate validation must
  classify the identical complete candidate-requirement set from the selected snapshot
  using the same composer. Suppress nonlocal rows in the audit; never render them.
  Compare the complete candidate identities and decisions. Changes to the shared
  evidence scope require parity tests for both IPOS domains.
