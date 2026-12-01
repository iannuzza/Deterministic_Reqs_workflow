# Chat Handoff - Deterministic_Reqs_workflow

## Optimization achievement - 2026-12-01

The [official Standard rerun checkpoint](checkpoints/2026-12-01-standard-final-sysml/optimization-achievement.md) is marked by local tag `standard-final-sysml-optimization-achievement-2026-12-01`. On `snap-6a47e77dca389db93ffa61a5`, GUI Final SysML took 327.796 s (5 min 27.8 s), versus 381.969 s on the previous timed run (54.173 s saved, 14.2%; observed, not a controlled cache comparison). Generation and structural review passed. The original 204 ordered findings matched exactly, with no added audit errors; final coherence remained exit 1 / `BLOCK_DOWNSTREAM`, readiness `NOT_READY`, publication `BLOCKED`. The linked checkpoint records phase timings, cache counts, benchmark limits, and the private source/test archive digest.

## CURRENT HANDOFF - 2026-10-29 - Official SRS/DRS Preserved; SysML GUI Readability Checkpoint

### Latest continuation state - 2026-10-29 - Readability checkpoint publication authorized

- After the earlier memory-only save and tag proposal, the user explicitly authorized a local checkpoint named `sysml-gui-readability-checkpoint-2026-10-29`, a same-named Git tag and push. The checkpoint saves verified current source/evidence using the repository's existing memory/archive convention.
- Checkpoint directory: `local_memory/checkpoints/sysml-gui-readability-checkpoint-2026-10-29/`. Read its README, manifest, focused validation receipts and Git publication note. Commit only the new checkpoint and four current memory/index files; the archive preserves current Python runtime/tests and relevant SysML evidence without staging unrelated loose dirty runtime/database/artifact changes. Use local/remote Git refs as the exact commit/tag/push receipt; do not infer publication success from this authorization.
- Checkpoint validation ran the combined 14 focused GUI/display/navigation/zoom and generator paragraph/fragment tests: all passed. Hash checks verified 45 protected document, model, canonical and mapping files unchanged. Exact selectors, output and hashes are preserved in the checkpoint; no generation or broad coherence run was repeated.
- The published baseline remains commit `543f461c3e46c44754aff025568c025dbe113af1` and annotated tag `srs-drs-official-approved-2026-10-29` on `main`. Approved snapshot: `snap-8b3673edc9cf590589b8ab39`. Do not reset to that tag or restore its archive over current source. Official approved documents and canonical/review authority remain preserved.
- The user still found Main Controller descriptions too dense in the GUI. A display-only formatter now runs in both SysML source panes and every source-opening path. It starts existing numbered subsection headings on separate lines, separates sentences with blank paragraphs, and starts existing enumeration items separately. This immediately supports old generated files after restarting the GUI; regeneration is not needed for this GUI-only presentation.
- The view explicitly identifies readable spacing as leaving the file unchanged. Only whitespace inside existing governed descriptive comments is reformatted. Exact wording, fragment labels, normative/model code, file bytes, source scope, ownership, approvals, snapshot binding and readiness are unchanged.
- Seven focused GUI/display/navigation/zoom tests passed. A check against the actual Main Controller file verified all 12 saved subsection headings start on separate lines, blank paragraph breaks increase from 5 to 170, complete normalized wording and exact non-descriptive code are preserved, and file bytes are unchanged. Display formatting is idempotent.
- No generation, coherence/readiness rerun or authority-changing action was performed for this GUI fix. The 33-finding precheck block described below remains unresolved for any actual model regeneration. All current fixes remain local and uncommitted.
- The proposed checkpoint also includes the already implemented word wrapping, shared lower-right text zoom, generic generator paragraph/fragment formatting and strict central fragment checks described below. Earlier post-tag clickable Final SysML nodes, exact inventory-owner binding and complete large-field CSV readers remain dirty and must be preserved. Seven focused generator-formatting/integrity tests passed separately; test selections overlap and must not be added together as a new full-suite result. Two additional existing descriptive-context tests also failed with the old single-line formatting and remain outside this repair.
- A bounded checkpoint test run is permitted to preserve current evidence, but no generation, broad audit or readiness rerun is part of this save. The user authorized a normal non-force push of the checkpoint commit and annotated tag; any regeneration still requires resolving the existing precheck block without weakening gates. Preserve the earlier official tag and all unrelated dirty files.

### Previous continuation state - 2026-10-29 - SysML readability and blocked regeneration

- Local, uncommitted GUI changes enable word wrapping in both SysML source panes and shared source-text zoom in the lower-right Model Views pane (`+`, `-`, Reset and Ctrl+mouse wheel). Three focused GUI tests passed.
- The SysML description formatter now preserves headings on separate lines, inserts blank paragraphs after at most two existing sentences, starts enumeration items separately, and emits ordered numbered documentation parts targeting seven content lines. Complete sentences and identifiers remain intact; normative requirements are unchanged. The central validator accepts legacy single comments or complete, correctly ordered fragments and rejects changed, missing, duplicate or malformed fragments. Seven focused formatting/integrity tests passed.
- An in-memory check of the actual saved Main Controller descriptive model verified all 12 subsection headings, including `#### 1.4.6 BIA acquisition`, on their own lines, 80 documentation parts, and complete normalized wording preservation. This check wrote no generated files.
- The user first requested formatter-only changes, then explicitly authorized the required coherence precheck, regeneration with `snap-8b3673edc9cf590589b8ab39`, and structural review, but no final readiness phase. The user allowed up to five additional minutes when the precheck exceeded four minutes.
- The authorized precheck completed with exit code 1: `BLOCK_DOWNSTREAM`, `generation_allowed=false`, 33 hard findings. There are 32 Digital IPOS materialization-audit normalized-input fingerprint/record mismatches across ADSP, I2C/SPI/AHB, Main Controller, PAD MUX, PMU, REGMAP, Sensor-Hub and SMART FIFO (four findings per block), plus `SYSML_READINESS_ASSESSMENT_STALE`. These are observed mismatches, not proof that approved document content changed.
- Generation and structural review were NOT started after this failure. Existing generated SysML still uses the old long-line layout; approved documents, snapshots and authority were not changed. Do not claim regeneration, whole-phase PASS or implementation readiness. Do not bypass the precondition or automatically rewrite audit bindings. The next necessary investigation is a bounded comparison of persisted IPOS audit inputs against the current approved-input normalization, plus the stale readiness binding.
- Detailed precheck evidence is preserved in the current session `files/sysml_readability_precheck_20261029.json`.

### Previous continuation state - 2026-10-29 14:28

- Published Git checkpoint: commit `543f461c3e46c44754aff025568c025dbe113af1`,
  annotated tag `srs-drs-official-approved-2026-10-29`; branch and tag pushed and
  verified on origin. The checkpoint archive predates the following live fixes.
  Preserve the current dirty worktree; do not check out/reset the tag or restore
  its archived source over newer files.
- After that tag, the GUI's Final SysML Generation box became clickable in both
  diagrams through the existing `regenerate_sysml` menu action. Snapshot
  selection/cancellation and gates are unchanged;9 targeted GUI tests PASS.
- Two subsequent SysML runtime errors were repaired in the shared
  `scripts/validate_downstream_coherence.py`: bind descriptive consumers to
  `inventory["Block"]` (actual `Pad Mux` display versus approved `PAD MUX`), and
  use `csv_artifact_reader` in both `_read_csv` and the cross-document reuse
  audit reader. Review snapshot/owner integrity checks remain strict; no stale
  review is promoted and no CSV field is truncated.
-68 targeted tests PASS; one unrelated SRS test expecting3.4 instead of the
  approved3.5 placement was reproduced on the previous runtime and kept separate.
  The real PAD MUX consumer retains17 requirements; eight actual IPOS audits read
  completely, including a249269-character field, restoring the prior CSV limit.
- Isolated final SysML generation produced302 requirements,8 block models,
  1028 ports and14 connections; structural review approved. The expensive final
  readiness/coherence run was explicitly STOPPED after the user's delay
  complaint. Do not claim whole-phase PASS or readiness, or restart that long
  validation without asking. These latest fixes are local, not committed/pushed.
- Official SRS/DRS/IPOS documents, canonical authority and review workbooks were
  not changed by this repair. An unrelated `config/gui_state.json` change was
  preserved. No official SysML success is inferred from isolated results.
- Focused evidence remains in the previous session's `files` directory:
  `sysml_consumer_csv_result_20261029.json`,
  `sysml_consumer_csv_exact_changes_20261029.patch` and
  `sysml_consumer_csv_test_results_20261029.json`.
- No new objective has been assigned. Wait for the user's next improvement.

### Standing working preference and accepted baseline

- Mandatory user preference recorded at 14:25: be practical and bounded; no
  unnecessary exploration, speculative loops or autonomous expansion into long
  full-workflow/readiness runs. Fix the demonstrated cause, verify with targeted
  checks, and stop. Ask before additional expensive end-to-end verification.
  Do not repeat successful stages; state unverified results explicitly.
  The persistent rule is in `.github/copilot-instructions.md`.
- Start with
  `checkpoints/srs-drs-official-approved-2026-10-29/restart_handoff.md`,
  its README, publication receipt and member manifest. Do not reload the chat.
- The reusable fixes are now integrated in the live official runtime. The user
  approved both SRS and DRS as official. Exact reviewed Word bytes and matching
  Markdown/audit companions were published without regenerating official Word.
- Official documents:
  `artifacts/stage3_srs/system_requirements_specification.docx` and
  `artifacts/stage5_drs/digital_requirements_specification.docx`.
- Snapshot remains `snap-8b3673edc9cf590589b8ab39`. Official SRS/LaTeX/DRS
  crosschecks and Stage 3/5 gates PASS. Database, approvals, frozen sources,
  configuration, shared ledger and unrelated ARS/IPOS outputs remain unchanged.
- SRS contains approved sections 3/5 introductions, semantic 3.1/3.5 placement,
  and the new 3.6 domain-type/control preface before the unchanged table.
- DRS recovers the complete authorized ISPU functional meaning in 3.1, adds the
  short complementary-domain paragraph in 3, fixes the requested identity
  grammar and visibly retains the missing-arbitration policy note in 4.2.
  Final section 3.1 is unchanged by the overview addition.
- The user's additional GUI request is checked using real Tk startup/command
  construction and the exact `workflow_cli.py run --from-stage 3 --to-stage 6
  --snapshot-id <approved-id> --prepare-snapshot-inputs` route in isolation.
  Read the checkpoint GUI receipts/log for the measured outcome.
- Final GUI check: startup PASS; S3/S4/S5 and S6 generation PASS; the only failure
  was an obsolete synthetic DRS fixture in the S6 regression gate. Updated its
  policy note and real Word headings without disabling checks. Targeted resume:
  166 tests PASS, S6 gate PASS (302 requirements/8 blocks), final generation-input
  coherence PASS with zero findings. Keep the recorded initial exit 3 distinct
  from the successful resumed checks. Approved SRS/DRS rerun content is unchanged.
- 101 relevant regressions PASS; six pre-existing failures are reproduced and
  separated. DRS independent writing assessment remains UNRESOLVED at 216;
  broader Main Controller historical assessment remains UNRESOLVED at 522.
  Document approval, generation/gate success and implementation readiness differ.
- Current source, tests, templates, approved artifacts and reproducibility inputs
  are durably archived with hashes. Git checkpoint scope follows the existing
  memory/archive convention; do not stage/reset unrelated dirty runtime changes.
- Subsequent user request explicitly authorizes a new commit with exact subject
  `srs-drs-official-approved-2026-10-29`, an annotated tag with that name and push
  of main/tag to origin. Read the checkpoint's `GIT_PUBLICATION.md`; local/remote
  refs record the exact transaction result. Earlier no-tag/no-push fields refer
  to the preceding save. The prior Main Controller tag remains unchanged.
- Next: await the user's next improvement. Do not auto-publish the deferred Main
  Controller review, restructure DRS, change snapshots, approve sources or rerun
  official generators merely to resume. Older sections below are history.

## PREVIOUS HANDOFF - 2026-10-27 - Named Checkpoint and Git Publication

- Current checkpoint and requested annotated Git tag:
  `main-controller-ipos-review-pass-2026-10-27`.
  Start with `checkpoints/main-controller-ipos-review-pass-2026-10-27/README.md`.
- The user explicitly authorized a checkpoint commit, tag and push. The exact
  transaction outcome is recorded by the local/remote Git refs; resolve the tag
  for its checkpoint commit. Do not infer publication success from this note alone.
- The named checkpoint references the immutable 603-member payload saved as
  `2026-10-27-main-controller-ipos-review-pass`; the checkpoint commit includes
  that backup, hashes, focused restart handoff and memory metadata. The archive
  is not duplicated. Earlier "no commit/tag/push" statements describe the
  preceding pre-publication save, not this subsequent authorized transaction.
- Commit scope is checkpoint/memory evidence only. Preserve all unrelated dirty
  work; do not stage the official runtime, canonical database or generated
  artifacts. All isolated source fixes are preserved inside the verified backup,
  not deployed into official scripts.
- Scoped session PASS, 78 tests, twelve matching functions, 181 unchanged
  normative requirements and the 198-record input remain the accepted baseline.
  The broader 522 writing findings and SRS baseline regression remain explicit.
  No new approval, snapshot selection/change or implementation-readiness claim.
- Next objective, clarified by the user after publication: export the saved
  reusable fixes into the official main workflow, checking compatibility across
  SRS, DRS and general digital/analog IPOS generation, not only Main Controller.
  Read the named checkpoint's `NEXT_OBJECTIVE.md`; implement compatible central
  source changes after comparison and validation, rather than only writing a
  plan or regenerating the pilot. Preserve dirty work, SRS 3.6, approvals,
  snapshots, destination permissions, normative content and existing gates.
  Integration testing uses isolated outputs; official output overwrite is not
  implied. New features follow integration. This closing session does not start
  the integration or amend the published checkpoint/tag.

## PREVIOUS SESSION CLOSURE - 2026-10-27 - Main Controller IPOS Review PASS

- User accepted this completed session as PASS. Full isolated Main Controller
  IPOS regeneration, existing document contract and scoped IPOS gate passed.
  This is not official runtime integration or whole-workflow readiness.
- Start with local checkpoint
  `checkpoints/2026-10-27-main-controller-ipos-review-pass/restart_handoff.md`,
  then its README and `checkpoint_manifest.json`; do not reload the whole chat.
  It supersedes the earlier "1.2 pending" and paused descriptive-integration
  handoffs for Main Controller work. Older entries below remain history.
- Active implementation is
  `C:\Users\iannuzza\.copilot\session-state\80272f99-6494-4238-9a42-55101692cf95\files\descriptive_closure_20261026\workspace`.
  Full Word/Markdown IPOS is under
  `artifacts\stage6_digital_ipos\blocks\main-controller`.
  The archive preserves a durable copy if session folders become unavailable.
- Explicit pilot snapshot: `snap-8b3673edc9cf590589b8ab39`; do not change the
  official/default snapshot selection or approvals. The obsolete nested
  snapshot-73 trial is not the active source.
- Preserved shared fixes: snapshot-bound inventory/provenance across generation,
  blocker review and validation; bounded large-CSV reading; compound/qualified
  meaning recovery; source-backed functional openings; production audit
  persistence; actor/channel association and nonduplication.
- Latest composition: brief complementary 1.2 overview plus twelve concise
  role/purpose bullets, each with a matching 1.4 subsection. Processing
  coordination, digital-ramp control, result processing and storage/delivery are
  explicit. Functional evidence, not a project-name branch or fixed catalogue,
  determines which responsibilities exist.
- Initiating/communicating with a peer does not become algorithm execution.
  Clock generation stays with its source; FIFO delivery does not grant internal
  ownership. Status indications are assigned by primary responsibility rather
  than incidental clock-cycle words. Conditions, alternatives and resets remain
  in the detail; ambiguous source identifiers are not guessed or aliased.
- `summarized` audit dispositions affect covered 1.2 projections only, preserving
  mixed 1.1 purpose projections. Per-bullet body-text semantic units preserve
  Markdown/Word ordering and readability; real Word-list and write-only
  coordination regressions protect both digital and analog composition.
- Verified: 78 focused tests; twelve summary/detail pairs; 24 actual bullet
  checks; full Markdown/Word meaning consistency; 1.1 and prior detail preserved;
  181 requirements/IDs/Covers/source I/O and the complete 198-record input
  unchanged; 47 protected trial and 5,595 protected official files unchanged.
- Broader writing assessment remains UNRESOLVED (522 findings, versus 486 in
  the preceding pass). No whole-assessment closure is claimed. The unrelated SRS
  shared-mode `KeyError('3.4')` reproduces with the pre-change runtime; do not
  reopen SRS solely to chase that historical failure. Preserve SRS 3.6.
- The checkpoint archives the complete isolated source/tests/templates, frozen
  source baseline, current pilot, audits, source/evidence diffs, prior functional
  coverage and updated memories with SHA256 manifest. Historical SRS/DRS deltas
  are preserved for review, not blanket-certified for promotion.
- Suggested tag only: `main-controller-ipos-review-pass-2026-10-27`.
  No Git commit, tag, branch or push, official runtime/document overwrite,
  canonical approval/snapshot update or new gate is performed by this save.
- Next intended phase: separately scoped verification and controlled integration
  of reusable SRS/DRS/IPOS fixes in the main workflow; new features afterwards.
  Compare against current dirty official files and preserve destination gates.
  Do not auto-import code, rerun official generation or change source permissions.

## PREVIOUS HANDOFF - 2026-10-26 - SRS Rules Approved

- User approved the SRS rules as valid for the main official workflow.
  The approved, project-agnostic baseline is saved in
  `.github/copilot-instructions.md`, under the dated SRS semantic-composition section.
- Local checkpoint: `2026-10-26-srs-rules-approved`; start with its README and
  `checkpoint_manifest.json`. It preserves trial source/tests, final pilot
  evidence, exact diffs, ambiguity tracking and local/session memories.
- This save updates general rules and checkpoint/memory metadata ONLY.
  Trial runtime was NOT imported into official scripts; official generated
  documents, canonical approvals, source-use permissions and snapshots were NOT
  changed. Rule acceptance is not publication eligibility or implementation READY.
- Latest pilot is in the sibling workspace
  `..\review_srs_20261026_1437\artifacts\reviews\system_requirements_specification\pilot_final`.
  It remains visibly non-authoritative where destination permissions are pending.
  Trial snapshot `snap-8b3673edc9cf590589b8ab39` is recorded as evidence, not
  selected or frozen by this save.
- Central trial fixes enforce semantic placement, retain guarded operating
  behaviour and support independent artifact readback. The last minimal polish
  is a review-only editorial amendment, not an automatically deployed composer
  change. Preserve this distinction when planning official runtime integration.
- Verification retained: 203 focused trial tests, 44 bounded actual-prose checks,
  final renderer regression, Markdown/Word parity and 159 final-pass protected
  files. Broader independent assessment remains UNRESOLVED (335 findings);
  no whole-hierarchy closure or new full-flow PASS is asserted.
- Final pilot explains 3.3 conversion-interface/digital-domain complement,
  improves 3.1/3.5 grammar and evidence-bound serial directions. Ambiguous
  "eventually" is retained without inferred timing/optionality; "cent inputs"
  remains unchanged with separate ambiguity tracking.
- Suggested Git tag: `srs-rules-baseline-2026-10-26`. Proposed only:
  NO commit, tag or push performed for this save. Preserve dirty user work.
- Next priorities remain DRS and Main Controller IPOS, or separately requested
  controlled official runtime integration. Do not auto-run stages or import code.
  Use isolated copies/worktrees for parallel implementation, not shared
  databases, workbooks, runtime files or output directories.
- Work efficiently: one bounded, promising trial, focused verification and short
  diff; avoid speculative iterations and loading the entire historical handoff.

## PREVIOUS HANDOFF - 2026-10-15 - Full Flow PASS, Final SysML PASS

- Start with checkpoint `2026-10-15-full-flow-final-sysml-pass`, its README and
  hash manifest. Requested annotated tag: `full-flow-PASS-Final-SysML-PASS`;
  exact label `full flow PASS, Final SysML PASS`. Commit/tag/push authorized;
  Git refs are the transaction receipt. Earlier milestone `d3160a3` was pushed.
- Selected snapshot remains `snap-73c872b1307b6adb5eaf843e`. User final phase
  completed23:09:11+02:00, exit0 after central coherence/declaration PASS.
  Earlier stages/digital documents passed; Analog scope valid-empty. No separate
  Stage7 execution or native compiler acceptance implied. Publication ELIGIBLE,
  implementation NOT_READY, never READY/MVP-complete because generation passed.
- Repaired final-phase ordering (fresh central stamp before coherence) and false
  persisted/fresh assessment mismatch (nested qualifier lists versus tuples).
  Comparison uses exact JSON representation; mutations remain failures.
- Compact final SysML/readiness boxes now share real combined command outcome;
  exit0 persists green, failure red, retry clears prior success. Pane restore
  logging noise removed without changing layout restore/save. Workbook reference
  copied to docs; operational checklist remains under config.
-75 GUI and17 readiness tests PASS;3 focused runner tests PASS. Broader four
  GUI scope/navigation failures reproduce on committed baseline, not fixed here.
  Tk teardown warning persists. No whole-workspace/native acceptance claim.
- Delta archive includes canonical working database and official changed evidence,
  excluding personal state/caches/drafts/experimental backups. Previous checkpoint
  remains immutable. This save does not generate, approve or select another snapshot.
- Next: retain NOT_READY findings for governed implementation-readiness work.
  Automatic Office reopening, Tk cleanup, four baseline test issues and newer
  snapshot Main descriptive enrichment remain separate; do not auto-run stages.

## PREVIOUS HANDOFF - 2026-10-15 - Selected-Snapshot IPOS PASS and Reporting Fix

- Checkpoint: `2026-10-15-selected-snapshot-ipos-reporting-pass`, local only.
  Read `checkpoint.md` and its checkpoint-directory README/manifest first.
  No Git commit/tag/push; preserve dirty worktree, canonical authority and GUI state.
- Current selected snapshot is `snap-73c872b1307b6adb5eaf843e`, not the newer
  admitted-description snapshot `snap-1c746489707c8d22fc8ce3d7`. User reran Stage6
  successfully. Current eight-block shared artifact checks PASS; no Stage7 or final
  SysML execution in this repair, no implementation-ready/MVP-complete claim.
- Earlier today: shared immediate-instance endpoint mapping and independent
  endpoint/model statuses; GUI historical-snapshot selection/preparation; DRS report
  explicit snapshot; robust shared DOCX replacement, numeric sentence readback,
  operational error labeling; full164-test descriptive gate fixture repair.
  Source requirements, gate policy and immutable snapshots unchanged by these fixes.
- Latest contradiction was saved descriptive review/probe failures exported after
  a newer successful run on the SAME snapshot. Exporter now performs shared
  read-only selected-input/materialization/current-contract reconciliation. GUI
  forwards run interval/reached stages/block/exit. Stale, missing, wrong-snapshot
  or outside-scope evidence is UNVERIFIED; genuine failures stay BLOCKED.
  Historical review JSON/appendix retained byte-for-byte. No generation/probe rerun.
- Current `remaining_ipos_blockers.md/.docx` refreshed and independently checked:
  eight PASS rows, all readiness NOT_ASSESSED. Residuals explicitly retained;
  Main207 and Sensor-Hub3 are not active document gate failures.54 protected files
  unchanged during export, including SQLite and every digital block artifact.
- Verification:268 full reporting/GUI/descriptive tests +47 focused earlier-fix
  tests PASS =315. Known Tk teardown warning did not fail suite. Touched source
  diagnostics clean. This is not full workspace/end-to-end/native SysML acceptance.
- Local checkpoint archives current changed source/tests/docs/config, notes and
  selected report evidence with SHA256 manifest; it excludes canonical database,
  source specifications, personal GUI state and a full generated-artifact restore.
- Next user-operated steps: reopen GUI to load fixed code; use the same selected
  snapshot for any authorized Stage7/final SysML run. Do not auto-run generation.
  ADSP prose improvements and the newer-snapshot Main enrichment remain separate.

## PREVIOUS HANDOFF - 2026-10-15 - Main Descriptive Admission and Blocked Proof

- Checkpoint ID: `2026-10-15-main-descriptive-admission-blocked-proof`.
  Local-memory save only; no Git commit, tag, branch or push for this save.
  Status: partial implementation; MVP not complete. No enrichment claimed.
- Latest user-approved snapshot: `snap-1c746489707c8d22fc8ce3d7`.
  Old `snap-73c872b1307b6adb5eaf843e` remains unchanged. Historical published
  document PASS results below are not new-snapshot certification.
- Implemented the missing supplementary descriptive admission inside the
  EXISTING architecture-profile approval path, not a new approval lane.
  `scripts/mapping_review_sync.py` writes/validates the protected Descriptive
  Content Review sheet; GUI Enable Gate imports explicit decisions. Draft/hash,
  exact source text/provenance, workbook/profile parity and pending-required
  decisions are checked by the shared validation used before freeze.
- `scripts/prepare_descriptive_architecture_review.py` prepared exactly
  supplementary `5.3.2 Description of the Block`, revision1 dated2026-09-21,
  indexed page56 / printed55, TXT lines5-10. No new OCR, PDF read, RAG rebuild
  or requirement merge. Source wording including Avarage and turn of preserved.
- User reviewed the workbook, clicked Enable Gate from Workbook, and froze
  the new snapshot in GUI after shared approval validation passed. One record:
  `source-context-ab8d0db457f35c8e8f814ac5`, Main Controller / digital, approved.
  Exact passage SHA256:
  `cf09c77280002cd0affde36a789cf54a00a3d6347c793a429fdd9f4dab86c886`.
  Workbook: `artifacts/stage1_specs/architecture_mapping_preview.xlsx`.
  Do NOT reopen paragraph approval or use IPOS blocker/user clarified as approval.
- Isolated proof: `artifacts/validation/main_controller_descriptive_proof_20261014/`.
  Read `report.json`, `generation_input_coherence.json`, `main-controller-ipos.log`.
  Ordinary new-snapshot Main-only generator exited1 before composer:
  55 `DRS_TRACE_STALE_SNAPSHOT` findings; upstream DRS still uses the old snapshot.
  Separate central descriptive_context check rejects digital against approved
  owning_domain values Digital and Block. Block is not automatically digital.
- Proof verified old/new normative rows and allocation contract equal; original
  input changes=[], Main MD/DOCX byte-unchanged. Paragraph is snapshot-admitted,
  but not proven to reach production descriptive_source_records/composition.
  Sections1.2/1.4 are NOT proven enriched; no broader regeneration performed.
- Remaining fix PLAN ONLY, not implemented: central domain semantics; exact
  cross-snapshot preservation of132archived omission claim IDs without extending
  whole-section omission to new content; bounded compound/named-actor projection;
  distinct1.2responsibilities/1.4interactions; assessment/writer/failure input
  parity; current-snapshot block-local trace binding for targeted generation.
  Current --block skips aggregate trace writes, while central input checks it.
- User explicitly chose KEEP STRICT MAIN CONTROLLER-ONLY SCOPE, rejecting even
  isolated DRS dependency refresh. Thus actual end-to-end publication remains
  blocked until that scope decision is separately changed. Never relabel old
  trace snapshot IDs, bypass gates or regenerate other blocks to force PASS.
- Preserve181normative requirements, approved I/O and historical omissions.
  Do not infer oscillator on/off from turn of, invent FSM/connector/sequence
  semantics, read fresh source files or modify immutable snapshots.
- Latest admission slice: focused workbook/persistence test1 PASS and snapshot
  resolver tests12 PASS. One unrelated pre-freeze hierarchy-warning test fails;
  no full-suite/full-freeze certification. Tests were not rerun for this save.
  Earlier91/25-test runs and run2 pilot results remain historical scoped evidence.
- Next chat: review this handoff, checkpoint and manifest, then obtain approval
  before implementing the remaining plan. Latest request authorized memory save
  only. Preserve dirty worktree and user `config/gui_state.json` changes.

## PREVIOUS HANDOFF - 2026-10-12 - Frozen Six-PASS, Two-BLOCKED IPOS

- Stable baseline/tag: `freeze-ipos-6-pass-2-blocked`; milestone commit and
  tag push authorized. No branch push, new branch or continued repair work.
- Approved snapshot unchanged: `snap-73c872b1307b6adb5eaf843e`.
- Final published MD/DOCX: SRS PASS, ARS PASS, DRS PASS; Digital IPOS ADSP,
  I2C_SPI_AHB, PAD MUX, PMU, Regmap and Smart FIFO regenerated and PASS.
- Main Controller BLOCKED; Sensor-Hub BLOCKED. Neither regenerated nor
  certified; historical outputs preserved. Stage 6 is PARTIAL (6/8), not PASS.
  Analog IPOS VALID_EMPTY allocation; Stage 7 not executed.
- All 18 published specification MD/DOCX outputs have zero inline review
  markers. This does not certify either historical blocked block.
- Contracts, gates, approvals, immutable snapshot and centralized architecture
  are unchanged by freeze. No canonical text, allocation or ownership change.
- Reports, reviewer annotations and appendices are review-only, non-authority
  and non-gate-override. Earlier report counts/prose observations are historical
  where preceding PMU/DRS presentation; do not present them as new acceptance.
- Closed now: three top-level specifications and six block publications;
  PMU/DRS clock/reset presentation and linked navigation. DRS gate/ten focused
  tests PASS;55 normative blocks, exact traceability and baseline unchanged.
- Still open: two blocked publications and final complete downstream/SysML
  certification. Do not reopen semantic, architecture, contract or gate work.
- Recommended next step only: review existing Sensor-Hub blocker evidence,
  select one bounded claim for separately authorized diagnosis. Not started.
- Read checkpoint and sync manifest first. Use the tag as restore reference;
  preserve excluded GUI state, drafts, backups and unrelated images locally.

## PREVIOUS HANDOFF - 2026-10-09 - Clean Documents, Partial IPOS

- Checkpoint and Git tag: `milestone-clean-docs-srs-drs-ars-ipos-partial`.
  User requested a local commit and tag; no push or new branch requested.
- Authority snapshot: `snap-73c872b1307b6adb5eaf843e`, STBIO, 357 approved
  revisions/mappings: SRS0, ARS0, DRS55, Digital IPOS302, Analog IPOS0.
  Approval/freeze remain unchanged; Stage 1 alone reads source specifications.
- Actual SRS, ARS and DRS Markdown/DOCX regenerated and stage gates PASS.
  Existing shared presentation path retains supported independent content,
  omits unsupported/review-only prose into snapshot-bound omission audits,
  and never rewrites approved normative text. No inline review markers remain.
- Actual Digital IPOS ADSP Markdown/DOCX generated through existing `--block`
  path; unchanged strict block gate PASS. Stage6 overall is NOT complete.
  Historical files for the other seven blocks are NOT certified publication.
- Unresolved contexts: I2C_SPI_AHB13, Main Controller72, PAD MUX11, PMU2,
  Regmap12, Sensor-Hub3, Smart FIFO5 (118 total); ADSP0.
  Analog is VALID_EMPTY allocation only; Stage7 not executed in this run.
- Advisory report: `artifacts/orchestrator/cross_spec_issue_report.{json,md,docx}`,
  observed run starts `2026-10-09 21:08:43`, 737 review entries:
  SRS328, ARS73, DRS190, Digital IPOS145, Analog IPOS1.
  Includes intentional exclusions and omissions, not 737 source defects.
  Review-only, authority=false, gate_override=false; bounded conclusions only.
- Actual Word readback verified all737 IDs/order, required fields, references,
  numeric offsets and full excerpts. Eight current spec files are marker-free
  and hash-matched. Focused33 tests PASS; latest report11 tests PASS.
- Central orchestrator, authority, ownership/allocation/traceability backbone
  retained. Shared presentation checks plus existing document-specific paths;
  no weaker semantic, publication or materialization gate and no new authority.
- Main Controller diagnosis: NO-GO as a one-small-fix proving snapshot. No new
  semantic repair; `_064` connector/coordination defects are not source corruption.
  Supplementary ingestion repair remains closed. Next is user review of report,
  not blind all-block regeneration, inferred text, or automatic reapproval.
- Resolve the saved Git commit using the named tag; preserve excluded personal
  source copies, GUI state and Word lock files. Historical notes below are older.

## PREVIOUS HANDOFF - 2026-10-09 12:27 - IPOS YAML Shared Core

- Checkpoint ID: `2026-10-09-ipos-yaml-shared-core`; no Git save.
- Latest user authorized the DRS embedded-YAML pattern only as a separate IPOS
  declarative layer over shared semantic core. Implemented that bounded path;
  no reused DRS YAML instance, project special cases or new authority.
- Active path: admitted artifacts -> exact clause spans/typed meanings -> scoped
  responsibility bundles/dependency closure -> section information gain -> claim
  realization -> independently checked actual Markdown/DOCX. Structural audit
  no longer reconstructs the old flat-fact prose. Synthesis version1.1.
- Generator loads YAML, rejects unresolved essential claims before block writes,
  requires DOCX baseline/Pandoc, and cannot succeed with Markdown-only fallback.
  Existing stage/central boundaries invoke shared final-document compliance.
- 185 tests PASS (141+15+8+19+2), touched Python diagnostics clean.
- Main Controller not regenerated:138 normative records ->67 propositions/49
  claims,111 unresolved contexts, two proposed editorial defects. Strict gate FAIL;
  central scoped BLOCK_DOWNSTREAM287. DB+5218 artifacts hash-checked unchanged.
- Next work is bounded interpretation of excluded approved constructions and
  complete functional explanation, not another template-only milestone. Do not
  call all gaps source damage, infer missing clauses, weaken checks or demand
  blanket reapproval. Full semantic/publication completion is NOT achieved.
- No PDFs, authority writes, normative/Covers/I/O edits or sibling STBIO_AI changes.
  Historical backup/reports remain historical; preserve all existing dirty changes.

## PREVIOUS HANDOFF - 2026-10-09 - Common Descriptive Pre-Prose Model

- Checkpoint ID: `2026-10-09-common-descriptive-pre-prose-model`; no Git save.
- Latest direction: implement `shared-descriptive-contract-v2` centrally, not
  more Main Controller parser/heading exceptions. Previous rendering is rejected.
- First opt-in model milestone implemented in `scripts/workflow_routing.py`,
  covered in existing `tests/test_descriptive_summary.py`. Reuses exact normalized
  records, meanings, propositions, dependency edges and source spans; no new authority.
- `build_descriptive_synthesis_plan` builds explicit relationship bundles before
  prose. It closes all connected edges conservatively, preserves independent
  complete clauses in partially unresolved records, blocks dependent claims and
  accounts for unmodeled source spans without blanket record suppression.
- `validate_descriptive_synthesis_plan` binds separate expected evidence/intents;
  the audit declares model-only scope. It is not independent source interpretation.
  All three acceptance statuses stay UNRESOLVED; uncertified PASS claims are blocked.
- Existing structural validator reuses `descriptive_source_model_findings`.
  Writing profiles, activation, old structure schema and runtime callers unchanged.
- Fresh tests135+9+19=163 PASS, Python diagnostics clean. No source PDF read,
  canonical write or generated specification change; real gates/hashes not rerun.
- Next: section obligations/information gain, then functional abstraction and
  realization, independent source/model/final-output and publication checks,
  artifact-only adapter/caller migration, controlled regeneration and strict gates.
  Current IPOS remains regressed; this milestone does not fix the publication.
- Preserve previous dirty changes and original STBIO_AI reference-only. Historical
  backup/reports remain where recorded below; no source rollback backup was made.

## PREVIOUS HANDOFF - 2026-10-09 09:52 - Functional Description Crosscheck

- Checkpoint ID: `2026-10-09-functional-description-crosscheck`; no Git save.
- User explicitly wants the earlier functional descriptions, not just inventory
  purpose clauses. Central parser/application/composer now restore complete passive
  initiation, guarded flag lifecycles and literal FSM/phase behavior. No legacy
  project-specific catalogue or copied bespoke summaries were activated.
- Main Controller section1.4 has six unique named groups: PPG saturation flag
  control; Elaboration FSM; Measurement initiation; Device FSM; PPG FSM; Digital ramp
  control. Section1.2 keeps its three inventory-backed responsibilities.
- GSR acquisition/processing, ADC phases, full measurement setup and an aggregate
  Main Controller FSM are NOT fully restored. Existing approved evidence has
  incomplete clauses and unsupported adapter constructions; do not call all gaps
  source damage, demand reapproval, or invent completion/architectural composition.
- Final generation09:52:42-09:52:56. Real paired overview parity,138 exact normative
  blocks/Covers, source I/O, canonical DB and5210 protected files verified unchanged.
  Tests127+9+19=155 PASS; strict gate FAIL. No full-semantic PASS claim.
- Semantic-unit section metadata now follows central IPOS application routing.
  Old backup/reports retained as historical evidence; see latest checkpoint notes.

## PREVIOUS HANDOFF - 2026-10-09 09:01 - Named Main Function List

- Checkpoint ID: `2026-10-09-main-function-list`. No Git save.
- User explicitly requested an actual main-function list with descriptions,
  anywhere appropriate. Section1.2 now has three source-bound named entries with
  separate descriptions, not one generic summary and not signal/actor headings.
- Names/descriptions derive from approved inventory Function; coordinated actions
  and parentheses remain intact. Individual units remain separate; independent
  preservation rejects losses, duplicates, changed coordination and invented context.
- Regenerated Main Controller only09:01:37-09:01:55; both formats verified. Original
  normative/history/I/O, canonical DB and5,210 protected artifacts unchanged.
- Fresh tests124+9+19=152 PASS, diagnostics clean; strict gate remains FAIL from
  unresolved source/adapter/function-abstraction work. Section1.4 still absent.
  Earlier438/774 counts are historical pre-list whole-semantic checks, not fresh PASS.
- Requested named inventory-function list is implemented. Broader internal-function
  synthesis still needs independently grounded roles and contextual abstraction.
- Local before/backup and refreshed reports under
  local_memory/checkpoints/2026-10-08-main-controller-regeneration-201105/.

## PREVIOUS HANDOFF - 2026-10-09 - Main Controller Main Functions

- Checkpoint ID: `2026-10-09-main-controller-main-functions`. No Git saves.
- Latest corrections: user wants main FUNCTIONS, not signal descriptions, in
  sections 1.2 and 1.4; fragment-derived titles such as The user are unacceptable.
- Central composer/generator now remove subject titles and list formatting in
  1.2/1.4. Final-document validator rejects extra subject-derived labels.
- Section 1.2 now explicitly summarizes the exact approved inventory Function,
  through a main_functions role and normalized/audited inventory record. MD/DOCX
  generated 2026-10-09 07:36:10-07:36:27 and semantic parity verified.
- Section 1.4 is absent, NOT resolved. Current profile predicate boundary blocks
  local-detail claims without deleting facts, guards or original normative text.
  It does not independently prove actor roles or provide functional abstraction.
- Runtime typed bridge/audits/callers are integrated for bounded IPOS only. Source
  handling remains controlled grammar; record-level spans and empty dependency graph.
- Tests 123+9+19=151 PASS; Main Controller gate FAIL, exact findings 438; central
  BLOCK_DOWNSTREAM 774. Do not blame all gaps on source truncation: unsupported
  grammar and missing abstraction remain implementation blockers.
- Original backup/reports at local_memory/checkpoints/2026-10-08-main-controller-regeneration-201105/.
  Canonical DB and 5,210 protected files unchanged. Exact 138 normative blocks,
  Covers/history/I/O preserved in MD/DOCX. One auxiliary selector report added
  relative to baseline; preserve it, do not silently remove unrelated files.
- Next genuine task: context-complete, independently validated functional
  responsibilities and organization, then 1.4 generation and strict acceptance.
  No manual derived-document rewrite, project-name rules or fallback composition.

## PREVIOUS HANDOFF - 2026-10-08 19:54:30 - Top-Down Profile Application Phase 3

- User requested completion of the controlled fixes and another local checkpoint;
  completed phase 3 only as announced. ID: `2026-10-08-top-down-profile-application-phase3`.
  No Git staging/commit/branch/push or rollback backup; preserve the dirty worktree.
- Central application policies for SRS, DRS, ARS, Digital IPOS and Analog IPOS
  now define canonical section roles, abstraction targets, domain/layer admissibility,
  detail omissions and behavior/support/clarification order. Use explicit metadata,
  not project IDs, names or keyword-based domain guesses.
- Decisions preserve supplied meanings. Unsupported/incomplete/conflicting/missing
  approval/reference assessments are unresolved; essential aspects, dependencies,
  conditions, modalities, polarity, qualifiers/results prevent detail omission.
- Application audits rerun common phase-2 integrity and compare exact inventories
  and independent expected payloads. Exclusion proposals cannot mask a bad model.
  They are not yet projected dispositions, adapter interpretation or final prose.
- Current code/tests: `scripts/workflow_routing.py`, `tests/test_descriptive_summary.py`.
  Phase checkpoint: `docs/ipos-descriptive-rendering.md`. Fresh tests: 116+9+19=144
  PASS; both Python files have no editor diagnostics.
- Existing writing profiles/fingerprints/activation/adapters/generators untouched.
  Source semantics, final prose and migration explicitly not implemented. No source
  reads, authority writes, specification regeneration or real pipeline/gate rerun.
- Earlier Digital FAIL/central251 findings and 121 distinct source gaps remain
  unresolved. Main Controller composition must remain explicit, not inferred.
- Next phase 4: intact artifact context and independently checked source assessments;
  then caller migration and real-artifact acceptance. Do not restart local parser
  exceptions, permit fallback or promote policy-valid into publication PASS.

## PREVIOUS HANDOFF - 2026-10-08 19:44:36 - Top-Down Shared Model Phase 2

- Latest user request: save current modifications in local memory and create a
  local checkpoint; do not save in Git. This save performs no staging/commit/push,
  runtime implementation, generation or new test execution.
- Checkpoint: `2026-10-08-top-down-shared-model-phase2`; active clone only. Existing
  Git base `739ec9019f0aef0092f53e86ba29f35aeff64fca` is a read-only reference.
  Preserve all dirty source, configuration, canonical database and artifact files.
- Current user direction supersedes bottom-up IPOS repairs: one centralized,
  project-agnostic structural contract, common integrity invariants and explicit
  profile-controlled hierarchy/context. No local exceptions or legacy fallback.
- Contract and actual phase boundary: `docs/ipos-descriptive-rendering.md`, current
  top-down section and shared-model implementation checkpoint. Phase 2 core lives
  in `scripts/workflow_routing.py`; tests in `tests/test_descriptive_summary.py`.
- Immutable typed spans/context/meaning/propositions/dependencies/claims/dispositions
  support composition and intransitive behavior. Checks cover linkage, exact spans,
  coverage, cycles, duplicates, scope, versions and supplied claim/model equality.
  Versioned audit preserves externally supplied expected-model comparison.
- This is model integrity ONLY: source semantic interpretation and final prose
  are explicitly `not_implemented`. Existing fact flow, adapters and generators
  are not migrated; profile runtime activation remains unchanged. No new artifacts
  or authority/snapshot changes during phase 2.
- Phase checkpoint records 136 passing tests (108 descriptive, 9 document-contract,
  19 SRS coherence), runtime diagnostics clean, known dynamic test-import warnings.
  No fresh tests/gates during this local save; do not confuse recorded results
  with a new verification or complete semantic acceptance.
- Earlier regenerated IPOS state remains blocked: 121 distinct source projection
  gaps / 251 overlapping central findings; Digital FAIL, Analog valid-empty PASS.
  Original 42 stale findings removed earlier. Existing incomplete approved source
  cannot be completed by inference; authority recovery remains separately approved.
- Next controlled phase: central roles/abstraction/essential-detail decisions by
  profile with paired fixtures, preserving frozen SRS preferences and DRS prose/table
  direction. Adapters, independent source/final validation, wiring and regeneration
  are later phases. Do not widen runtime rollout.
- User confirmed Main Controller FSM contains Device FSM and Elab FSM in the
  supplementary source. Intended description must preserve that explicit relation,
  then source-supported responsibilities; it is not already rendered or new approval.

## PREVIOUS HANDOFF - 2026-10-07 - Frozen Authority-Bounded SRS Writing Rule

- Latest request only refines, freezes and centralizes the SRS introductory/terminology writing style. No new authority, source scope, coverage selection, allocations or other-profile wording changes.
- Frozen preference: `srs-introductory-authority-bounded-v1`, immutable `SRS_INTRODUCTORY_WRITING_RULE` in `workflow_routing.py`, shared general instructions, workflow descriptive-policy guidance and SRS template. Natural concise wording is bounded by approved content; glossary/reference text cannot create coverage, capabilities, applicability, implementation or acceptance authority. Future changes require explicit authorization and a rule-version update.
- Existing SRS content audit now persists writing-rule identity/fingerprint; existing validator rejects changes. Refined Scope no longer promises blanket analog/digital/performance coverage. Category conventions and DRS/ARS/IPOS profiles/generators remain unchanged. Snapshot/history preserved; only SRS regenerated.
- Final checks: shared82 + SRS15 tests PASS (97); frozen-rule mutation, central references and skill YAML PASS; SRS generation/crosschecks, Stage3 and central coherence PASS/0 findings; Python diagnostics clean. Six prior content-review findings remain unresolved. Latest checkpoint: `2026-10-07-srs-authority-bounded-writing-rule`.

## PREVIOUS HANDOFF - 2026-10-07 - Complete SRS Introduction And Terminology

- Latest user follow-up restores Scope and every introductory 1.x/2.x subsection. Shared SRS document-content composition now covers 1.1-1.4 and 2.1-2.4 independently of requirement count; 2.5 retains the existing four DRS conventions. Glossary definitions are presentation-policy text, not project capability or requirement authority. No source-specific acronym or performance value is inferred.
- Final Markdown/DOCX/LaTeX regenerated at the same snapshot. Fifteen SRS overview/content tests, Stage3 and central coherence PASS; diagnostics clean. Existing validation checks all introductory units and their section-scoped Markdown/DOCX fidelity, including a Scope-deletion mutation. Latest checkpoint ID: `2026-10-07-srs-complete-introduction`.

- User subsequently authorized the seven deferred SRS content fixes and requested restoration of 1.3 Intended audience. Purpose/audience now render even for the empty SRS partition; the prior exclusion below is historical.
- Overview retains supported aggregate roles without caps, preserving qualifiers/modalities and auditing unsupported syntax. Four source-backed domain rows follow explanatory prose in 3.6, with separate clock/reset text; 6.4 references the table instead of repeating raw fields.
- Central `snapshot_architecture_context` and `srs_catalog_from_context` resolve snapshot-bound profile/classification and approved owning-domain evidence. Eight digital functional catalog entries; no approved analog classification. No guessing, default-digital, requirement-count or IPOS-materialization filtering.
- Explicit SRS document-content profile, normalized source records and semantic units are persisted in `descriptive_srs_content_audit.json`. Existing SRS/central validation checks introductory content, profile/provenance, catalog coverage/deduplication and section-scoped Markdown/DOCX table fidelity. Audience deletion and final-artifact mutation tests pass.
- Six review findings remain: IRQ logic/BIST Controller classification missing; PAD MUX classification conflicting; ISPU approved block context missing; voltage 3A unreliable; power note Always active 32 10.4 unreadable. No invented approval. Gate success is not review closure.
- SRS MD/DOCX/LaTeX regenerated at the unchanged snapshot/history. Generation/crosschecks, final Stage3, central coherence and source guard PASS; Python diagnostics clean. Shared82/overview15/catalog1/history8 tests passed during content repair; final audience renderer test passed. DRS/ARS/IPOS generators untouched; no full pipeline rerun or Word visual inspection.

## PREVIOUS HANDOFF - 2026-10-07 14:46:14 - Shared Descriptive Profiles

- Latest approved task is the shared-contract plan, not the earlier SRS content-repair proposal. No Purpose/catalog/power-table repair or DRS/ARS/IPOS activation was authorized or implemented.
- Shared runtime APIs in `scripts/workflow_routing.py`: `descriptive_profile`, `descriptive_evidence_findings`, `descriptive_fact_findings`, `aggregate_descriptive_facts`, `run_descriptive_flow`, `validate_descriptive_flow`. Profiles explicitly declare eligibility, owner/domain/layer, adapter/topic/detail controls and activation; no SRS restrictions leak into generic policy.
- Runtime profile registry is immutable. SRS is active; DRS/ARS/IPOS are disabled extension hooks. Their policy tests are not generator adoption. Later adapters must use existing normalized source records/semantic units and existing approved context, not create authority or copied selection/composition algorithms.
- SRS projection and persisted audit now carry generic profile/materialization linkage and use the shared flow/checker. Existing final MD/DOCX checks, Stage3 and central authority boundaries remain intact.
- Results: shared/legacy82 + SRS15 + document contracts7 + snapshot/history8 =112 PASS; guard clean; generator/crosschecks, Stage3 and central PASS/0 findings. All52 inactive stage4/5/6/7 artifact hashes unchanged. Snapshot and SRS history unchanged; same approved counts/partitions.
- Policies, skill, README/checkpoint/manifest aligned. Preserve dirty worktree and original reference project. No commit, new snapshot, approval/allocation/normative changes, source-spec reads, GUI/SysML edits or Word visual-layout certification. Adapter semantic coverage remains bounded.

## PREVIOUS HANDOFF - 2026-10-07 12:13:32 - SRS Fact-To-Prose

Approved SRS-first implementation is complete within bounded deterministic adapter coverage. See the newest checkpoint and README SRS rollout entry; retain the older restore entry below for environment, authority and historical work.

- Reusable fact/profile/paragraph core and final persisted audit checker live in `scripts/workflow_routing.py`; SRS audit schema extension lives in `scripts/run_srs_gen_spec_agent.py`.
- Preserve modal strength, polarity, alternatives, conditions, operating mode, raw storage, averaging configuration and exact contributors. Do not replace parser gaps with invented positive capabilities. General policy is project-agnostic; SRS implementation-detail exclusions do not apply automatically to IPOS same-block refinement.
- Updated policy/template/skill plus tests: `test_descriptive_summary.py` (78 PASS), `test_srs_integrity_policy.py -k srs_overview` (15 PASS), `test_generator_snapshot_binding.py` (8 PASS). Guard, generation/crosschecks, Stage 3 gate and central coherence PASS / 0 findings.
- Final SRS Markdown/DOCX/LaTeX and audit regenerated only at `snap-b2e8101b00dc6909feaed885`; no new approvals, allocation or source authority. SRS history unchanged: 1.1 / 2026-10-06 / Alessandro Lucio IANNUZZI. Approved partition counts unchanged (0/0/55/259/0).
- Audit has 20 fact-contributor rows and 4 conservative projection-gap flags; review them alongside separately rendered projections before asserting omitted source meaning. Token checks do not prove complete semantics. No Word visual inspection, full pipeline rerun or cross-project certification.
- DRS/ARS/IPOS migration remains deferred; reuse the core with explicit document-specific profiles, not a separate algorithm or copied SRS restrictions. Leave unrelated prior defects and dirty files intact. No commit/branch/staging authorized.
- Existing DOCX smart apostrophes are normalized during sentence checks. Do not weaken qualifier/content checks to bypass rendering differences.

## RESTORE CHECKPOINT - 2026-10-06 16:35:30 - Completed Fixes And Snapshot History

This is the historical pre-SRS restart entry. It supersedes older conflicting dates, hashes,
stage names, folder/Git claims and pending-fix notes in the historical entries
below. Active clone: `C:/Users/iannuzza/LOCAL_PROJ/Github_copilot_proj/Deterministic_Reqs_workflow`.
Original `../STBIO_AI` is a separate reference project; do not edit it.
This clone is a Git repository with a dirty worktree. Do not revert existing
changes, stage files, commit or create branches without user authorization.
The local checkpoint is documentation of saved working files, not a rollback backup.

### Authority And Environment
- Approved snapshot: `snap-b2e8101b00dc6909feaed885`; project ID: `STBIO`.
- Canonical authority: `data/canonical/canonical_store.sqlite`.
- Approved allocation: 314 rows; SRS 0, ARS 0, DRS 55, Digital IPOS 259,
  Analog IPOS 0. Empty approved partitions remain valid-empty.
- Verified interpreter: `C:/Users/syslocadm1906/AppData/Local/Programs/Python/Python311/python.exe`.
- Terminal working directories can still point to the original STBIO_AI.
  Set the working directory to this clone before relative commands.
- Stage 2+ is artifact-only. Preserve approvals, immutable snapshot selection,
  workbook synchronization, exact requirement text and ownership/allocation authority.

### Completed Fixes
1. Clone portability: `scripts/repo_paths.py` resolves repository-relative
   paths and legacy OCR addresses against the active clone. VS Code tasks use
   the selected interpreter. Prior focused portability tests: 157 PASS.
2. Stage 1 tagged extraction: stop non-terminated bodies at the next configured
   ID or enclosing section boundary; retain cross-page headers, child sections
   and normative numbered content. Recovery: 271 rows / 191 source IDs,
   9 focused tests PASS, Stage 1.4-1.7 PASS and RAG failure count 0.
3. GUI lifecycle: actual running executable stage is green; failed stage is red
   and retained after run completion/redraw. CLI output is unbuffered; lifecycle
   matching includes stages 0-7 and 2a. Standalone Analog IPOS sets stage 7.
4. GUI reports: validation reports open in a built-in read-only text viewer;
   diagnostic/report text is selectable and supports Ctrl+C/right-click Copy.
5. Workflow labels: `fit_workflow_label` scales compact fonts with zoom and
   shrinks using actual Canvas bounds. Both diagram views keep text inside boxes
   without changing dimensions, colors or click behavior. All 15 supported zoom
   steps (0.6-2.0) and three Tk display scales tested; GUI suite 46 PASS.
6. Operational fingerprint: exclude only `canonical_id` and candidate-only
   `lineage_candidate_parent_req_ids` from `downstream_contract_fingerprint`.
   Candidate audit/review evidence is preserved; actual approved lineage,
   allocation, ownership and metadata remain hashed. Focused coherence tests
   19 PASS, including stale-hash rejection for real approved-contract changes.
   Operational hash: `8d22eb86b9a584c32e1fedacf6d98a199b8f93896143054eb1c8b2075b0ea372`.
   SRS and final SysML refreshed once at the same approved snapshot; Stage 3 gate
   and full coherence PASS. Selected snapshot/mapping-row digest stayed
   `a218609a9ab755559e798a050b9400c964760bfe4cf81f1f144fbd09aa6db172`.
7. DRS recovery: the old renderer changed the protected Version history date
   from 2026-10-01 to 2026-10-06 at unchanged version 1.1 / same snapshot.
   Failed generation also left stale contract hashes, blocking ordinary reruns.
   Explicit existing `--regenerate-downstream` repaired only DRS-derived outputs.
   DRS generation/crosscheck PASS (55 rows); Stage 5 gate PASS at 15:47:22;
   central coherence PASS with 0 findings. Protected baseline was not refreshed.
8. FINAL USER RULE FOR ALL SPECIFICATIONS: append one version-history row only
   when the approved snapshot changes. Increment major.minor to major.(minor+1),
   preserve all previous rows in order, and record the new snapshot date/author.
   SAME SNAPSHOT: do not change any history row, date, author or version.
   Earlier requests for a row on every run are superseded. Shared helper:
   `document_version_history_markdown` in `scripts/workflow_routing.py`, used by
   SRS, ARS, DRS, Digital IPOS and Analog IPOS. Version lookup uses the last row.
   Current title/DOCX authorship is checked independently of historical authors.
   DRS permits append-only history, protects baseline rows, and leaves current
   snapshot approval/coherence to the central resolver/validator rather than
   equating the current snapshot with the historical baseline snapshot.

### Latest Verification And Limits
- Snapshot-history suite: 8 PASS; DRS contract suite: 8 PASS; shared descriptive
  suite: 74 PASS. Total for the final history change: 90 PASS.
- Latest central downstream coherence: PASS / 0 findings; generation allowed.
- Stage 2+ source-independence guard: exit 0.
- No specifications or approvals regenerated during the final shared-history edit.
- New-snapshot history is verified with synthetic tests, not with a newly approved
  production snapshot. Do not create a snapshot just to exercise metadata.
- No new Stage 6/7 execution or complete forward pipeline after the final edits.
- Remaining unrelated defect: `scripts/run_drs_gen_spec_agent.py`,
  `_is_non_normative_table_row`, contains `return text` although `text` is undefined.
  Do not describe this as fixed. Obtain user authorization before repairing it.
- Editor reports import-resolution warnings for the dynamic scripts-path test
  imports; runtime tests import successfully with the verified interpreter.
- Candidate mapping persistence/resolver risks were investigated but deliberately
  not changed; do not expand into approval or frozen-mapping refactors unasked.
- Existing unrelated project-specific SysML/lexical logic remains. The entire
  engine has not been certified project-agnostic.

### Resume Commands
Run from the active clone, not the original project:

```powershell
$py = 'C:\Users\syslocadm1906\AppData\Local\Programs\Python\Python311\python.exe'
& $py -m unittest discover -s tests -p test_generator_snapshot_binding.py -v
& $py -m unittest discover -s tests -p test_drs_template_contract.py -v
& $py -m unittest discover -s tests -p test_descriptive_summary.py
& $py -m unittest discover -s tests -p test_final_polish.py -v
& $py -m unittest discover -s tests -p test_srs_downstream_coherence.py -v
& $py scripts/validate_downstream_coherence.py --snapshot-id snap-b2e8101b00dc6909feaed885
& $py scripts/guard_stage2_plus_spec_independence.py --quiet
```

Only when regeneration is requested and central findings are exclusively
repairable DRS-local output findings:

```powershell
& $py scripts/run_drs_gen_spec_agent.py --snapshot-id snap-b2e8101b00dc6909feaed885 --regenerate-downstream
& $py scripts/validate_stage5_drs_gate.py --snapshot-id snap-b2e8101b00dc6909feaed885
& $py scripts/validate_downstream_coherence.py --snapshot-id snap-b2e8101b00dc6909feaed885
```

Restore prompt: "Read the newest 2026-10-06 checkpoint in
local_memory/checkpoint.md, chat_handoff.md and project_activity_log.md.
Work only in Deterministic_Reqs_workflow; preserve the dirty worktree and approved
snapshot snap-b2e8101b00dc6909feaed885. Keep history unchanged on same-snapshot
reruns; append only for a new approved snapshot across all specification types.
Review the remaining undefined-text DRS issue, but do not fix or regenerate
unrelated surfaces without authorization. First acknowledge the checkpoint
and the user's next request; do not automatically rerun the pipeline."

## RESTORE CHECKPOINT - 2026-10-05 - System Traceability

Approved snapshot remains `snap-b2e8101b00dc6909feaed885`. No new approval,
canonical snapshot, Stage 0-7 regeneration, or source-authority change is
claimed. Traceability GUI/report improvements are documented in `README.md`
under "System Traceability (2026-10-05)".

Traceability Reports menu now exports the Stage 1 Primary catalog and the
integrated Primary + Supplementary catalog to XLSX, opens either report in
Excel on successful GUI generation, and labels All levels as including
generated requirements. The integrated XLSX has `source_type` in column D;
classification compares `source_spec` provenance with the Primary specification
from the Stage 1 OCR index before Primary-ID membership, allowing populated
Primary provenance and reused IDs across projects. Stage 1 CSV catalogs
are derived, explicitly labeled non-canonical in report metadata; the
inclusive workbook still uses approved snapshot lineage. Current catalog
counts: Primary 271; integrated 191 Primary + 123 Supplementary. The existing
inclusive workbook has 314 imported + 314 generated rows.

System Traceability Diagram now shows approved Primary-to-Supplementary target
coverage in the Supplementary box and table only when the link exists. Current
example: `dds_stbio1.pdf` -> `IPOS_MAIN_CTRL.pdf`, 123 / 123 (100.0%). Table
rows and diagram blocks/arrows select each other; arrow clicks select their
target row. Node IDs are carried as explicit canvas tags, not parsed from
arrow IDs. Unlinked Supplementary nodes do not invent coverage.

Project-agnostic audit: the changed classification, link matching, and GUI
selection paths use configured/catalog provenance and payload IDs, not STBIO
requirement IDs or names. The entire GUI/validator is NOT fully project-agnostic:
older SysML/architecture code still contains STBIO-specific paths and names.
Do not generalize this checkpoint to a cross-project integration test.
`README.md` now has one step-by-step list matching the nine executable CLI
keys `0, 1, 2, 2a, 3, 4, 5, 6, 7`; S2B-S2H GUI review/merge/snapshot labels
are not additional CLI runner stages. The duplicate workflow table and stage
descriptions were removed. The explicit GUI Refresh clears selection, while
normal redraws preserve it.
The README step-by-step now explicitly includes two non-CLI-stage SysML
phases: architecture `.sysml` generation and structural review after Stage 2A
before Stage 3, and `workflow_cli.py final-sysml` after Stage 7 for the complete
snapshot-bound model, structural review, and downstream coherence validation.
The nine-key CLI run does not execute the final phase automatically.

Verification on 2026-10-05: `python.exe -m unittest
tests.test_srs_downstream_coherence` 16 PASS; changed report/GUI/validator
modules compile and show no diagnostics. A wider 58-test run had two unrelated
failures: `test_report_sheet_has_filter_freeze_pane_and_table` expects an
`auto_filter.ref` even when the workbook uses an Excel table, and
`test_snapshot_report_is_derived_and_records_provenance` builds a snapshot
without required approved mappings. These were not changed or repaired.
There was no live manual GUI click-through; bidirectional highlighting was
validated with a headless canvas/tree test. This folder is not a Git repo;
this checkpoint is a local-memory restore point, not a commit.

Restore prompt: "Read the newest System Traceability entries in
`local_memory/chat_handoff.md`, `local_memory/checkpoint.md`, and `README.md`.
Use the current approved snapshot; preserve catalog-vs-canonical authority,
conditional source-to-source coverage, and bidirectional table/diagram
selection. Rerun the 16 focused tests before modifying this surface."

## RESTORE CHECKPOINT - 2026-10-01 - Current SRS System Overview PASS

Current approved snapshot: `snap-b2e8101b00dc6909feaed885`.

The latest authorized work is SRS-only. The SRS `System Overview` was
regenerated from approved SRS authority, Stage 1 descriptive evidence and
approved Stage 2/interface artifacts. It now uses the requested `3.1-3.7`
structure with system identity, capabilities, aggregated domains, boundary
narrative/catalog, operating modes, power overview and engineering scope
boundaries. Candidates rejected only for `topic output limit` were reconsidered;
raw normative, block-local, register/address/port/signal and malformed OCR/table
fragments remain excluded. No DRS/ARS/IPOS authority or output was used.

Latest checks: SRS generation, Markdown-to-LaTeX, SRS crosscheck, LaTeX
crosscheck, independent System Overview validator and Stage 3 SRS gate PASS.
The last full Stage 0-7 validation before the final SRS-only edits was PASS;
do not claim a full rerun after the last renderer changes until it is run again.

SRS fingerprints: Markdown
`A9019D4914F84D379E5B82FDD1FC7BC2CABE321D1807BB9600E41B84CBA79A90`, traceability
`825EB29B1366A9CCC2A5B2B077045767A5F9F62C3065AF2919E3FB38D1A98DBE`, descriptive
audit `E6172A89546C47F6CE8761B2978E77D269D02A9EFC8D2AA266E73E70FFE20557`.
DOCX regenerated at `17:44:08`; its current hash was not captured because Word
held the file open.

Restore prompt: "Read the newest SRS checkpoint in
`local_memory/checkpoint.md`, this handoff, and
`local_memory/project_activity_log.md`. Keep snapshot
`snap-b2e8101b00dc6909feaed885`. Preserve the audit-backed SRS 3.1-3.7
projection, system-level scope and descriptive/normative separation. Do not
extend the rollout to ARS, DRS or IPOS without authorization."

## RESTORE CHECKPOINT - 2026-10-01 - DRS Descriptive Evidence And Readability PASS

Current snapshot is `snap-b2e8101b00dc6909feaed885`. DRS descriptions now use
Stage 1 OCR overview/block evidence with source provenance, continuation/TOC
filtering, and explicit-subject ownership. Descriptive evidence is not
normative traceability and does not alter requirements or `Covers`. The latest
audit check retained 5 overview records, 6 block-source descriptions, and 0
overview rejects. DRS has 55 requirements (13 mapped, 42 unassigned).

The generated Top Level Overview is split into paragraphs of at most two
sentences. Latest generator and crosscheck PASS; descriptive tests 74 PASS.
Stage 5 and central downstream coherence passed in the preceding rollout but
were not rerun after this formatting-only update. Do not describe them as part
of the latest run. No SRS/ARS/IPOS output or approved snapshot changed.

The workflow GUI/deck update documents Stage 1 descriptive evidence, parallel
specification generation, and approved IPOS lineage; the 19-slide deck has the
updated traceability diagram on slide 14. GUI check passed (20 nodes, 24 edges,
10 selectable nodes). Preserve the baseline-locked section 4.1 ISPU role; its
`need clarification` text is intentionally unchanged pending authorization.

Current SHA-256: DRS Markdown
`e1a39bd4bb0bccd7ccae4e0148ec0125afe7852f72cd57804278f1e0f2f0dfde`, DOCX
`89d4c15ab6161bae715d99cb79c1aa38bb009af2e98b3b883be66555b01c8681`, audit
`585d9cbdc206aaafa752fa70c9b3671b4f644b3aa3a99635e1caa8a26dfd2452`, trace
matrix `d8132195d71c7cbe8fac899dda5263181d7954589b8b844478cc7dd51d54b93c`,
workflow PPTX `b3a952c6cbd6fb49d4c3561b40614e202b71b9c1c02da5e0d76e532e994ef635`.

Restore prompt: "Read the newest DRS entries in `local_memory/checkpoint.md`,
`local_memory/chat_handoff.md`, and `local_memory/project_activity_log.md`.
Keep snapshot `snap-b2e8101b00dc6909feaed885`; preserve descriptive/normative
separation and Stage 2+ artifact-only source boundaries. The latest formatting
run passed DRS generation/crosscheck and 74 descriptive tests; the separate
Stage 5 and central coherence gates were not rerun after it. Do not change the
section 4.1 ISPU preservation baseline without explicit authorization."

## RESTORE CHECKPOINT - 2026-10-01 - DRS Conventions In Section 2.1

The DRS template now defines the four YAML conventions under `2.1 Conventions`,
between `2. Definitions and terminology` and section 3. The generator renders
the literal definitions there with numbered heading levels; Table 6 remains the
separate ID-family table in document control. The shared Markdown/DOCX contract,
TOC and internal index enforce this placement and reject the former placement
after Table 2. Focused contract tests: 7 PASS. DRS generation, crosscheck, Stage 5
and downstream coherence: PASS. Word 16.0 opened the regenerated DOCX with
`OpenAndRepair=False`; 42 tables were available and the file hash remained
unchanged. Snapshot remains `snap-b2e8101b00dc6909feaed885`; only DRS was
regenerated.

## RESTORE CHECKPOINT - 2026-10-01 - DRS Opens In Word Without Repair

The final DRS DOCX was rejected by Word 16.0 before this fix. The shared
formatter reserialized `docProps/core.xml` without preserving the `dcterms`
namespace prefix required by date `xsi:type` attributes. Corrected in
`scripts/workflow_routing.py` with a namespace regression in
`tests/test_docx_layout.py`. Only the DRS DOCX was re-exported; its final hash
is `67737877a7316512eb329b81177d59762a7ed99ee1e0182a4eebbd62f957933d`.
Word opened it read-only with `OpenAndRepair=False`, macros disabled; 42 tables
were available, no save occurred, and the hash remained unchanged. Crosscheck,
Stage 5 and central coherence PASS; snapshot, Markdown, CSVs and DB unchanged.
Evidence and the updated contract metadata are in the latest descriptive
baseline entry and `logs/drs_word_open_verification_20261001.json`. The old
Word-readability caveat and hashes below refer to the pre-fix document.

## RESTORE CHECKPOINT - 2026-10-01 - Executable DRS Template Pilot PASS

The DRS template is now an executed version-1 YAML document contract, subordinate to
General Rules and separate from approved snapshot technical authority. Generator,
crosscheck, Stage 5 gate and central coherence enforce the shared contract on final
Markdown/DOCX. Conventions follows Reference documents; ID conventions and every
existing table remain. TOC/index entries are preserved and extended; section 6.4 is
now correctly inside section 6. Behavior precedes tables and targeted clarification.

Only DRS regenerated at `snap-b2e8101b00dc6909feaed885`. 87 tests PASS; DRS generation,
crosscheck, Stage 5 and central coherence PASS (zero findings). 291 protected files,
55 authored requirement bodies/Covers and the existing CSV audits/traceability are
unchanged. Canonical DB comparison across 24 tables shows only derived allocation
`created_at` updates. No SRS/ARS/IPOS regeneration or architectural reapproval.

Current hashes and maintenance instructions are in the newest section of
`docs/drs-descriptive-baseline.md` and `artifacts/stage5_drs/drs_document_contract.json`.
Older hashes below are historical. Keep `drs_preservation_baseline.json` immutable;
new snapshot/table changes require an explicit reviewed baseline, not automatic refresh.
Word opening without repair remains unverified. Do not describe this as a full-flow run.

## RESTORE CHECKPOINT - 2026-10-01 - DRS Behavior-First Cleanup PASS

Current snapshot remains `snap-b2e8101b00dc6909feaed885`. DRS-only cleanup
replaces evidence/path/endpoint counts and audit-shaped section prose with
shared deterministic role and relationship summaries. General Rules, the
stage-gate skill and orchestrator guidance require independent final Markdown
and DOCX prose checks through the existing central validator. Review block
names were not added as shared policy cases. Scope, evidence admission,
section mapping, provenance, I/O and block boundaries are unchanged.

DRS generation/crosscheck and Stage 5 gate PASS; 73 descriptive tests PASS;
central downstream coherence PASS with zero findings. Supporting tables,
section 9 onward and provenance/traceability CSVs match the pre-cleanup baseline.
SRS/ARS/IPOS were not regenerated. The existing generator refresh changed only
allocation `created_at` values in the DB comparison around the final run;
do not claim canonical DB byte identity. No requirement, mapping, allocation
value, or snapshot change was found in that comparison.

Current DRS SHA-256: MD `58942716910e70c7da7bba8762a8888575f4315548c8e08c5817e175586d7d88`;
DOCX `990f0e9be10b0472d7ed9e074cdbbe78c9ae2be2ef583fa565d694fe46639ebf`.
Full section before/after, residual evidence gaps and sections outside the
prose contract are in `docs/drs-descriptive-baseline.md`. Older hashes below
are historical. Preserve unresolved processing, arbitration, timing, CDC/RDC,
reset-release and OCR boundaries; do not infer missing implementation.

## RESTORE CHECKPOINT - 2026-09-30 - DRS Section-Level Synthesis PASS

This entry supersedes earlier entries that call the prior DRS hashes current.
Approved snapshot remains `snap-b2e8101b00dc6909feaed885`. The DRS-only
pilot now groups approved exchanges by section theme in 3, 3.1, 4.2-4.7 and
PMU/domain-control prose; all 12 approved concrete digital blocks keep their
own named 3.1 paragraphs. No non-block endpoint was promoted to a block.
Section 4.6 retains eight PMU-source routes with frequencies and gating, nine
approved reset outputs and the corroborated Main Controller reset connection;
4.7 retains all 11 routes. Broader destination-block coverage, incomplete
clock endpoints and OCR spelling, CDC/RDC, reset-release, priority, flow
control, and measured performance remain `need clarification` as applicable.
Section 7 was not rewritten. No authority, I/O ownership, SRS/ARS/IPOS, or
approved DB changes were made. See `docs/drs-descriptive-baseline.md` for
section-by-section before/after and residual weak areas. Current Markdown
SHA-256 is `5889DCC4125F2E9568004A095C1A2D1A7517E4B1FDDBAD212517ED13CD500E98`;
DOCX SHA-256 is `DEAD4854966F178422862F42B3B787BEF65086910684C32055BBBCC42DB8A69C`.
DRS generation/crosscheck PASS (55 requirements), 71 focused tests PASS,
Stage 5 gate PASS, downstream coherence PASS (0 findings).

## RESTORE CHECKPOINT - 2026-09-30 - DRS Shared Sections, Reset, And Clock-Gating Controls PASS

Current approved snapshot remains `snap-b2e8101b00dc6909feaed885`; no new
snapshot or authority changes were made. DRS-only work is complete and
regenerated in Markdown and DOCX (55 authored requirements):

- DRS 3.1 now combines approved arbitration/control and shared-resource
  descriptive topics. DRS 4.2 covers approved resource ownership, register/
  memory access roles and exchanges, reset/boot and power/clock context, with
  explicit `need clarification` for unsupported policies/facets. No generic
  arbitration, backpressure, priority, latency, or bandwidth behavior is
  invented. Non-block interaction endpoints remain labels, not blocks.
- DRS 4.6 lists eight supported PMU-source clock routes, their frequency and
  gating values, nine approved PMU reset outputs with source-page provenance,
  and the OCR/port-corroborated `DDS_STBIO1_2054` route:
  `PMU.resetn_32k_main_ctrl -> Main Controller.i_rstn_sync_32`.
- Gated routes now retain approved Boolean expressions in both sections 4.6
  and 4.7. Markdown escapes `|` so the expression stays in one cell; DOCX was
  checked to retain all five columns and each expression. OCR-split tokens
  remain verbatim and carry `signal spelling: need clarification`; no signal
  names or gate logic are silently repaired. `DDS_STBIO1_2024` route endpoints
  remain unclear, independently of its retained gating expression.
- Shared DRS validation checks the rows against the pinned snapshot in
  Markdown and DOCX. Tests include altered-gate mutation rejection.
  `.github/copilot-instructions.md` already required preserving the source
  gating column; it was not changed in the clock-expression pass.
- Only DRS outputs were regenerated. No SRS/ARS/IPOS outputs, Stage 1/2
  evidence, canonical DB, allocation, or snapshot authority were changed.

Current DRS hashes (SHA-256): Markdown
`8137106AB19277AAADAE24C82BCB1595C87F20CDC805A71DBD166B6C6F23C861`, DOCX
`A09D9CE68C6405F9601EC0E0E9BF689F751E0A7C6141F150A779CD9B7F3263A3`.
Baseline and prior hashes: `docs/drs-descriptive-baseline.md`.

Verification: `tests/test_descriptive_summary.py` 70 PASS; DRS generation and
crosscheck PASS; Stage 5 DRS gate PASS; central downstream coherence PASS
(0 findings). The unchanged traceability matrix has 55 DRS rows. No full S0-
Stage 7 run is claimed.

Remaining clarification: OCR signal spelling on gating expressions; source
and target endpoints for `DDS_STBIO1_2024`; exact gating control interpretation
where OCR spelling is ambiguous; reset-release/synchronization mechanisms,
CDC/RDC behavior, interrupt response/latency, arbitration priority, concurrent
access ordering, flow control/backpressure, and bandwidth constraints where
approved evidence does not specify them.

Replay from workspace root:
```powershell
python -B -m unittest discover -s STBIO_AI/tests -p test_descriptive_summary.py
python -B STBIO_AI/scripts/run_drs_gen_spec_agent.py --snapshot-id snap-b2e8101b00dc6909feaed885 --regenerate-downstream
python -B STBIO_AI/scripts/validate_stage5_drs_gate.py --snapshot-id snap-b2e8101b00dc6909feaed885
python -B STBIO_AI/scripts/validate_downstream_coherence.py --snapshot-id snap-b2e8101b00dc6909feaed885
```

Restore prompt: "Read this newest handoff, `local_memory/checkpoint.md`,
`local_memory/project_activity_log.md`, and `docs/drs-descriptive-baseline.md`.
Continue only within the authorized DRS scope and pinned snapshot. Preserve
approved gating expressions verbatim, mark OCR-split signal spelling and the
`DDS_STBIO1_2024` endpoints as uncertain, and do not change authority or other
specifications without separate authorization."

## RESTORE CHECKPOINT - 2026-09-29 - DRS Introductory Rollout PASS

The current approved snapshot remains `snap-b2e8101b00dc6909feaed885`.
Introductory DRS prose and integration tables are now populated from existing
top-digital evidence, audited, and checked in Markdown/DOCX. `docs/drs-descriptive-baseline.md`
records the current output hashes and before/after; its earlier frozen hashes
are historical. Focused tests 63 PASS, DRS generation/crosscheck PASS, Stage 5
gate PASS, central downstream coherence PASS (0 findings). Digital block I/O
tables and SRS/ARS outputs remain unchanged. Do not infer new blocks from
integration endpoints or widen authority without a separate decision.

## RESTORE CHECKPOINT - 2026-09-29 - IPOS And DRS Descriptive Baseline

Current authority remains immutable snapshot `snap-b2e8101b00dc6909feaed885`.
The shared natural-prose quality contract is validated for IPOS and the
DRS-only pilot. The DRS baseline, verified Markdown/DOCX/audit/traceability and
report SHA-256 fingerprints, 62 focused test results, Stage 5 and central PASS
results, and replay commands are in `docs/drs-descriptive-baseline.md`. The
open DOCX was read and hashed via Python when `Get-FileHash` was blocked; no
regeneration was needed to complete the byte fingerprint.
Earlier pilot-only and IPOS-only restore entries below are historical.

SRS and ARS keep their existing rendered output and literal function checks;
a separate pilot decision is required for each rollout. Preserve existing
approved inputs, DRS inventory-function provenance and owner-scoped I/O
tables, and the previous IPOS global PASS baseline. No S0-Stage 7 rerun.

Restore prompt: "Read the newest handoff and checkpoint plus
`docs/drs-descriptive-baseline.md` and `docs/ipos-descriptive-rendering.md`.
Keep snapshot `snap-b2e8101b00dc6909feaed885`, verify fingerprints before
rebaselining, and do not change SRS or ARS without a separate pilot decision."

## RESTORE CHECKPOINT - 2026-09-29 - Global IPOS Natural-Prose Rollout PASS

Current authority: approved immutable snapshot `snap-b2e8101b00dc6909feaed885`. This entry supersedes the blocked rollout and frozen-pilot instructions below; those entries remain historical, not current execution constraints. The user explicitly authorized regeneration of the remaining Main Controller, Pad Mux, and Regmap Digital IPOS documents under the same shared 1.1/1.2 natural-prose contract used for the other five blocks. The Main Controller pilot hashes in `docs/ipos-descriptive-rendering.md` are historical; its current Markdown and audit hashes are recorded there.

- Shared implementation: `scripts/workflow_routing.py` composes inventory-bounded natural technical prose for `1.1 Functionality` and `1.2 Supported functions and scope` and independently rejects `approved`/template/process language in final output. It preserves admitted same-block evidence, deterministic grouping, suppression decisions, contributor provenance, and the approved candidate universe. The generic register-map compound fix prevents the truncated `-map controls` input description.
- Shared governance: `.github/copilot-instructions.md` (General Rules), `.github/agents/workflow-orchestrator.agent.md`, and `.github/skills/workflow-stage-gate/SKILL.md` require the same rule for future Digital/Analog IPOS projects. Stage-local IPOS gates and the central `scripts/validate_downstream_coherence.py` use the same descriptive validator and final Markdown/DOCX materialization chain. No new authority sources, block-specific rendering branches, Stage 2a edits, or changes to authored requirements.
- Scope of this final rollout: regenerate only Main Controller, Pad Mux, and Regmap at the same snapshot; the five previously repaired blocks remain in place. Full Digital gate PASS (259 requirements, 8 blocks), Analog gate PASS valid-empty (0/0), full downstream coherence PASS (0 findings). `tests/test_descriptive_summary.py`: 60/60 PASS; `test_ipos_source_port_coverage.py`: 2/2 PASS in the preceding verification. No whole-workflow/Stage 0-7 run is claimed.
- See `docs/ipos-descriptive-rendering.md` for before/after, old and new Main Controller hashes, policy/rollout decision, and validation. The six weak-summary findings and later six mismatch findings in older entries were resolved; do not present them as current failures.

Restore prompt: "Read the newest sections of `STBIO_AI/local_memory/chat_handoff.md`, `STBIO_AI/local_memory/checkpoint.md`, and `STBIO_AI/local_memory/project_activity_log.md` plus `STBIO_AI/docs/ipos-descriptive-rendering.md`. Use snapshot `snap-b2e8101b00dc6909feaed885` and the shared project-agnostic natural-prose validator. Main Controller pilot hashes are historical, and the current full Digital/Analog IPOS gates and full downstream coherence PASS. Do not reopen Stage 2a, widen authority, or reintroduce governance prose into 1.1/1.2."

## RESTORE CHECKPOINT - 2026-09-29 - Shared IPOS Rollout, Quality Gate Blocked

Newest user authorization supersedes the pilot-only rollout restriction below: apply the shared `1.2` descriptive rendering/validation contract to all IPOS blocks at snapshot `snap-b2e8101b00dc6909feaed885`, with no new authority inputs or block-specific logic. Main Controller's hash-pinned pilot baseline in `docs/ipos-descriptive-rendering.md` remains historical.

- `scripts/workflow_routing.py` owns the common approved snapshot candidate projection, composer, and quality validator. Generation, both IPOS gates, and `scripts/validate_downstream_coherence.py` now pass the same complete approved snapshot candidate set; this fixed all-block audit and normalized-record parity without changing Stage 2a or source approval.
- Full Digital regeneration completed for eight blocks; Analog regeneration completed valid-empty (0 requirements, 0 blocks). Focused tests: 57 PASS. Analog full gate: PASS. Digital full gate: FAIL at ADSP for descriptive quality. Full downstream coherence: `BLOCK_DOWNSTREAM`, six quality findings across five Digital blocks: ADSP (two), I2C_SPI_AHB, PMU, Sensor-Hub, Smart FIFO. Details are in `docs/ipos-descriptive-rendering.md`.
- Main Controller, PAD MUX, and Regmap have no downstream descriptive findings. Do not report the Digital IPOS gate or full downstream coherence as passing. The gate failures are intentional until source-backed presentation repairs; do not suppress findings or introduce new authority inputs. Analog remains valid-empty.
- This shared rollout is authorized, but the frozen Main Controller pilot is still a historical reference; the previous pilot-only restore instruction below no longer controls regeneration scope.

Next-session prompt: "Load this newest handoff, `local_memory/checkpoint.md`, and `docs/ipos-descriptive-rendering.md`. Preserve the shared approved-snapshot candidate projection and project-agnostic validator. The Digital gate and downstream coherence remain blocked by five named blocks; repair their summaries from accepted evidence only, then rerun focused tests, full Digital/Analog gates, and full downstream coherence."

## RESTORE CHECKPOINT - 2026-09-29 - Frozen Main Controller IPOS 1.2 Pilot

Latest request completed: freeze the final Main Controller `1.2 Supported functions and scope` pilot, centralize its materialization/validation rule in shared governance, and do not roll out to other blocks yet. This is a local-memory checkpoint, not a git commit.

Current verified state:
- Approved immutable snapshot: `snap-b2e8101b00dc6909feaed885`. Only Digital IPOS Main Controller was regenerated for the final cleanup; Stage 2a, candidate universe, allocation, source-spec ingestion, and authored requirements were not changed.
- `scripts/workflow_routing.py` still owns the shared composer/validator. Final 1.2 materialization has role-first openings, normalized FSM headings, source-bounded condition/timing language, no redundant ADC/FIFO self-interactions, and a standalone-quality check rejecting raw headings/incomplete action fragments.
- Approved PPG ALC completion handoff (`IPOS_STBIO1_MAIN_CONTROLLER_099`) merges into `PPG FSM`; it is not standalone. The ordered elaboration transition and ADC clock enable also merge with their owning functions. Soft-reset (`DDS_STBIO1_1114`) and chopper-clock (`IPOS_STBIO1_MAIN_CONTROLLER_077`) candidates remain accepted evidence but `suppressed_atomic` in the output audit and normalized materialization ledger.
- `ELAB FSM` is role-first and grounded in the existing accepted snapshot requirements. The separate descriptive sentence beginning `The second FSM called Elab_FSM, is in charge of` occurs in supplementary source OCR outside the approved requirement-candidate input; it was not added or promoted in this pilot. Do not reread source specs in Stage 2+ or silently treat descriptive source text as normative evidence.
- Current Main Controller 1.2: 12 function bullets; accepted candidates comprise 52 merged, 4 standalone, 2 suppressed atomic. The baseline, Markdown/audit SHA-256 fingerprints, snapshot, and scoped commands are recorded in `docs/ipos-descriptive-rendering.md`.
- Project-agnostic rendering/validation guidance is in `.github/skills/workflow-stage-gate/SKILL.md`. Rollout is restricted by governance and `--block main-controller` commands, **not** by a runtime feature gate: shared code can affect other blocks on future broad regeneration. Obtain a separate rollout decision before any other block is regenerated or approved under this pilot rule.

Files intentionally edited during the pilot: `scripts/workflow_routing.py`, `tests/test_descriptive_summary.py`, `.github/skills/workflow-stage-gate/SKILL.md`, `docs/ipos-descriptive-rendering.md`, and regenerated Main Controller Stage 6 Markdown/DOCX/audits (plus the generator's traceability-matrix write). Do not undo unrelated existing changes; do not commit without explicit instruction.

Verification completed from workspace root:
```text
python -B -m unittest discover -s STBIO_AI/tests -p test_descriptive_summary.py
python -B STBIO_AI/scripts/generate_ipos_specs.py --kind digital --snapshot-id snap-b2e8101b00dc6909feaed885 --regenerate-downstream --block main-controller
python -B STBIO_AI/scripts/validate_ipos_gate.py --kind digital --snapshot-id snap-b2e8101b00dc6909feaed885 --block main-controller
```
- Focused tests: PASS (57); scoped gate: PASS (259 requirements, 8 blocks, descriptive block=Main Controller). Edited Python files had no VS Code diagnostics. No post-freeze blockless regeneration or whole-workflow gate was run.

Restore prompt:
"Load `STBIO_AI/local_memory/chat_handoff.md`, `STBIO_AI/local_memory/checkpoint.md`, and `STBIO_AI/local_memory/project_activity_log.md`. Use the 2026-09-29 Main Controller pilot baseline at `snap-b2e8101b00dc6909feaed885`; consult `docs/ipos-descriptive-rendering.md` and the shared stage-gate skill. Preserve the 12-bullet, 52/4/2 audited materialization and the Stage 2+ artifact-only boundary. Run only Main Controller-scoped regeneration/gate until another rollout is explicitly approved; do not assume the governance restriction is a runtime gate."

## RESTORE CHECKPOINT - 2026-09-28 - Shared Deterministic IPOS Aggregation

Current verified state:
- Every materialized Digital and Analog IPOS block uses the shared `deterministic_aggregation` renderer. It aggregates accepted same-block evidence into function-level summaries with supported responsibilities followed by explicit local interactions.
- The renderer in `scripts/workflow_routing.py` retains every distinct accepted action phrase. It may normalize source-format noise and de-duplicate equivalent phrases, but must not impose an action-count cap, rank facets, or silently compress accepted behavior away.
- RRF is prohibited in IPOS descriptive rendering, selection, and audit fields. It remains limited to Hybrid RAG retrieval/query fusion and retrieval benchmark paths.
- Preserve the existing authority boundary: accepted/suppressed decisions, requirement ownership, snapshot/allocation/traceability, source extraction, and same-block-only evidence admission are unchanged. Do not fabricate relationships, including a Device_FSM-to-ELAB_FSM link, when no accepted interaction supports one.
- Function entities and capability families remain separate deterministic summaries. The PPG FSM summary intentionally retains its supported timing and ADC-completion behaviors rather than reducing them to a short label.

Validation completed:
```powershell
C:/Users/syslocadm1906/AppData/Local/Programs/Python/Python311/python.exe -m unittest tests.test_descriptive_summary
C:/Users/syslocadm1906/AppData/Local/Programs/Python/Python311/python.exe scripts/generate_ipos_specs.py --kind digital --snapshot-id snap-b2e8101b00dc6909feaed885 --regenerate-downstream --block main-controller
C:/Users/syslocadm1906/AppData/Local/Programs/Python/Python311/python.exe scripts/validate_ipos_gate.py --kind digital --snapshot-id snap-b2e8101b00dc6909feaed885 --block main-controller
C:/Users/syslocadm1906/AppData/Local/Programs/Python/Python311/python.exe scripts/validate_downstream_coherence.py --snapshot-id snap-b2e8101b00dc6909feaed885 --ipos-kind digital --ipos-block main-controller
```
- Focused contract and descriptive-summary tests: PASS (47 tests).
- Full Digital IPOS gate: PASS (259 requirements, 8 digital blocks).
- Downstream coherence: PASS (0 findings).

Restore prompt:
"Load `STBIO_AI/local_memory/chat_handoff.md`, `STBIO_AI/local_memory/checkpoint.md`, and `STBIO_AI/local_memory/project_activity_log.md`. Preserve shared deterministic full-evidence aggregation for every IPOS block. Keep all distinct accepted action phrases, supported local interactions, and contributor order; do not use RRF in IPOS rendering. Do not modify extraction, acceptance/suppression, ownership, or snapshot authority to change presentation."

## RESTORE CHECKPOINT - 2026-09-23 - Central IPOS Quality, Materialization, And Layout

Three-day activity record:
- 2026-09-21 and 2026-09-22: no additional project code fix is recorded in the local activity files. The local-memory manifest was refreshed on 2026-09-22.
- 2026-09-23: completed the central IPOS descriptive-quality, materialization, and shared DOCX layout pass for approved snapshot `snap-b2e8101b00dc6909feaed885`.

Current verified state:
- IPOS documents are materialized only for concrete blocks with one or more approved block-local IPOS requirements. Digital currently has 259 requirements across 8 blocks; Analog is valid-empty with 0 requirements and 0 block documents. Zero-mapped blocks, including OTP and ISPU, intentionally have no IPOS document, directory, audit, or DOCX.
- `workflow_routing.py` remains the sole shared deterministic, local-only descriptive composer. It rejects low-level parameter/register/address/value/timer/version evidence, raw tags and identifiers, OCR fragments, isolated keyword hits, and unsupported DRS-level themes. Inventory block-function evidence is the high-level descriptive source.
- Topic safeguards include explicit ADSP handling before generic DSP matching; register/configuration/status precedence over incidental reset; power/clock/reset requiring multiple functional signals; DSP requiring standalone signal-processing evidence; and article-prefixed parameter/value/address exclusion.
- The shared composer renders high-level local purpose and scope only when supported. Sensor-Hub now renders local I2C target control, data collection, and FIFO coordination; Regmap renders register configuration/status management; Smart FIFO renders FIFO storage and local memory access with supported local organization.
- The existing IPOS gate validates the shared rendered layout: document title and metadata on page 1, TOC first on page 2, Document Navigation after the TOC, and a bottom-right PAGE footer. The shared DOCX formatter recognizes both `1. Introduction` and `1. Block overview` when it reorders navigation.
- Requirement text, requirement IDs, snapshot selection, allocation, ownership, partitions, traceability semantics, and the central downstream contract were not changed.

Files changed on 2026-09-23:
- `scripts/workflow_routing.py`
- `scripts/generate_ipos_specs.py`
- `scripts/validate_ipos_gate.py`
- `scripts/validate_downstream_coherence.py`
- `.github/copilot-instructions.md`
- `.github/skills/workflow-stage-gate/SKILL.md`

Validation completed:
```powershell
C:\Users\syslocadm1906\AppData\Local\Programs\Python\Python311\python.exe -m py_compile scripts\workflow_routing.py scripts\generate_ipos_specs.py scripts\validate_ipos_gate.py
C:\Users\syslocadm1906\AppData\Local\Programs\Python\Python311\python.exe scripts\generate_ipos_specs.py --kind digital --snapshot-id snap-b2e8101b00dc6909feaed885 --regenerate-downstream
C:\Users\syslocadm1906\AppData\Local\Programs\Python\Python311\python.exe scripts\validate_ipos_gate.py --kind digital --snapshot-id snap-b2e8101b00dc6909feaed885
C:\Users\syslocadm1906\AppData\Local\Programs\Python\Python311\python.exe scripts\validate_downstream_coherence.py --snapshot-id snap-b2e8101b00dc6909feaed885
```
- Digital IPOS gate: PASS (259 requirements, 8 blocks).
- Central downstream orchestrator: PASS, 0 findings.
- Earlier in the same pass, Analog IPOS gate: PASS (0 requirements, 0 blocks).

Restore prompt:
"Load `STBIO_AI/local_memory/chat_handoff.md`, `STBIO_AI/local_memory/checkpoint.md`, `STBIO_AI/local_memory/project_activity_log.md`, `.github/copilot-instructions.md`, and `.github/skills/workflow-stage-gate/SKILL.md`. Preserve the central orchestrator-governed IPOS composition and layout contract. Do not generate IPOS for zero-mapped blocks, do not use requirements as overview text, and do not alter snapshot/allocation/ownership/traceability authority."

## RESTORE CHECKPOINT - 2026-09-17 - Explicit Stage 2 Workbook Review Authority

Current verified state:
- The Stage 2 workbook-to-CSV review contract is explicit and user-controlled. Workbook-authoritative fields are `approved_classification`, `approved_block`, `review_decision`, `allocation_class`, `owning_target`, `allocation_rationale`, `lineage_mode`, and `reviewer_notes`.
- `scripts/mapping_review_sync.py` preserves a non-empty workbook value and uses an existing CSV value only when the corresponding workbook cell is empty. An empty decision falls back to the canonical unresolved state `pending_review`.
- `review_decision` is a literal editable workbook value, never a formula. Its dropdown choices are `pending_review`, `approved`, `reassigned`, `rejected`, and `needs_clarification`. Editing a block, classification, allocation, or note never infers approval.
- `scripts/generate_stage2_specs.py` preserves prior reviewed values by `requirement_id`, prefills only clearly supported empty allocation fields, and regenerates the workbook from the current CSV.
- All eight review cells are red while the row is incomplete or invalid. They become green only when the row has explicit `approved` or `reassigned`, required review fields are populated, no `REVIEW_REQUIRED:` rationale remains, and allocation class matches its owning target.
- `scripts/workflow_gui.py` synchronizes the saved workbook into CSV before validation, validates only that synchronized CSV, and records its hash only after successful validation. GUI help now tells users to select `review_decision` explicitly.
- No Stage 2A or downstream stage was run during these fixes.

Files changed:
- `scripts/mapping_review_sync.py`
- `scripts/generate_stage2_specs.py`
- `scripts/workflow_gui.py`
- `tests/test_mapping_review_sync.py`

Validation completed:
```powershell
python -m unittest discover -s STBIO_AI\tests -p test_mapping_review_sync.py
python -m py_compile STBIO_AI\scripts\mapping_review_sync.py STBIO_AI\scripts\generate_stage2_specs.py STBIO_AI\scripts\workflow_gui.py
```
- Focused result: 5 tests passed.
- Edited scripts compiled successfully and VS Code diagnostics were clean.

Next action:
1. Close any old architecture review workbook and regenerate Stage 2 so the XLSX contains the new dropdown and formatting.
2. Review all red fields, explicitly select `approved` or `reassigned` only when the row is valid, then save and close Excel.
3. Select `Enable Gate from Workbook`; only after that succeeds, run Stage 2A.

Restore prompt:
"Load `STBIO_AI/local_memory/chat_handoff.md`, `STBIO_AI/local_memory/checkpoint.md`, and `STBIO_AI/local_memory/project_activity_log.md`. Use the 2026-09-17 explicit Stage 2 workbook review contract as authoritative: no formula-driven or inferred approval, `pending_review` is the only unresolved state, workbook review values synchronize to CSV before validation, and green means reviewed and currently valid. Do not run Stage 2A until Enable Gate from Workbook succeeds."

## RESTORE CHECKPOINT - 2026-09-14 - Ownership-Safe DFT Context And SysML Find

Current verified state:
- Stage 1 ownership inference now uses the parent section for concrete ownership instead of promoting block-like words found only in a paragraph title. This prevents titles such as `ADC TEST LOW NOISE` from creating an `ADC` architectural owner.
- DFT/test source paragraphs, including `DDS_STBIO1_0701` and `DDS_STBIO1_0702`, remain preserved as source context and route to `Unassigned` unless the reviewer explicitly promotes them to a real approved hierarchy owner.
- Stage 2 preview and authoritative Stage 2 routing preserve the original source paragraph. The preview may show a candidate block for review, but the approved owner remains blank/pending until user approval; authoritative non-specific routing does not fabricate a concrete block.
- Existing Stage 2 approval/snapshot metadata remains user-controlled. The refreshed preview invalidates prior approval hashes and Stage 2A remains blocked until the mapping is reviewed and explicitly approved.
- Work Area `Ctrl+F` continues to search rendered text and CSV views. The main SysML source viewer and the hierarchy-window SysML details/source viewer now provide case-insensitive all-match highlighting, current-match highlighting, Enter/Shift+Enter navigation, Previous/Next controls, match counts, Escape/Close, and cleanup when the hierarchy window closes.

Validation completed:
```powershell
python.exe -m unittest discover -s STBIO_AI\\tests -p test_final_polish.py
python.exe -m py_compile STBIO_AI\\scripts\\workflow_gui.py
```
- Focused GUI polish result: 22 tests passed.
- `workflow_gui.py` compilation passed.
- VS Code diagnostics reported no errors for the edited GUI/search path.

Open work and approval boundary:
- Review the refreshed Stage 2 architecture mapping, decide any concrete hierarchy promotions for non-specific DFT/test context, and explicitly enable the Stage 2A approval gate.
- Then rerun Stage 2A, freeze the approved Stage 2 snapshot, and regenerate Stage 3 and downstream artifacts.
- Older generated Markdown/traceability artifacts can still show stale ADC associations until that approval and authoritative regeneration completes.

Restore prompt:
"Load `STBIO_AI/local_memory/chat_handoff.md`, `STBIO_AI/local_memory/checkpoint.md`, and `STBIO_AI/local_memory/project_activity_log.md`. Preserve parent-section ownership inference, source-context retention, `Unassigned` default routing for DDS_STBIO1_0701/DDS_STBIO1_0702, user-controlled Stage 2 approval, and SysML `Ctrl+F` search in both source/details views. Review the refreshed architecture map before rerunning Stage 2A."

## RESTORE CHECKPOINT - 2026-09-11 - SRS Power Sequence, Document Ownership, And Reusable Rules

Current verified state:
- SRS low-power rendering now fills `Entry, exit, wake-up, and restore` from approved power-domain evidence. It summarizes always-on entry, OTP supply availability, switchable-domain power-down, and software-controlled wake-up; it explicitly states when retention/restore timing is not specified instead of inventing it.
- SRS general system functionality no longer repeats detailed power-domain records. Power-domain detail is owned by `3.3 Power states -> Power-domain architecture`; Operating Modes excludes power-domain duplicates.
- Reusable rules were saved in `.github/copilot-instructions.md`, `.github/skills/workflow-stage-gate/SKILL.md`, and the SRS/ARS/DRS generator-agent instructions.
- The reusable rules define: SRS interface summaries only; complete digital block I/O tables in DRS; detailed single-block I/O evidence in the owning Digital/Analog IPOS; no complete I/O duplication across documents; and numerical TOC indentation preserved through DOCX conversion.
- SRS/ARS/DRS Markdown TOC generators were updated for numerical-depth indentation. SRS uses its `toc_entries` renderer; ARS/DRS use their `toc_lines` renderers.
- SysML GUI rules and implementation were updated earlier: `.sysml` is a readable artifact type, SysML Architecture shows graph plus source text, refresh selects the top-level SysML file, and generic `part` parsing has an explicit empty-state message.

Validation:
```powershell
python -m py_compile STBIO_AI/scripts/run_srs_gen_spec_agent.py STBIO_AI/scripts/run_ars_gen_spec_agent.py STBIO_AI/scripts/run_drs_gen_spec_agent.py STBIO_AI/scripts/workflow_gui.py
python -m unittest STBIO_AI.tests.test_descriptive_summary -q
```
- Latest focused result: 13 tests passed; edited Python files compile successfully.
- SRS Markdown and LaTeX regeneration completed successfully. DOCX conversion may still be blocked when the existing DOCX is locked by another process.

Known blockers and boundaries:
- The latest approved snapshot may be empty, so SRS/DRS traceability reports can still show zero authored requirements or crosscheck failure. Do not fabricate requirements or refresh approval metadata automatically.
- Complete SRS digital block I/O tables must be removed by the SRS generator implementation in a follow-up edit; the ownership rule is saved, but the current generated artifact may still contain legacy SRS I/O tables until that renderer is changed and regenerated.
- DOCX TOC nesting must be validated after successful DOCX regeneration; Markdown indentation alone is not sufficient.

Next action:
1. Remove the SRS section 3.4 loop that emits complete source I/O tables while retaining the interface summary.
2. Regenerate SRS/ARS/DRS and inspect DOCX list levels.
3. If traceability is required, restore a populated approved snapshot through the approval workflow; never edit snapshot/approval hashes directly.

Restore prompt:
"Load `STBIO_AI/local_memory/chat_handoff.md`, `STBIO_AI/local_memory/checkpoint.md`, and `STBIO_AI/local_memory/project_activity_log.md`. Preserve SRS/DRS/ARS/IPOS interface ownership: SRS summaries only, DRS complete digital block tables, single-block IPOS detail. Preserve numerical TOC nesting in Markdown and DOCX. Verify the focused descriptive tests and do not fabricate or auto-approve snapshot data."

## RESTORE CHECKPOINT - 2026-09-10 - Architecture Map Review Routing, Excel Controls, And Stage 2A Pass

Current verified state:
- Stage 2A was rerun successfully after the Architecture Map Review updates: 314 requirements analyzed, 0 uncovered requirements, Stage 2A profile crosscheck PASS, post-mapping semantic crosscheck PASS, and Stage 2A gate PASS.
- `artifacts/stage1_specs/architecture_mapping_preview.xlsx` is an editable review workbook. It contains dropdowns for `approved_classification` (`System`, `Digital`, `Analog`) and `approved_block` (the same three top-level routes plus only exact real approved block names from `approved_block_list.xlsx`). ADC, generic interfaces, ports, pins, endpoints, and source-context labels are not allowed `approved_block` choices.
- `review_decision` is formula-driven in Excel: changing `approved_classification`, `approved_block`, or `reviewer_notes` displays `reassigned`. The GUI import also computes `reassigned` from the saved changes and ignores any user-entered `review_decision` value.
- The Architecture Map workbook importer reads the `.xlsx` and writes only the authoritative mapping CSV. It must not rewrite the `.xlsx`, because openpyxl rewrite removes Excel validation extensions and causes dropdowns to disappear.
- Top-level review routes are valid approvals: `System` routes to SRS only, `Digital` routes to DRS only, and `Analog` routes to ARS only. They remain `Unassigned` for concrete block allocation and never produce a fake SysML or block-IPOS owner. A real approved block assignment routes downstream to its corresponding block IPOS.
- `scripts/validate_stage2_mapping.py` recognizes a reviewed `reassigned` mapping to an exact real approved block as explicit ownership evidence. This prevents a lexical-overlap false failure while retaining inventory/function/interaction validation.
- GUI layout state persists only through `Save Window Layout` or orderly GUI close; no resize, sash-release, or periodic layout autosave remains.
- Live Chat persists appended entries to `logs/workflow_gui_chat.log` and reloads the latest 200 entries on GUI startup.

Validation completed:
```powershell
python -m py_compile scripts/generate_stage2_specs.py scripts/workflow_gui.py scripts/validate_stage2_mapping.py scripts/run_stage2_micro_arch_and_crosscheck.py scripts/run_drs_gen_spec_agent.py scripts/run_ars_gen_spec_agent.py
python scripts/validate_stage2_mapping.py
python scripts/workflow_cli.py run --stage 2a
```

Do not regress these boundaries:
- Do not put ADC into `approved_block`; it is not a real approved architectural block in this project.
- Do not use `needs_clarification` as a final approved route. Use matching `System`, `Digital`, or `Analog` top-level selections when no concrete block ownership is intended.
- Do not regenerate Stage 2 or rewrite the review workbook while the user has unsaved Excel changes or the file is locked.
- Do not automatically refresh user-controlled Stage 2 approval hashes.

Next action:
1. Review/save/close the current architecture mapping workbook.
2. Use `Enable Gate from Workbook` after review changes.
3. Freeze the Stage 2B snapshot, then regenerate the required downstream SRS/DRS/ARS/IPOS artifacts from that immutable snapshot.

Restore prompt:
"Load `STBIO_AI/local_memory/chat_handoff.md`, `STBIO_AI/local_memory/checkpoint.md`, and `STBIO_AI/local_memory/project_activity_log.md`. Preserve editable Excel dropdowns and formula-driven reassignment in the architecture mapping workbook; synchronization must not rewrite the XLSX. Preserve top-level System/Digital/Analog routing without fake implementation blocks, reviewer reassignment evidence in Stage 2A validation, explicit-only GUI layout persistence, and local Live Chat logging. Verify `python scripts/workflow_cli.py run --stage 2a` before changing Stage 2 mapping behavior."

## RESTORE CHECKPOINT - 2026-09-08 - Strengthened Workflow, Stage 1 Specs, And GUI Final Polish

Current repository state:
- Canonical workflow order is S0 -> S1 -> S2 -> S2A -> S2B -> S2C -> S2D -> S2E -> S2F -> S2G -> S2H -> Stage 3 -> Stage 4 -> Stage 5 -> Stage 6 -> Stage 7.
- `data/canonical/canonical_store.sqlite` is the authoritative workflow store. Retrieval/index SQLite is derived and replaceable; CSV, JSON, Markdown, XLSX, and SysML are derived artifacts only.
- Approved immutable snapshots and approved vocabulary/taxonomy/architecture profiles are required for authoritative downstream generation, reports, SysML, and authoritative GUI actions.

Completed since the previous checkpoint:
- Fixed `scripts/generate_stage2_specs.py`: `_write_mapping_preview()` now receives the approved canonical classification mapping. Stage 1 specs generation and Gate 2 now pass.
- Updated `README.md` with the complete strengthened canonical stage order, authority boundaries, GUI stage-selection behavior, and legacy CLI compatibility mapping.
- Updated GUI single-stage and range selectors in `scripts/workflow_gui.py` to expose S0-S2H and Stage 3-7. Optional Architecture Comparison is the final selectable item. Approval-only range selections are guarded with guidance instead of being sent to unsupported CLI keys.
- Added compact workflow diagram vertical scrolling and mouse-wheel movement; Shift-wheel remains horizontal and Ctrl-wheel remains zoom.
- Added hover descriptions for new S2B/S2C/S2D/S2E, snapshot report, SysML, Stage 6, and Stage 7 diagram nodes.
- Shortened supplementary source descriptions in the diagram and Source Specification tooltip.
- Hardened button tooltip dismissal on leave, press/release, popup enter/leave, global click, focus loss, and timeout. Supplementary source dialogs explicitly clear inherited hover popups.
- Added focused GUI/end-to-end tests for stage-menu completeness, new diagram descriptions, report styling, SysML completeness, snapshot report provenance, canonical/retrieval separation, profile enforcement, primary bootstrap preservation, and multi-source provenance.

Latest validation:
- `python scripts/run_stage1_specs_gate2.py`: PASS (generation, specs crosscheck, Gate 2 validation).
- `python -m py_compile scripts/workflow_gui.py scripts/generate_stage2_specs.py`: PASS.
- `python -m unittest tests.test_final_polish`: PASS, latest focused run 8 tests.
- Earlier full repository suite: 57 tests passed; expected deprecation warnings remain only for explicit legacy compatibility tests.
- VS Code diagnostics for the latest GUI/test files: no errors.

Next-session restore commands from `STBIO_AI`:
```powershell
python -m py_compile scripts/workflow_gui.py scripts/generate_stage2_specs.py
python -m unittest tests.test_final_polish tests.test_end_to_end_authority
python scripts/run_stage1_specs_gate2.py
python scripts/workflow_cli.py status
```

Known limits:
- Full Tk display interaction and Excel automation remain display-session dependent.
- The CLI executable contiguous range remains legacy-supported through Stage 5; S2B-S2H approval/snapshot boundaries are coordinated by GUI/services.
- Authority scanner findings for residual source-specific adapters remain diagnostic and documented; do not broad-refactor them during unrelated fixes.

Restore prompt:
"Load `STBIO_AI/local_memory/chat_handoff.md`, `STBIO_AI/local_memory/project_activity_log.md`, `.github/copilot-instructions.md`, and `.github/skills/workflow-stage-gate/SKILL.md`. Preserve canonical SQLite authority, derived retrieval/artifacts, approved snapshot/profile enforcement, the complete GUI stage vocabulary with Optional Architecture Comparison last, compact diagram scrolling, and dismissible tooltip behavior. Verify Stage 1 specs Gate 2 before changing workflow code."

## RESTORE CHECKPOINT - 2026-09-07 - Single-Workbook Review Flow, GUI Trace, And Stage 2A Corpus Repair

Today’s completed fixes:
- `scripts/workflow_gui.py` now uses one authoritative supplementary review workbook: `comparison_results.xlsx`. No alternate `_approved.xlsx` files are created.
- Manual Excel review ownership is explicit: the GUI does not auto-save manual workbook edits, does not periodically save review workbooks, and does not read/sync the CSV immediately after Accept All.
- The user must save and close the exact workbook in Excel. Only then does Merge read the saved `.xlsx` and synchronize `comparison_results.csv`.
- Accept All remains an explicit GUI action: after the user-save/close gate, it writes `approved` and green fills to the same workbook, then reopens that same workbook. CSV synchronization is deferred until explicit Merge.
- Same-name workbooks from different staging folders are detected and blocked to avoid Excel duplicate-name confusion.
- GUI Execution Log has default-on verbose tracing with a `Verbose Trace: ON/OFF` push button. Disabling it hides detailed `[GUI]` lines while preserving command output, warnings, and errors.
- Stage 2A Run is blocked when architecture approval is not enabled; the GUI reopens the architecture mapping workbook and asks the user to review, save, close, and enable the gate.
- `scripts/run_stage2_micro_arch_and_crosscheck.py` now passes the resolver-selected authoritative corpus to `validate_stage2_mapping.py`; this prevents primary/integrated corpus mixing.
- `scripts/ingest_source_spec.py` merge is idempotent by `source_req_id`, preventing repeated supplementary approvals from duplicating integrated corpus rows.
- The current integrated corpus was repaired to 314 rows with 314 unique IDs, including 123 IPOS supplementary IDs.

Current verified state:
- GUI and changed scripts compile.
- All 18 unittest regression tests pass.
- Stage 2A now gets past the old mixed-corpus/duplicate mapping failure but intentionally stops because `config/stage2_mirco_arc_profile.json` has stale approval evidence hashes after the corpus repair.
- User approval metadata must not be refreshed automatically.

Next-session restore commands from `STBIO_AI`:
```powershell
C:\Users\syslocadm1906\AppData\Local\Programs\Python\Python311\python.exe -m py_compile scripts\workflow_gui.py scripts\ingest_source_spec.py scripts\run_stage2_micro_arch_and_crosscheck.py
C:\Users\syslocadm1906\AppData\Local\Programs\Python\Python311\python.exe -m unittest discover -s tests -q
C:\Users\syslocadm1906\AppData\Local\Programs\Python\Python311\python.exe scripts\run_stage2_micro_arch_and_crosscheck.py
```

Next-session action:
1. Review the regenerated architecture mapping workbook.
2. Save and close it manually.
3. Use `Enable Gate from Workbook` with reviewer identity.
4. Run Stage 2A once.

Do not reintroduce live Excel COM writes, automatic review-workbook saves, immediate Accept All rereads, duplicate workbook copies, or automatic approval-hash refreshes.

## RESTORE CHECKPOINT - 2026-09-04 - GUI Layout Persistence, SysML Workspace, And PDF Reader

Current GUI implementation is in `scripts/workflow_gui.py`. Preserve the following user-facing behavior:
- `Save Window Layout` saves the main window geometry and every registered `ttk.Panedwindow` sash: main layout, workflow CLI/Work Area, workflow diagram/Live Chat, chat input, artifact navigation/viewer, SysML graph/source workspace, SysML source tree/viewer, and System Traceability.
- The SysML Architecture tab places the block hierarchy graph beside the source-file tree and selected-source viewer. The graph, source tree, and source viewer remain independently resizable.
- Clicking a SysML block highlights its box in blue, selects the SysML tab, expands the source tree path, and opens the matching `.sysml` source file. The selected source viewer supports zoom buttons and Ctrl+mouse-wheel zoom.
- Live Chat starts with its command reference visible. Execution Log zoom controls were removed.
- The top workflow CLI / Work Area region uses compact padding and reduced vertical allocation to limit empty space.
- Selecting a PDF in the Work Area opens an actual rendered PDF Reader window using PyMuPDF and Pillow. It supports Previous/Next page, scrollbars, plus/minus zoom, and Ctrl+mouse-wheel zoom. The PDF document is closed during reader close and GUI shutdown.

Runtime/dependency state:
- `requirements.txt` already declares `pypdf` and `PyMuPDF`; install PyMuPDF and Pillow into the configured Python 3.11 interpreter before GUI PDF validation.
- PDF smoke test passed on `specs/DDS_STBIO1.pdf`: first page rendered at 596x842 pixels; full text extraction previously confirmed 163 pages and 192,891 characters.
- GUI validation passed: `python -m py_compile scripts/workflow_gui.py` and VS Code diagnostics reported no errors.
- Current layout state is stored in `config/gui_state.json`; do not overwrite user-adjusted values unless they are invalid or collapsed by a migration.

Restore commands from `STBIO_AI`:
```powershell
C:\Users\syslocadm1906\AppData\Local\Programs\Python\Python311\python.exe -m py_compile scripts\workflow_gui.py
C:\Users\syslocadm1906\AppData\Local\Programs\Python\Python311\python.exe -c "import fitz; from PIL import Image, ImageTk; print('PDF reader dependencies available')"
```

Next-session restore prompt:
"Load `STBIO_AI/local_memory/chat_handoff.md` and `STBIO_AI/local_memory/project_activity_log.md`. Preserve the complete GUI layout persistence contract and the rendered PyMuPDF/Pillow PDF Reader. Verify `scripts/workflow_gui.py` compilation before changing GUI behavior. Do not replace rendered PDF viewing with text-only extraction unless explicitly requested."

## RESTORE CHECKPOINT - 2026-09-04 - Optional Semantic Recovery And Ownership-Safe Retrieval

The deterministic semantic retrieval extension is now governed by project-agnostic rules. Legacy retrieval remains authoritative by default; semantic retrieval is optional evidence enhancement only.

Completed implementation:
- `scripts/query_rag_index.py` keeps `lexical`, `normalized`, and legacy `hybrid` behavior available without semantic resources.
- Optional `semantic` and `hybrid-semantic` modes use local resources and chunk-scoped semantic evidence retrieval.
- Empty legacy results may trigger one configured semantic recovery attempt. Use `--no-semantic-fallback` to disable it; unavailable or incompatible semantic resources leave the legacy result unchanged.
- Requirement-ID queries receive an advisory Stage 1 mapping audit with known status, expected owner, returned evidence chunk IDs, and `pass`/`review` status. It does not alter ownership.
- Three-channel fusion uses conservative semantic weighting and preserves exact technical-ID protection and per-channel explainability.
- `DDS_STBIO1_0104` is verified as PMU-owned in Stage 1, Stage 2 traceability, SRS/DRS matrices, and `pmu.sysml`; semantic retrieval must not reinterpret that ownership.

Validation:
- 12 retrieval tests passed.
- Query module compilation passed.
- PMU requirement-ID audit passed for `DDS_STBIO1_0104`.
- Explicit `--no-semantic-fallback` legacy query passed.
- Automatic fallback with unavailable semantic resources degraded cleanly to no results.

Next-session restore prompt:
"Load `STBIO_AI/local_memory/chat_handoff.md`, `STBIO_AI/local_memory/project_activity_log.md`, and `.github/copilot-instructions.md`. Preserve the optional deterministic semantic-retrieval rules: legacy lexical/normalized/hybrid modes remain backward-compatible; semantic recovery is one-shot, chunk-scoped, local-only, advisory, and never changes Stage 2A ownership or Architecture Map Review. Verify `DDS_STBIO1_0104 -> PMU` through the Stage 1/2 artifacts before changing mapping logic."

## RESTORE CHECKPOINT - 2026-09-04 - Canonical Block Identity And Coverage Report

Current focus is reliable end-to-end block identity normalization across the reviewed architecture mapping, generated SysML block files, and Stage 5 cross-stage coverage reporting.

Latest implementation state:
- `scripts/generate_architecture_sysml.py` owns the canonical aliases through `BLOCK_ALIASES`, `block_name()`, `sysml_name()`, and `model_file_name()`. The alias table was expanded for FIFO/Smart FIFO, Sensor Hub spelling variants, ISPU debug/integration names, and I2C/SPI/AHB interface/controller variants.
- `scripts/traceability_hierarchy_coverage.py` was updated to reuse canonical normalization, prefer reviewed mapping ownership, and report concrete generated blocks rather than fragmented context labels or legacy aliases.
- Hybrid RAG remains advisory: lexical/normalized retrieval may propose candidates and evidence, but reviewed deterministic ownership remains authoritative. Do not let RAG silently change approved mappings.

Verified in this checkpoint:
- Architecture review approved; 191/191 source requirements represented and 154 mapped assignments verified.
- 648/648 ports represented and 21/21 source XBAR edges matched.
- Architecture generator rerun PASS: 191 requirements, 16 blocks, 648 ports, and 33 connections.
- Coverage report rerun PASS: SRS 175/191 (91.6%), DRS 154/191 (80.6%), and end-to-end 154/191 (80.6%).
- The report contains canonical concrete block rows only; alias/context fragments such as `fifo`, `bistmode`, `ispuintegration`, and `xbarconnectionmatrix` are absent. `smartfifo` is represented as the canonical FIFO block row.
- Focused compilation passed for `scripts/generate_architecture_sysml.py` and `scripts/traceability_hierarchy_coverage.py`.

Approval boundary:
- Architectural decision: non-block-specific requirements may remain at system level. Keep them as `Unassigned`/system-context requirements with full source provenance; do not force ownership into a concrete block.
- Do not refresh user-controlled Stage 2 approval hashes automatically.

Restore commands from `STBIO_AI`:
```powershell
python scripts/generate_architecture_sysml.py
python scripts/traceability_hierarchy_coverage.py
python -m py_compile scripts/generate_architecture_sysml.py scripts/traceability_hierarchy_coverage.py
```

Next-session restore prompt:
"Load `STBIO_AI/local_memory/chat_handoff.md` and `STBIO_AI/local_memory/project_activity_log.md`. The 2026-09-04 canonical block identity checkpoint is verified: architecture generation, coverage regeneration, report inspection, and focused compilation passed. Preserve reviewed deterministic ownership and keep hybrid RAG advisory; do not refresh approval hashes automatically."

## RESTORE CHECKPOINT - 2026-09-02 - Table 23 OCR Row Reconstruction

Fixed the project-agnostic Stage 1 table parser in `scripts/generate_stage1_requirements.py`. Standalone source IDs in wrapped parameter-table rows now collect text backward to the previous table/requirement boundary, while lookahead-only IDs are deferred only under recognizable parameter-table columns. This prevents adjacent rows from absorbing one another and preserves unrelated malformed tagged requirements.

Verified results:
- Stage 1 generation PASS with 191 requirements.
- `DDS_STBIO1_8100`: `CONNECTION fifo_dpt 8 FIFO depth. Suggested val 8`.
- `DDS_STBIO1_8101`: complete `rd_to_max_val 6000` timeout/abort description with `Suggested val.`.
- `DDS_STBIO1_00000199` remains present; no catalog loss.
- Canonical architecture preview regenerated successfully; both rows map to `I2C_SPI_AHB` with the repaired source text.
- RAG is not the truncation source: the page-99 RAG chunk retains the full OCR table text, including both IDs and the timeout description.

Current handoff:
- Stage 2 execution stops pending user architecture-profile reapproval because refreshed Stage 1/draft/preview hashes are intentionally stale. Do not edit approval metadata automatically.
- Review `artifacts/stage1_specs/architecture_profile_draft.json` and refresh approval hashes before rerunning Stage 2.

## RESTORE CHECKPOINT - 2026-09-02 - Project-Agnostic Hybrid RAG Retrieval

Current RAG implementation is deterministic, local, and source-backed. Preserve the rule that normalized terms and vocabulary expansions are retrieval aids only; original `chunk_text` remains the evidence layer.

Completed implementation:
- `scripts/build_rag_index.py` uses 1200-character chunks with 150-character overlap, atomic table chunks, figure chunks combining caption/OCR/nearby text, and metadata for page, section, and source type.
- The builder creates SQLite FTS5 indexes `chunk_fts` for original text and `chunk_terms_fts` for normalized terms. Every indexed chunk has populated normalized terms.
- Deterministic normalization uses stopword removal, simple lemmatization, protected technical terms, configurable acronym expansions, synonym groups, phrase mappings, exceptions, and units from `config/domain_vocabulary.json`.
- `config/project_context.json` points to the vocabulary through `domain_vocabulary_path`; no project-specific IDs or branches are hardcoded in retrieval logic.
- `scripts/query_rag_index.py` supports `lexical`, `normalized`, and `hybrid` modes. Hybrid retrieval uses reciprocal rank fusion (RRF) of the lexical and normalized rankings.

Latest verified RAG state:
- Build PASS: 163 pages and 376 chunks.
- Source types: 248 text, 71 table, 57 figure.
- FTS tables: `chunk_fts` and `chunk_terms_fts`; normalized terms populated for 376/376 chunks.
- Manifest confirms chunk overlap 150 and normalized-term indexing.
- Lexical, normalized, and hybrid query trials returned results; temporary trial files were removed.
- Python compilation and JSON validation passed; edited-file diagnostics reported no errors.

Known boundary and next options:
- This is not embedding/vector semantic retrieval and does not use an LLM for retrieval. Optional future extensions are spaCy lemmatization with a fallback, or an embedding/vector channel fused through the same RRF contract.
- Keep source text, page/section/source-type metadata, and provenance in all reports; never replace evidence with normalized terms.

Restore commands from `STBIO_AI`:
```powershell
python scripts/build_rag_index.py
python scripts/query_rag_index.py --query "power startup sequence" --mode hybrid --top-k 3
```

## RESTORE CHECKPOINT - 2026-09-02 - Source-Baselined Hierarchy Coverage And System Traceability

The workflow remains forward-only: `0 -> 1 -> 2 -> 2A -> 3 -> 4 -> 5`. Preserve Stage 1 as the only direct source-spec reader and Stage 2+ as artifact-only.

Completed, reusable implementation:
- `scripts/traceability_hierarchy_coverage.py` generates `artifacts/stage5_drs/requirements_hierarchy_coverage_report.md` from the complete Stage 1 source ID catalog and downstream traceability matrices, joined only by `source_req_id`.
- The report records source document identity from the Stage 1 OCR index, direct Source-to-SRS coverage, applicable lower-level coverage, end-to-end coverage, and explicit source-ID gaps.
- A scoped lower-level document without authored requirements in its scope is `Not applicable`, never zero coverage. Context-only rows are reported separately and excluded from coverage numerators.
- `scripts/run_drs_crosscheck_agent.py` regenerates the report; `validate_stage5_drs_gate.py` requires it.
- `workflow_gui.py` has a read-only `System Traceability` tab. It reads the generated report, displays Source Spec, SRS, ARS, and DRS nodes, labels direct links with their direct-link percentage (or `N/A`), labels document-node metrics as source-spec coverage, displays the source document name, has vertical/horizontal scrollbars, and refreshes with the shared Work Area `Refresh` action.
- Governing rules are in `.github/copilot-instructions.md` and `.github/skills/workflow-stage-gate/SKILL.md`, plus README and orchestration documentation.

Latest current data:
- Source document: `DDS_STBIO1.pdf`.
- Source-to-SRS: 175 / 191 (91.6%).
- SRS-to-DRS: 154 / 175 (88.0%).
- ARS: not applicable for requirement coverage; 46 retained context rows are excluded.

Validation completed:
```powershell
python scripts/run_drs_crosscheck_agent.py
python scripts/validate_stage5_drs_gate.py
python -m py_compile scripts/workflow_gui.py scripts/traceability_hierarchy_coverage.py
```
All passed. Pandoc remains unavailable, so DOCX conversion is skipped.

Next-session restore prompt:
"Load `STBIO_AI/local_memory/chat_handoff.md` and `STBIO_AI/local_memory/project_activity_log.md`. Preserve the source-baselined hierarchy coverage contract: use the full Stage 1 source catalog, join with `source_req_id`, show direct-link coverage on GUI arrows, mark empty scoped documents Not applicable, and exclude context-only rows from percentages. Regenerate with `python scripts/run_drs_crosscheck_agent.py`, then run `python scripts/validate_stage5_drs_gate.py`."

## RESTORE CHECKPOINT - 2026-09-01 - Source-Fidelity Recovery And Architecture Map Review

Current workflow remains forward-only: `0 -> 1 -> 2 -> 2A -> 3 -> 4 -> 5`. Preserve Stage 1 as the sole direct source-spec reader and Stage 2+ as artifact-only.

Latest completed work:
- Stage 1 supports deterministic recovery of explicitly approved extraction misses only when source-backed statement text, stable identifier, and exact table/page/line provenance are retained. This is a generic policy, not an ID-specific downstream exception.
- Stage 3 no longer honors legacy source-ID exclusions and must preserve source requirements as authored. Do not infer project/domain-specific behavior from a source ID; normalize presentation only.
- Stage 2 mapping-preview regeneration preserves validated existing review states when Stage 1 refreshes, avoiding a false mass reset to `pending_review`.
- `workflow_gui.py` places an interactive `Architecture Map Review` node between Stage 2 and Stage 2A. The diagram label, hover copy, and dedicated workflow control use the exact same text.

Validated results:
- Gate 1 PASS: 191 Stage 1 requirements.
- Stage 2A PASS: 191 analyzed, zero uncovered.
- Stage 3 SRS PASS: 155 authored SRS requirements, including all recovered source coverage.
- `workflow_gui.py` compilation PASS.
- Pandoc is unavailable; DOCX conversion remains skipped.

Next-session commands, from `STBIO_AI`:
```powershell
python scripts/workflow_cli.py validate --all
python scripts/workflow_cli.py run --from-stage 4 --to-stage 5
```

Before any profile edit, reread `config/stage2_mirco_arc_profile.json`: its approval metadata is user-controlled evidence. Preserve Stage 1-only source reads, Stage 2+ artifact-only execution, exact source semantics, and generic recovery provenance.

## RESTORE CHECKPOINT - 2026-09-01 - Project-Agnostic Authored Source Function Context

Current workflow remains forward-only: `0 -> 1 -> 2 -> 2A -> 3 -> 4 -> 5`. Keep Stage 1 as the only direct source-spec reader and Stage 2+ artifact-only.

Implemented, project-agnostic rules:
- Every authored SRS, ARS, and DRS requirement uses the canonical bold Markdown header: `**[<PREFIX>-REQ-xxx] Requirement:**`. `normalize_authored_requirement_blocks(...)` in `scripts/workflow_routing.py` is the shared owner. DOCX post-processing independently applies bold Word runs and 160 twips (8 pt) paragraph-before spacing to these headers after Pandoc conversion.
- Every `retained_as_non_block_function_context` ledger entry is authored as one atomic local requirement under `Source Function Context` in every generated SRS, ARS, and DRS. It contains the complete source body, one local `<PREFIX>-REQ` header, exactly one `Covers:` link, `[End]`, and its `Source paragraph:` locator.
- Retained context source IDs must not also be emitted in residual, dedicated-source, or user-specific catalogs. The source context is not converted into a concrete architecture-block requirement.
- `scripts/validate_common_formatting.py` now rejects any `Source Function Context` locator that is not preceded by a complete local authored requirement block with `Covers:` and `[End]`.
- Stage 4 ARS skips only when there are neither Analog-category source requirement IDs nor retained context rows. This permits valid ARS context requirements even for a source with zero analog requirements.
- The rules are recorded in `docs/orchestration-spec.md` without project-specific IDs, names, paths, or branches.

Validation completed:
- Python compilation passed for changed shared formatter, SRS/ARS/DRS generators, gates, and crosschecks.
- Stage 3 SRS full flow: PASS.
- Stage 4 ARS full flow: PASS; 46 retained-context local ARS requirements generated, 0 mapped, 46 unassigned.
- Stage 5 DRS full flow: PASS; retained context now contains bold `DRS-REQ` requirements with SRS `Covers`, `[End]`, and source locators.
- The Stage 3, Stage 4, and Stage 5 gates all pass under the shared context invariant.
- Pandoc remains unavailable locally, so DOCX conversion/rendering was not executed. The post-conversion formatting hook is implemented but rendered Word layout remains unverified.

Next-session restore prompt:
"Load `STBIO_AI/local_memory/chat_handoff.md` and `STBIO_AI/local_memory/project_activity_log.md`. Preserve Stage 1-only source reads and Stage 2+ artifact-only execution. Enforce canonical bold local headers `**[SRS|ARS|DRS-REQ-xxx] Requirement:**`. Every `retained_as_non_block_function_context` row must render exactly once in `Source Function Context` as a complete local requirement with one `Covers:`, `[End]`, and source paragraph; it must not appear in another catalog. First run `python scripts/workflow_cli.py validate --all`. Treat DOCX XML formatting as structural only until a Pandoc-generated DOCX is rendered and inspected."

## RESTORE CHECKPOINT - 2026-09-01 - Shared Authored-Requirement Boundaries

Current focus is the portable, project-agnostic presentation of authored SRS, ARS, and DRS requirements. Keep Stage 1 as the sole direct source-spec reader and Stage 2+ artifact-only.

Implemented fixes:
- `scripts/workflow_routing.py` is the shared owner of authored requirement formatting. `normalize_authored_requirement_blocks(...)` normalizes every authored requirement boundary to:
  ```markdown
  [End]

  <p>&nbsp;</p>

  [<PREFIX>-REQ-xxx] Requirement:
  ```
  It also ensures an `[End]` follows `Covers:` where needed or appears at the next requirement boundary.
- `scripts/run_srs_gen_spec_agent.py`, `scripts/run_ars_gen_spec_agent.py`, and `scripts/run_drs_gen_spec_agent.py` invoke the shared normalizer as the final Markdown-formatting operation, after list/table formatting that could otherwise disturb the boundary.
- `apply_docx_authored_requirement_formatting(...)` in `workflow_routing.py` applies structural Word formatting to authored SRS/ARS/DRS headers: bold text runs and 160 twips (8 pt) paragraph space before. This is structural XML verification only, not proof of rendered Word layout.
- `scripts/validate_common_formatting.py` accepts the required blank / `<p>&nbsp;</p>` / blank / header sequence, as well as the directly adjacent spacer form where applicable.
- DRS raw source excerpts filter tagged `Definition`, `Assumption`, and `Comment` records through `_exclude_non_requirement_snippet(...)`; generated specifications must contain requirements and supporting source context only, not raw tagged non-requirements. The prior unwanted `DDS_STBIO1_300` Definition was absent from regenerated DRS Markdown.
- `docs/orchestration-spec.md` records both the portable boundary policy and the requirements-only excerpt rule.

Validation state at handoff:
- A previous Stage 3 full run failed only because the common formatter validator looked solely at the immediately preceding line and rejected valid blank/spacer/blank/header boundaries.
- The validator was corrected afterward, but the resulting direct Stage 3 gate output was not captured. Do not claim that Stage 3 currently passes.
- Stage 5 must be regenerated and gated only after Stage 3 passes. Do not claim DOCX visual layout is verified without opening/rendering the DOCX (or a rendered PDF).

Next-session commands, from `STBIO_AI`:
```powershell
C:\Users\syslocadm1906\AppData\Local\Programs\Python\Python311\python.exe scripts\validate_stage3_srs_gate.py
C:\Users\syslocadm1906\AppData\Local\Programs\Python\Python311\python.exe scripts\workflow_cli.py run --stage 5
```
If Stage 3 fails, inspect only the reported SRS formatting slice and repair/revalidate before running Stage 5. Stage 4 remains a valid skip when Stage 1 has zero Analog source requirements.

Next-session restore prompt:
"Load `STBIO_AI/local_memory/chat_handoff.md` and `STBIO_AI/local_memory/project_activity_log.md`. Preserve the shared authored requirement sequence `[End]`, blank, `<p>&nbsp;</p>`, blank, `[PREFIX-REQ-xxx] Requirement:`; keep generated excerpts requirements-only by excluding tagged Definitions, Assumptions, and Comments. First run `validate_stage3_srs_gate.py`; run Stage 5 only after it passes. Treat DOCX XML checks as structural, not rendered-layout validation."

## RESTORE CHECKPOINT - 2026-08-31 - Domain-Aware ARS and Source-Backed Summaries

Current workflow remains forward-only: `0 -> 1 -> 2 -> 2A -> 3 -> 4 -> 5`. Preserve Stage 1-only direct source reads and Stage 2+ artifact-only behavior.

Latest reusable rules:
- Treat Stage 1 `category` as authoritative downstream. Explicitly Digital requirements are excluded from ARS before analog/power/clock/POR keyword scoring.
- Missing category coverage is a warning, never a reason to create unsupported requirements.
- Stage 4 skips ARS only when `requirements_summary.csv` has zero Analog-category rows with source requirement IDs. `run_stage4_ars_gate.py` records the skip; `validate_stage4_ars_gate.py` independently verifies it.
- SRS/DRS clock-reset and power summaries must be source-backed from Stage 1 connection rows and normative timing/sequence requirements.
- Do not promote OCR numbered list labels to source sections. Dedicated sections require an explicit parent-section reference; unheaded content stays neutral source context.
- GUI: `Architecture Map Review` is always available, opens mapping-preview CSV/Markdown plus Excel, and reports live review-decision counts and Stage 2A decision/reviewer. Fonts are enlarged, Architecture Map Review and `S5 after S2a (Req-only)` use a second visible action row, and every stage hover opens a purpose/failure popup.

Latest verification:
- Stage 1 RAG crosscheck: PASS, 189 requirements, RAG/rule failures 0.
- Stage 3 SRS full flow: PASS.
- Stage 4: SKIPPED/PASS because no Analog-category source requirement IDs were present.
- Stage 5 DRS full flow: PASS.
- Pandoc unavailable; DOCX conversion skipped.

Next-session restore prompt:
"Load `STBIO_AI/local_memory/chat_handoff.md` and `STBIO_AI/local_memory/project_activity_log.md`. Preserve source-ID provenance, Stage 1 domain authority, valid zero-analog ARS skipping, source-backed clock/reset/power summaries, and the rule that OCR numbered list items cannot become dedicated source paragraphs. Validate changed stages through `workflow_cli.py`."

## RESTORE CHECKPOINT - 2026-08-28 - Ontology-Driven Mapping And Independent Post-Check

Current workflow remains strict forward-only: `0 -> 1 -> 2 -> 2A -> 3 -> 4 -> 5`. A selected stage or ascending contiguous range is allowed; each selected stage runs exactly once, validates once, and stops immediately on failure. No retries, loops, skipped stages, or backward execution.

Implemented ontology-driven sequence:
1. Stage 0 ontology analysis extracts source-backed concepts, entities, attributes, roles, functions, properties, and relationships.
2. Generic role assignment uses `config/ontology_role_taxonomy.json`; roles are reported as `found` or `not-found`, and source-supported roles are retained as evidence.
3. Requirement mapping uses `artifacts/stage0_ontology/ontology_requirement_links.csv` and maps requirements to configured blocks through role, relationship, function/property evidence, and block `Function`/`Inputs`/`Outputs` compatibility.

New/updated implementation:
- `scripts/generate_stage0_ontology_outputs.py` generates `ontology_requirement_links.csv`.
- `scripts/run_stage2_micro_arch_and_crosscheck.py` requires and consumes ontology links, validates link fields, and applies semantic compatibility before lexical fallback.
- `scripts/validate_stage2_mapping.py` independently checks final requirement-to-block mappings against Stage 1 requirements, Stage 0 ontology links, Stage 2A block inventory, and interaction evidence.
- `scripts/validate_stage2_micro_arc_gate.py` requires and executes the independent post-mapping check.
- `artifacts/stage2_mirco_arc/stage2_mapping_crosscheck_report.md` records the independent result.
- `config/ontology_role_taxonomy.json` is a reusable project-agnostic role catalog.
- `workflow_cli.py` structurally enforces one runner and one validator per selected stage.

Validation after these changes:
- Stage 0 ontology generation/crosscheck/gate: PASS; 210 concepts and 423 ontology-to-requirement links generated.
- Stage 2A profile crosscheck: PASS.
- Stage 2A post-mapping semantic crosscheck: PASS.
- Stage 2A gate: PASS; 189 requirements analyzed, zero uncovered.
- Full validator sequence Stage 0 through Stage 5: PASS before the latest Stage 2A post-check update; rerun downstream stages after any future Stage 2A mapping changes.
- Pandoc is unavailable locally, so DOCX conversion remains skipped.

Project-agnostic rule: reusable logic contains no project-specific IDs, block names, source paths, or special-case mapping branches. Project values enter through runtime configuration and generated artifacts only.

Next-session restore prompt:
"Load `STBIO_AI/local_memory/chat_handoff.md` and `STBIO_AI/local_memory/project_activity_log.md`. Preserve the strict forward-only one-run/one-validator workflow and the mandatory sequence ontology analysis -> generic role assignment -> relationship/function/property-based requirement mapping. Verify `ontology_requirement_links.csv` and `stage2_mapping_crosscheck_report.md`; run Stage 2A and then dependent Stage 3-5 gates after any mapping change."

## RESTORE CHECKPOINT - 2026-08-28 - Strict Forward Pipeline And Source-ID Integrity

Current project root: `STBIO_AI`.

Completed fixes:
- Restored tagged structural table-ID extraction in `scripts/generate_stage1_requirements.py` while excluding standalone tagged requirement anchors from table recovery. This preserves the XBAR matrix IDs (`DDS_STBIO1_0201` and related IDs) without restoring false duplicate reports.
- SRS source-content comparison now ignores removable inline source-ID markers and empty brackets, while keeping source IDs in `Covers:`. SRS retained source-function rendering no longer excludes reset/clock rows, so Stage 2A `Unassigned` context is preserved exactly.
- Stage 1 duplicate source-ID enforcement writes `artifacts/stage1_requirements/duplicate_source_req_ids.csv`, filters OCR continuation/embedded marker artifacts, and stops on substantive duplicate definitions. Current corrected source run: report has header only, Stage 1 generation PASS, and Gate 1 PASS with 151 tagged requirements.
- `workflow_cli.py` is strict forward-only: `run --stage N` executes one stage, while `run --from-stage N --to-stage M` executes an ascending contiguous range within `0 -> 1 -> 2 -> 2A -> 3 -> 4 -> 5`. Each selected stage runs once, validates before advancing, and stops at the first runner or gate failure. Retries, loops, skipped stages within a range, and backward ranges are unavailable.
- `drs-after-stage2a` remains the sole approved shortcut because it moves forward from Stage 2A to Stage 5.
- SRS generation consumes Stage 2A ownership without downstream remapping. SRS crosscheck requires exact Stage 2A owner equality, including `Unassigned`; lexical/function/source-section exceptions cannot promote or move an owner.
- The strict execution and ownership rules are documented in `.github/copilot-instructions.md`, `.github/skills/workflow-stage-gate/SKILL.md`, `README.md`, `docs/cli-quick-card.md`, `docs/orchestration-spec.md`, and `docs/workflow-diagram.md`. The diagram uses terminal STOP nodes for failures and shows the approved Stage 2A-to-DRS forward edge.

Validation performed:
- `python scripts/generate_stage1_requirements.py ...`: PASS; duplicate report empty.
- `python scripts/validate_stage1_gate.py`: PASS.
- `python scripts/workflow_cli.py run --from-stage 0 --to-stage 5 --dry-run`: PASS; canonical order and one attempt per stage shown.
- Descending ranges and the `retry` command rejected; single-stage and later-start ascending ranges are allowed.
- `python scripts/workflow_cli.py drs-after-stage2a --dry-run`: PASS.
- Python compilation passed for `workflow_cli.py`, SRS generator, and SRS crosschecker.
- Documentation audit found no remaining retry/loop/single-stage/backward policy text in README/docs or governing instruction files.

Latest execution:
- Stage 1 full flow: PASS, 189 tagged requirements, duplicate report empty.
- Stage 2 and Stage 2A full flows: PASS, 189 requirements analyzed, zero uncovered.
- Stage 3 SRS full flow: PASS, including exact ownership/content crosscheck and retained source-parent context gate.
- Stage 4 ARS and Stage 5 DRS full flows: PASS, including crosschecks and gates. Pandoc is unavailable, so DOCX conversion is skipped.

Current blocker:
- None in the local Stage 0-5 pipeline. The source/evidence blocker for XBAR matrix IDs and the SRS retained-context blocker are resolved.

Next-session restore prompt:
"Load `STBIO_AI/local_memory/chat_handoff.md` and `STBIO_AI/local_memory/project_activity_log.md`. Preserve the strict forward-only pipeline `0 -> 1 -> 2 -> 2A -> 3 -> 4 -> 5`: allow one stage or an ascending contiguous range from any stage, one attempt per selected stage, validate before advancing, and stop on failure. Never retry, loop, skip within a range, or run backward. Keep `drs-after-stage2a` only as the approved forward shortcut. Preserve empty duplicate report enforcement and exact Stage 2A-to-SRS ownership, including `Unassigned`. First inspect and fix the Stage 2A interaction-matrix `source='unknown'` blocker before downstream regeneration."

## RESTORE CHECKPOINT - 2026-08-27 - Editable DRS Tables
- DRS source interface rendering now emits native Markdown pipe tables for OTP I/O (`Pin name | Function`) and PAD MUX TOP I/O (`Port name | Direction | Type / Function | TOP CONNECTION / Details`).
- The Pandoc converter already enables `pipe_tables`, applies visible Word table borders, and validates editable `w:tbl` elements.
- The register-map definition/table remains excluded; only interface evidence is rendered.
- Full Stage 0-5 validation: PASS. Pandoc is unavailable locally, so DOCX conversion itself was not executed.

## RESTORE CHECKPOINT - 2026-08-27 - DOCX-Ready DRS Source Tables
- DRS now renders `OTP I/O List` as a two-column Markdown table from compact OCR pin/function rows.
- DRS now renders `PAD MUX TOP I/O List` as a structured Markdown interface table; `regmap` wording no longer suppresses valid interface tables.
- Tagged register-map definitions and register tables remain excluded from generated SRS/ARS/DRS content.
- DRS crosscheck, Stage 5 gate, and full `workflow_cli.py validate --all`: PASS.
- Pandoc remains unavailable locally, so actual DOCX conversion was not run.

## RESTORE CHECKPOINT - 2026-08-27 - Register Table Exclusion
- DRS source-interface evidence now excludes tagged definitions that introduce register-map tables, including OCR-split variants using `regbank`.
- Register table content and its introductory definition are excluded from generated SRS/ARS/DRS outputs; source OCR extracts remain unchanged for provenance.
- Verified no `DDS_STBIO1_0013`, `regbank`, `Register Title`, or `OTP_PDN` occurrences in SRS, ARS, or DRS generated specifications.
- Full `python scripts/workflow_cli.py validate --all`: PASS.
- Pandoc remains unavailable locally, so DOCX generation was skipped.

## RESTORE CHECKPOINT - 2026-08-27 - Cross-Page Tagged Requirements
- Stage 1 tagged requirement extraction now continues across OCR page boundaries until the next tagged requirement marker, while ignoring page-number noise and stopping before the next numbered structural heading.
- `DDS_STBIO1_0147` now includes the continuation-page bullets for `CURR_SEL_TX_FRAME{n}` and `TX1_OUTAB_SEL_FRAME_{n}` through `TX4_OUTAB_SEL_FRAME_{n}` in Stage 1, SRS, and DRS.
- The Stage 1 Markdown writers normalize Unicode bullets to ASCII hyphens; the shared formatting validator treats wrapped lines as part of the active list block.
- Stage 1, Stage 2, Stage 2A, Stage 3 SRS, Stage 4 ARS, and Stage 5 DRS gates: PASS. Full `workflow_cli.py validate --all`: PASS.
- Pandoc remains unavailable locally, so DOCX generation was skipped.

## RESTORE CHECKPOINT - 2026-08-27 - Source Text Completeness
- Shared authored-content validation now ignores only generic extraction/layout artifacts, including HTML tags, `&nbsp;`, bullets, metadata markers, and generated `:.` punctuation.
- Exact Stage 1 source-ID sanitization preserves technical names such as `OTP_PRG10` and `PPG_ALC_CONFIG_PARAM_1` in authored SRS/DRS text.
- Regenerated DRS from the current SRS traceability matrix; `DDS_STBIO1_0147` retains all register names and list content.
- Final SRS, ARS, and DRS crosschecks: PASS. Python compilation: PASS.
- Pandoc is unavailable locally; DOCX generation remains skipped.

## RESTORE CHECKPOINT - 2026-08-26 - Descriptive Table Exclusion
Current change:
- SRS, ARS, and DRS readers now exclude non-normative descriptive table rows before authored ID allocation.
- The generic filter covers operating-mode, state, configuration-summary, timing-summary, and equivalent table evidence, plus malformed header-split table rows without an explicit `Requirement` marker.
- Explicit normative requirements and structural reset/clock-derived rows remain eligible.
- The rule is project-agnostic; no project IDs, names, or block names were added.
- Governance was updated in `.github/copilot-instructions.md` and `.github/skills/workflow-stage-gate/SKILL.md`.

Validation:
- Stage 1 gate: PASS.
- ARS generation and crosscheck: PASS.
- DRS generation and Stage 5 gate: PASS.
- SRS output no longer contains `DDS_STBIO1_1020` or the descriptive operating-mode table row.
- SRS crosscheck still reports duplicate `SRS-REQ` IDs for existing connection-matrix entries; this is unrelated to the table exclusion.
- Python diagnostics for the three downstream generators: clean.
- Pandoc is unavailable, so DOCX generation was skipped.

Next-session restore prompt:
"Load `STBIO_AI/local_memory/chat_handoff.md` and `STBIO_AI/local_memory/project_activity_log.md`. Restore the 2026-08-26 descriptive-table exclusion checkpoint. Preserve project-agnostic filtering, explicit Requirement-marker exceptions, Stage 1-only source reads, and Stage 2+ artifact-only execution. First verify SRS duplicate-ID status and run the full workflow validation before changing code."

## RESTORE CHECKPOINT - 2026-08-26
Project root: `STBIO_AI`.

Restore state:
- Stage 0, 1, 2, 2A, 3, 4, and 5 validators: PASS.
- Full validation command: `C:\Users\syslocadm1906\AppData\Local\Programs\Python\Python311\python.exe scripts\workflow_cli.py validate --all`.
- Stage 1 is the only direct source-spec reader; Stage 2+ is artifact-driven.
- Shared formatter: `scripts/validate_common_formatting.py`, called by every Stage 0-5 validator.
- SRS/ARS/DRS preserve source list order, numbered subsections, standard Markdown bullets, and blank paragraph boundaries around authored requirements and `Covers:`.
- DRS reconstructs reliable I/O and Parameter tables as native Markdown tables, excludes register tables, and post-processes generated DOCX tables with visible borders while keeping them editable.
- Pandoc is not installed locally; real DOCX generation was skipped. DOCX conversion requires Pandoc and the optional reference template.
- Latest source-faithful checks: `DRS-REQ-178`, `Sensor Hub I/O List`, `ADSP Parameter Table`, and `Covers: SRS-REQ-001` spacing before `[DRS-REQ-103]`.

Next-session restore prompt:
"Load `STBIO_AI/local_memory/chat_handoff.md` and `STBIO_AI/local_memory/project_activity_log.md`. Restore from the `RESTORE CHECKPOINT - 2026-08-26`. Preserve Stage 1-only source reads, Stage 2+ artifact-only execution, the shared Stage 0-5 formatting validator, source-faithful lists and tables, register-table exclusion, and editable bordered DOCX tables. Run the full workflow validation before changing code."

## 2026-08-26 Checkpoint - Shared Formatting and DOCX Tables
- Added `scripts/validate_common_formatting.py`; all Stage 0, 1, 2, 2A, 3, 4, and 5 validators call shared formatting checks while retaining stage-specific checks.
- Enforced final newlines, authored requirement separation, blank lines before generated lists, standard Markdown bullets, and visible spacing around `Covers:`. Unicode bullets remain allowed only inside fenced source evidence.
- SRS/ARS/DRS renderers preserve source list structure, including bullet order, numbered subsection markers such as `5.1`/`5.2`, and blank separation between header, statement/list, `Covers:`, and the next requirement.
- DRS reconstructs reliable I/O and parameter tables as native Markdown pipe tables; unreliable OCR remains fenced source evidence. Register tables are excluded generically when captions/headers contain `Register name`, `Register address`, `Register map`, `Register access`, `Register reset`, `Register description`, `Register value`, `Register table`, or equivalent `regmap` terms.
- DRS DOCX conversion post-processes `word/document.xml` to add visible borders to native editable Word tables and validates `w:tbl` elements. Pandoc was unavailable locally, so actual DOCX generation was skipped.
- Verified DRS `DRS-REQ-178`, `Sensor Hub I/O List`, `ADSP Parameter Table`, and the spacer after `Covers: SRS-REQ-001` before `[DRS-REQ-103] Requirement:`.
- Final validation: `python scripts/workflow_cli.py validate --all` PASS for Stage 0, 1, 2, 2A, 3, 4, and 5; affected Python files compile successfully.

## Latest Chat Bootstrap Prompt
Load this file and `STBIO_AI/local_memory/project_activity_log.md`. Preserve Stage 1-only source reads, Stage 2+ artifact-only execution, shared Stage 0-5 formatting validation, source list order, numbered subsection boundaries, standard Markdown bullets, blank paragraphs around authored headers and `Covers:`, native I/O/parameter tables when OCR is reliable, and register-table exclusion. DOCX conversion requires Pandoc; native Word tables must remain editable and have visible borders.

## 1) Workspace Snapshot
- Date: 2026-08-11
- Project root: STBIO_AI
- Active source spec: specs/st1vafe3bx.pdf
- Active local memory scope: local_memory/
- Sync script: scripts/sync_repo_memory_local.py
- RAG DB: artifacts/rag_st1vafe3bx/rag_index.sqlite

## 2) Implemented Workflow Baseline
- Stage 0: Ontology + gate
- Stage 1: Requirements extraction + taxonomy update + RAG/coverage crosschecks + gate
- Stage 2: Formal specs generation + specs crosscheck + gate
- Stage 2a: Micro-architecture synthesis + architectural crosscheck + gate
- Stage 3: SRS generation + markdown/LaTeX crosschecks + gate
- Stage 4: ARS generation + crosschecks + gate
- Stage 5: DRS generation + crosschecks + gate
- Stage 6: Cross-project architecture comparison

## 3) Stable Policy Rules
- Stage 1 is the only stage that can read source spec directly.
- Stage 2+ must be artifact-driven; guard: scripts/guard_stage2_plus_spec_independence.py.
- SRS/ARS/DRS authored entries are atomic with one-to-one Covers links.
- Authored requirement header format is bracketed: `[SRS-REQ-xxx] Requirement:`, `[ARS-REQ-xxx] Requirement:`, `[DRS-REQ-xxx] Requirement:`.
- Deprecated wording Linked requirements is rejected by checks.
- General requirement catalogs remain residual-only.
- DRS project-specific statements must follow: The <BlockName> block shall implement: <original requirement statement>.

## 4) Restored History Snapshot
- Latest full pass sequence (from stage result artifacts):
  - Stage 0 PASS at 2026-08-10 21:52:56
  - Stage 1 PASS at 2026-08-10 22:02:48
  - Stage 2 PASS at 2026-08-10 22:05:49
  - Stage 2a PASS at 2026-08-10 22:05:50
  - Stage 3 PASS at 2026-08-10 22:05:51
  - Stage 4 PASS at 2026-08-10 22:05:52
  - Stage 5 PASS at 2026-08-10 22:05:53
- Stage 6 architecture comparison executed multiple times on 2026-08-10 against MEMS_3axis_gyro with exit_code=0.

## 5) Key Metrics (Latest)
- Stage 1 extraction totals: 303 requirements
  - System: 65
  - Analog: 40
  - Digital: 198
- Stage 1 RAG quality:
  - exact: 231
  - warn: 63
  - fail: 9
- Stage 2a micro-architecture:
  - blocks: 12
  - interfaces: 13
  - requirement-to-block links: 303

## 6) Fast Resume Commands
1. python scripts/run_stage0_gate0.py
2. python scripts/run_stage1_requirements_gate1.py
3. python scripts/run_stage1_specs_gate2.py
4. python scripts/run_stage2_micro_arc_gate.py
5. python scripts/run_stage3_srs_gate.py
6. python scripts/run_stage4_ars_gate.py
7. python scripts/run_stage5_drs_gate.py
8. Optional: python scripts/workflow_cli.py arch-compare --project-to-compare MEMS_3axis_gyro

## 7) New Chat Bootstrap Prompt
Use this at the top of a new chat:

"Load local_memory/chat_handoff.md and continue from STBIO_AI latest checkpoint. Preserve Stage 1-only source read policy and keep Stage 2+ artifact-driven. Keep one-to-one Covers mapping and unique SRS-REQ/ARS-REQ/DRS-REQ IDs. Run script-first (generator -> crosscheck -> gate), then align docs/templates only if policy changed."

## 8) Restore Note
- This handoff was restored on 2026-08-11 from STBIO_AI artifacts/orchestrator stage result files and workflow_cli_runs.jsonl.
- Retry restore pass completed on 2026-08-11; checkpoint content was refreshed and verified against latest Stage 0-5 PASS results.

## 9) 2026-08-19 Checkpoint - GUI, Gates, and Spec Format
- Gate/validator alignment:
  - Hardened Stage 0/1/2/2a gate validation to enforce documented evidence and hard-rule failures rather than allowing false PASS states.
  - Stage 2a micro-architecture mapping restored to PASS by aligning uncovered requirements and `Decision: go` parsing.
  - Stage 1 direct source-read policy remains the only allowed source-spec read; Stage 2+ stays artifact-only.
- Workflow presentation/docs:
  - Refreshed workflow presentation generation and output, including latest stage wording and GUI description slide.
- GUI work area updates in `scripts/workflow_gui.py`:
  - Replaced requirement-list pane with Work Area navigator plus read-only file viewer.
  - Added visible horizontal scrollbars for Work Area navigation, local open-file viewer, workflow_cli Runs controls, execution/log views, diagram, chat, and CSV table view.
  - Added extension-aware syntax highlighting for text/code/markdown-style files.
  - Added Excel-like CSV viewer with read-only table layout, alternating rows, horizontal/vertical scrolling, and `requirements_summary.csv` ID-count popup.
  - Added Markdown internal-link jumps for generated heading slugs and explicit `{#anchor}` headings used by SRS navigation/TOC tables.
  - Added Ctrl+F find bar for open files: text/Markdown/code match highlighting plus CSV row search with Next/Prev navigation.
  - Added compact workflow diagram S5 dual path: normal `S4 -> S5` and req-only `S2a -> S5`; S5 right-click menu keeps both run options.
  - Added graceful Ctrl+C terminal handling for GUI shutdown.
- SRS/ARS/DRS requirement header format:
  - Removed old authored-entry format `Requirement ID: SRS-REQ-###` / `ARS-REQ-###` / `DRS-REQ-###`.
  - Generators now emit bracketed headers: `[SRS-REQ-001] Requirement:`, `[ARS-REQ-001] Requirement:`, `[DRS-REQ-001] Requirement:`.
  - Crosscheck scripts and gate validators now require the bracketed format and reject the old `Requirement ID:` form.
  - Updated gen-agent files and templates so instructions match generator/checker behavior.
  - Regenerated Stage 3, Stage 4, and Stage 5 artifacts with the new format.
- Latest 2026-08-19 validation:
  - `python scripts/workflow_cli.py run --stage 3`: PASS; SRS generated 203 requirements, mapped 203, unassigned 0.
  - `python scripts/workflow_cli.py run --stage 4`: PASS; ARS generated 10 requirements, mapped 10, unassigned 0.
  - `python scripts/workflow_cli.py run --stage 5`: PASS; DRS generated 200 requirements, mapped 200, unassigned 0.
  - `python -m py_compile` passed for modified GUI, generator, crosscheck, and validator scripts.
  - VS Code diagnostics reported no errors for touched GUI/checker files.
  - Pandoc is not available locally; DOCX generation remains skipped during Stage 3/4/5 runs.

## 10) Next Chat Bootstrap Prompt
Use this at the top of a new chat:

"Load STBIO_AI/local_memory/chat_handoff.md and continue from the 2026-08-19 checkpoint. Preserve Stage 1-only source-read policy and Stage 2+ artifact-only execution. Keep SRS/ARS/DRS authored entries in bracketed header format `[SRS-REQ-xxx] Requirement:`, `[ARS-REQ-xxx] Requirement:`, `[DRS-REQ-xxx] Requirement:` with one-to-one `Covers:` links. Use workflow_cli/gate scripts for validation and keep GUI changes in scripts/workflow_gui.py consistent with the Work Area navigator/viewer design."

## 11) 2026-08-19 Latest Checkpoint - Requirement Fidelity and Architecture Naming
- Authored SRS/ARS/DRS entries now place the requirement text directly below the bracketed header; the legacy authored `Statement:` field is removed.
- Upstream source IDs are kept in `Covers:` and are stripped from authored prose.
- Stage 1 preserves source requirement bullet lists as one requirement, allowing the full multiline list to flow into SRS, ARS, and DRS.
- SRS/ARS/DRS crosschecks and Stage 3/4/5 gates parse multiline authored statements, require `Covers:`, reject authored `Statement:`, and reject upstream IDs leaking into authored text.
- Project-specific architecture names are sourced from the Stage 2 inventory/profile rather than invented generic names. Current examples include `Smart FIFO`, `Sensor-Hub`, `Main Controller`, `ADC`, `IRQ logic`, `Regmap`, `PMU`, `BIST Controller`, and `I2C_SPI_AHB`.
- Updated policy and templates in `.github/copilot-instructions.md`, `.github/agents/`, and `templates/` to require architecture evidence and runtime inventory-driven name resolution. Example names are illustrative only.
- Regenerated Stage 2 through Stage 5 artifacts after the profile rename. Stage 2 micro-architecture, Stage 3 SRS, Stage 4 ARS, and Stage 5 DRS flows passed with mapped traceability and no unassigned requirements.
- Synchronized `artifacts/stage2_mirco_arc/micro_architecture_block_diagram.mmd` and `.md` with the current project-specific nodes and interaction matrix; stale generic labels were removed.
- Pandoc remains unavailable locally, so DOCX export is still skipped; Markdown, crosschecks, gates, Python compilation, and VS Code diagnostics are the available validation paths.

## 12) Latest Chat Bootstrap Prompt
Use this at the top of a new chat:

"Load STBIO_AI/local_memory/chat_handoff.md and continue from the latest 2026-08-19 checkpoint. Preserve Stage 1-only source reads and Stage 2+ artifact-only execution. Keep authored SRS/ARS/DRS entries in bracketed header format with direct multiline text, no authored `Statement:` field, and one-to-one `Covers:` links. Preserve source bullet lists as one requirement. Resolve project-specific block names from the Stage 2 inventory/profile and keep the micro-architecture diagrams synchronized with that inventory. Validate with crosscheck and gate scripts; DOCX export may be skipped when Pandoc is unavailable."

## 13) 2026-08-19 Generic-Name Crosscheck Checkpoint
- Removed the unsupported `Analog Front End` block from the Stage 2 profile, interaction matrix, block inventory regeneration path, and architecture diagrams.
- The source wording `Analog Front End Device` remains source-document text only; it is not treated as an architecture block name.
- Removed stale diagram edges and legacy nodes (`DCTRL`, `PWR`, `CAL`) that were not present in the current interaction matrix.
- Regenerated Stage 2 and Stage 3 artifacts; Stage 2 and Stage 3 gates/crosschecks passed. Stage 4 and Stage 5 had already passed after the same Stage 2 correction.
- Crosscheck found no `BufferingBlock`, `SensorInputBlock`, `ControlProcessingBlock`, or `SamplingInterfaceBlock` in architecture results, SRS/ARS/DRS artifacts, orchestrator reports, or docs.
- Next-step rule: use only labels supported by the active source matrix/inventory; do not replace missing evidence with generic names.

## 14) 2026-08-19 Latest Checkpoint - Connection-Matrix Traceability and Ownership Precedence
  - ADC ownership now requires explicit ADC evidence.
  - ADSP block ownership is preserved for digital signal processing content that lacks explicit ADC evidence.
  - Replaced project-coupled `XBAR` wording with generic `connection matrix` terminology in shared rule files.
  - Updated `.github/copilot-instructions.md` and `.github/skills/workflow-stage-gate/SKILL.md`; checks confirmed no remaining `XBAR` tokens in those common-rule files.
  - Stage 2 gate/crosscheck PASS with corrected ownership assignments.
  - Stage 3/4/5 runs PASS with corrected propagation into SRS/ARS/DRS.

## 15) 2026-08-19 Latest Checkpoint - ID-Only Connection Rows
- Corrected the Stage 2 connection-matrix interpretation using the Stage 1 OCR matrix artifact `artifacts/stage1_requirements/ocr_extracts/DDS_STBIO1_p031.txt`.
- Removed the false `Main Controller -> SENSOR HUB` interaction row: its corresponding matrix cell is blank and must not be treated as a connection.
- Kept `Main Controller -> Regmap` with only `DDS_STBIO1_0201`; IDs `[DDS_STBIO1_0202] [DDS_STBIO1_0219]` in the extracted requirement text are not assigned to the blank Sensor-Hub cell.
- Stage 2 generator now emits connection rows only when `Requirement IDs` is non-empty and validates configured connection rows before generation.
- Updated Stage 2 agent/checker instructions and common governance with the ID-only connection rule.
- Regenerated Stage 2, SRS, ARS, and DRS artifacts; all gates passed. Pandoc remains unavailable, so DOCX outputs remain skipped.

## 16) 2026-08-19 Latest Checkpoint - Table 7 Destination Alignment
- Corrected the Table 7 interpretation using PDF text coordinates: destination columns are `Regmap`, `SENSOR HUB`, `ISPU`, `FIFO`, and `ADSP`.
- The `Main Controller` source row has three real populated cells: `Main Controller -> Regmap` (`DDS_STBIO1_0201`), `Main Controller -> FIFO` (`DDS_STBIO1_0202`), and `Main Controller -> ADSP` (`DDS_STBIO1_0219`).
- The ADSP source row remains `ADSP -> Regmap` (`DDS_STBIO1_0203`), `ADSP -> SENSOR HUB` (`DDS_STBIO1_0204`), and `ADSP -> FIFO` (`DDS_STBIO1_0206`).
- Added the missing Main Controller FIFO and ADSP rows to `config/stage2_mirco_arc_profile.json` and regenerated `artifacts/stage2_mirco_arc/interaction_matrix.csv`.
- Stage 2, Stage 3, Stage 4, and Stage 5 gates passed after regeneration. Pandoc remains unavailable, so DOCX outputs remain skipped.

## 17) 2026-08-19 Latest Checkpoint - Matrix Downstream Contract and Block Functions
- SRS emits authored SRS requirement IDs for every populated connection-matrix cell.
- ARS/DRS connection-matrix entries are owned only by the matrix source-row block; their `Covers:` link is the corresponding authored SRS matrix requirement, not the raw Stage 1 matrix ID.
- DRS matrix statements must explicitly name the destination connection, preventing generic descriptions and incorrect upstream ownership.
- This policy is codified in common Copilot instructions, workflow-stage-gate skill, SRS/ARS/DRS generator agents, and ARS/DRS crosscheck agents.
- `config/stage2_mirco_arc_profile.json` is the authoritative curated description source for `artifacts/stage2_mirco_arc/block_inventory.csv`.
- All block functions were reviewed against Stage 1 evidence. Notable corrections:
  - Sensor-Hub operates an external-target I2C master, not a generic analog-input acquisition block.
  - Smart FIFO provides Unique/Multiple-mode FIFO storage with AHB/memory access and Sensor-Hub data formatting.
  - BIST Controller controls BIST modes and ADC/OTP test operations.
  - I2C_SPI_AHB bridges I2C/SPI transactions to constrained AHB reads/writes.
  - PMU sequences POR-driven LDO1V8 enable, 64/32 kHz and 16 MHz clocks, clock-ready signals, and digital reset release.
- SRS/ARS/DRS general-description renderers now use the inventory `Function` field as authoritative; prior behavior incorrectly synthesized descriptions from noisy linked requirement text.
- Regenerated Stage 2 through Stage 5: Stage 2 analyzed 205 requirements with 0 uncovered and `go`; SRS, ARS, and DRS gates all PASS. Pandoc remains unavailable, so DOCX exports are skipped.

## 18) Latest Chat Bootstrap Prompt
Use this at the top of a new chat:

"Load STBIO_AI/local_memory/chat_handoff.md. Preserve Stage 1-only source reads and Stage 2+ artifact-only execution. Treat the Stage 2 profile and block inventory Function fields as curated architecture contracts; regenerate Stage 2 before downstream specs after changing them. For connection-matrix requirements, SRS authors the matrix contract and ARS/DRS use source-row ownership plus the matching SRS matrix ID in `Covers:`. Validate through the appropriate stage gate scripts."

## 19) 2026-08-20 Latest Checkpoint - Function-Only Downstream Contract
- Removed the project-specific `[TO: IPOS_PMU]` and PMU source-heading ownership shortcuts from `scripts/run_drs_gen_spec_agent.py`. DRS no longer derives ownership from source tags or source sections.
- DRS generation now treats `artifacts/stage2_mirco_arc/block_inventory.csv` as the ownership authority: broad Stage 2 traceability mappings are only candidate owners, and a candidate is retained only when its requirement text has supported terms in that block's current `Function`. Unsupported candidates are written as `Unassigned`.
- SRS, ARS, and DRS crosscheckers now validate the same contract: non-empty inventory Functions, exact generated `General functional description` equality, known owners, and Function support for non-matrix trace rows. Matrix-derived rows are exempt from lexical Function matching and remain governed by the interaction-matrix source-row contract.
- ARS and DRS block classification in the crosscheckers now uses only the inventory `Function` field; inputs, outputs, interfaces, and linked-requirement lists cannot classify or establish ownership.
- Removed fixed project identifiers and project-specific requirement examples from reusable SRS generation text and SRS/ARS/DRS agent instructions. DOCX reference templates are now explicit runtime options rather than a project-specific default.
- Updated `.github/copilot-instructions.md`, `.github/skills/workflow-stage-gate/SKILL.md`, and SRS/ARS/DRS crosscheck-agent instructions to require Function-only ownership and project-agnostic reusable logic.
- Validation completed: Python compilation and VS Code diagnostics passed for all six modified generators/crosscheckers; scans found no project-specific literals in the reusable SRS/ARS/DRS scripts or agent instructions.
- Current crosscheck state: SRS, ARS, and DRS crosschecks intentionally report FAIL against existing generated artifacts because stale broad mappings and unsupported owners remain. Regenerate Stage 2, then Stage 3/4/5, and review the resulting unassigned requirements before gate sign-off.
- Stage 3 follow-up: `run_srs_gen_spec_agent.py` was aligned with the Function-only contract. Non-matrix SRS owners are filtered through inventory Functions before traceability and markdown generation; matrix-derived IDs retain the interaction-matrix path. Stage 3 full flow and gate now PASS with 205 requirements, 181 mapped, and 24 explicitly unassigned.
- Stage 4/5 follow-up: ARS fallback ownership (`PowerDomain`, `PowerIntegrityManager`, `SensorAcquisition`) was removed. ARS and DRS generators now classify blocks from inventory Function text only; ARS/DRS crosschecks allow explicit `Unassigned` results while rejecting unsupported named owners. Stage 4 and Stage 5 full flows now PASS. Current outputs: ARS 3 mapped/0 unassigned; DRS 203 generated/173 mapped/30 unassigned. Pandoc remains unavailable, so DOCX export is skipped.

## 21) 2026-08-20 Consolidated Checkpoint - New Chat Restore
- Stage 2 profile and `artifacts/stage2_mirco_arc/block_inventory.csv` Function fields are the curated architecture source of truth. Regenerate Stage 2 before downstream specifications after changing profile functions.
- Stage 2+ remains artifact-driven. Stage 1 is the only stage allowed to read the source specification directly; `scripts/guard_stage2_plus_spec_independence.py` protects this rule.
- SRS, ARS, and DRS block descriptions must copy the matching inventory `Function` field exactly. Empty Functions are blocking defects.
- SRS, ARS, and DRS non-matrix ownership must be supported by the owning inventory Function. Broad `Block(s)` traceability is candidate evidence only; source headings, source tags, signal/IP names, interfaces, inputs/outputs, and linked-requirement lists cannot establish ownership.
- SRS generator now filters non-matrix owners by inventory Function; matrix-derived requirements retain exact interaction-matrix source-row ownership.
- ARS generator no longer has project-specific fallback owners. Unsupported ARS mappings become `Unassigned`.
- DRS no longer searches for `[TO: IPOS_PMU]` or PMU source-heading evidence. Unsupported DRS mappings become `Unassigned`.
- SRS, ARS, and DRS generators and crosscheckers classify blocks from Function text only. Crosscheckers validate exact descriptions, known owners, Function support, and matrix exceptions.
- Explicit `Unassigned` traceability is preserved and counted as an inventory/mapping defect; it is not converted into an invented owner.
- Removed project-specific reusable-code content: fixed project identifiers/examples, fixed DOCX template default, PMU/IPOS shortcuts, and ARS fallback block names.
- Updated common rules, workflow-stage-gate skill, SRS/ARS/DRS generation-agent instructions, and SRS/ARS/DRS crosscheck-agent instructions.
- Validation completed today:
  - Stage 3 SRS full flow and gate: PASS; 205 generated, 181 mapped, 24 unassigned.
  - Stage 4 ARS full flow and gate: PASS; 3 generated, 3 mapped, 0 unassigned.
  - Stage 5 DRS full flow and gate: PASS; 203 generated, 173 mapped, 30 unassigned.
  - SRS LaTeX crosscheck: PASS.
  - Python compilation and VS Code diagnostics: PASS for all modified SRS/ARS/DRS generators and crosscheckers.
  - Project-specific literal scan: clean in reusable SRS/ARS/DRS scripts and agent instructions.
  - Pandoc is unavailable; DOCX conversion is intentionally skipped.

## 22) New Chat Bootstrap Prompt
Use this exact prompt to restore today’s state:

"Load STBIO_AI/local_memory/chat_handoff.md and STBIO_AI/local_memory/project_activity_log.md. Continue from the 2026-08-20 Consolidated Checkpoint. Preserve Stage 1-only source reads and Stage 2+ artifact-only execution. Treat the current Stage 2 profile and block_inventory.csv Function fields as the sole non-matrix ownership authority. Do not restore project-specific source-tag, source-heading, signal/IP, interface, linked-requirement, PMU/IPOS, or fallback-owner shortcuts. Regenerate Stage 2 before downstream stages after profile changes. Then validate SRS, ARS, and DRS with their full gate scripts. Keep unsupported requirements Unassigned and report them as inventory/mapping defects. Preserve exact Function descriptions, matrix source-row ownership, authored bracketed requirement headers, and one-to-one Covers links."

## 20) Next Chat Bootstrap Prompt
Use this at the top of a new chat:

"Load STBIO_AI/local_memory/chat_handoff.md and continue from the 2026-08-20 Function-only downstream contract checkpoint. Treat the current Stage 2 profile and block inventory `Function` fields as the sole non-matrix ownership authority. Regenerate Stage 2 first after profile changes, then regenerate and crosscheck SRS, ARS, and DRS. Do not restore source-tag, source-heading, linked-requirement, signal/IP, or project-specific ownership shortcuts. Leave unsupported requirements unassigned and report them as inventory/mapping defects."

## 23) 2026-08-20 Latest Checkpoint - Digital Block Taxonomy Precedence
- Added project-independent block-domain taxonomy rules to `.github/copilot-instructions.md` and `.github/skills/workflow-stage-gate/SKILL.md`.
- Protocol/bus terms `I2C`, `SPI`, `AHB`, `AXI`, `APB`, `UART`, `JTAG`, `serial`, `protocol`, and `bus` are authoritative digital indicators when present in block architecture evidence.
- Processor terms `processor`, `CPU`, `microprocessor`, `core`, and `digital` are also authoritative digital indicators.
- These digital indicators take precedence over generic analog terms from connected requirements or mixed-signal system context. `I2C_SPI_AHB` and `ISPU` therefore classify as `digital_or_system`; no source figure-only inference is used.
- Synchronized the taxonomy vocabulary in `config/stage2_mirco_arc_profile.json` and all SRS/ARS/DRS generators and crosscheckers.
- Regenerated Stage 3 SRS, Stage 4 ARS, and Stage 5 DRS; all generation and crosschecks passed. Pandoc remains unavailable, so DOCX export is skipped.

## 24) Latest Chat Bootstrap Prompt
Use this at the top of a new chat:

"Load STBIO_AI/local_memory/chat_handoff.md and continue from the 2026-08-20 digital block taxonomy checkpoint. Preserve Stage 1-only source reads and Stage 2+ artifact-only execution. Treat protocol/bus and processor terms as authoritative digital-domain evidence; specifically keep I2C/SPI/AHB bridges and processors in the digital taxonomy even in mixed-signal systems. Validate SRS/ARS/DRS with their generators and crosschecks."

## 25) 2026-08-20 Latest Checkpoint - Reset/Clock Tables and Artifact-Specific IDs
- Stage 1 reset/clock table extraction is structural and preserves the original table requirement ID, source signal, destination/target hierarchy path, operation, and optional frequency/F max evidence.
- Derived reset/clock statements retain the exact hierarchy path from the source table; paths must not be simplified or invented.
- Derived rows include `derivation_kind`, `table_line_info`, `source_req_id`, and provenance notes. Structural table derivations are warnings, not lexical RAG failures.
- Stage 1-only source reading and Stage 2+ artifact-only execution remain mandatory.
- Downstream authored IDs are artifact-specific: SRS traceability uses `SRS-REQ-###`, DRS traceability uses `DRS-REQ-###`. The original table ID remains in `source_req_id` and `Covers`.
- Example reset propagation for `DDS_STBIO1_1053`: SRS matrix row uses `SRS-REQ-048`; DRS matrix row uses `DRS-REQ-047`; both preserve the exact reset connection statement and cover the original source ID.
- Updated generators: `scripts/run_srs_gen_spec_agent.py` (`_build_srs_ids`) and `scripts/run_drs_gen_spec_agent.py` (`_build_drs_id_map`). DRS numbering documentation now describes `DRS-REQ-###` authored IDs and source IDs separately.
- Validation completed: `python -m py_compile` passed; Stage 3 SRS full flow/gate PASS; Stage 5 DRS full flow/gate PASS; SRS/DRS matrices contain no `DIG-RQ-` rows. Pandoc is unavailable, so DOCX export remains skipped.

## 26) 2026-08-21 Latest Checkpoint - Table-Derived Clock/Interrupt Statements
- Common policy in `.github/copilot-instructions.md` and `.github/skills/workflow-stage-gate/SKILL.md` now requires OCR table analysis for every configured requirement-ID row, including table title, headers, and continuation-page context.
- Stage 1 reset/clock derivation is generic and preserves exact source/target hierarchy paths, frequency, and clock-gating cells. A `No` gating cell is rendered as `without clock gating`; non-`No` content is rendered as `with clock gating <cell text>`.
- Interrupt rows follow the required form: `The <Interrupt> interrupt shall be connected to <Description> to bit <bit>.` The old inserted `label` token was removed.
- SRS and DRS consume the structural Stage 1 statement and route reset/clock rows to the runtime-resolved power/clock/reset owner and interrupt rows to the runtime-resolved processor/controller/interrupt owner. No downstream source-spec read is introduced.
- Removed project-specific controller aliases, exact PMU-name shortcuts, and hierarchy literals from reusable SRS/ARS/DRS generators. Runtime Stage 2 inventory artifacts remain the ownership authority.
- Validation: Stage 3 SRS gate PASS. `DDS_STBIO1_1024` in SRS and regenerated DRS traceability contains source, target, `16 MHz`, and clock-gating text. Stage 5 DRS generation completed, but Gate 5 is currently blocked only by unrelated unmapped IDs `DDS_STBIO1_0201`, `DDS_STBIO1_0202`, `DDS_STBIO1_0211`, and `DDS_STBIO1_0219`.
- Known follow-up: some reset-derived rows can still render under more than one downstream block in Markdown because of broad Stage 2 mapping; traceability and ID namespaces are correct, but ownership de-duplication remains a quality improvement.

## 26) Latest Chat Bootstrap Prompt
Use this at the top of a new chat:

"Load STBIO_AI/local_memory/chat_handoff.md and STBIO_AI/local_memory/project_activity_log.md. Continue from the 2026-08-20 Reset/Clock Tables and Artifact-Specific IDs checkpoint. Preserve exact reset/clock hierarchy paths and table provenance, Stage 1-only source reads, and Stage 2+ artifact-only execution. Keep original source IDs in `source_req_id`/`Covers`, while SRS uses `SRS-REQ-###` and DRS uses `DRS-REQ-###`. Validate through the SRS/DRS full gate scripts and address remaining reset-derived ownership duplication without changing source wording."

## 27) 2026-08-21 Local Memory Restore Checkpoint
- Restored local-memory continuity from the existing `local_memory/` files, current DDS_STBIO1 artifacts, and orchestrator run history.
- Active source specification remains `specs/DDS_STBIO1.pdf`; active RAG index remains `artifacts/rag_DDS_STBIO1/rag_index.sqlite`.
- Current Stage 1 artifact state: 185 requirements, tagged-preserve IDs only, coverage crosscheck pass, RAG exact 178, RAG warn 7, RAG fail 0, rule-check fail 0.
- Current Stage 2a artifact state: 185 requirements analyzed, 14 blocks with assigned requirements, 0 potentially unassigned, architecture crosscheck decision `go`, blocking findings none.
- Latest orchestrator pass sequence on 2026-08-20: Stage 0/1/2/2a PASS at 17:52-17:53, Stage 3 PASS at 17:53:14, Stage 4 PASS at 17:58:56, Stage 5 PASS at 17:59:01.
- Current SRS/DRS reset-clock ID namespace rule is active: original source IDs stay in `source_req_id`/`Covers`; authored downstream rows use `SRS-REQ-###` and `DRS-REQ-###`.
- Current quality state remains intentional: unsupported requirements stay `Unassigned` instead of receiving source-tag, source-heading, signal/IP, interface, linked-requirement, PMU/IPOS, or fallback-owner shortcuts.
- Pandoc remains unavailable in the local environment; DOCX export is expected to be skipped while Markdown, CSV, LaTeX, crosscheck, and gate artifacts remain the validation surface.

## 28) Latest Chat Bootstrap Prompt
Use this at the top of a new chat:

"Load STBIO_AI/local_memory/chat_handoff.md and STBIO_AI/local_memory/project_activity_log.md. Continue from the 2026-08-21 local memory restore checkpoint. Preserve Stage 1-only source reads and Stage 2+ artifact-only execution. Treat Stage 2 profile and `block_inventory.csv` Function fields as the sole non-matrix ownership authority. Preserve structural reset/clock table provenance and exact hierarchy paths, keep original source IDs in `source_req_id`/`Covers`, and use authored `SRS-REQ-###`, `ARS-REQ-###`, and `DRS-REQ-###` namespaces downstream. Keep unsupported requirements `Unassigned`; do not restore source-tag, source-heading, signal/IP, interface, linked-requirement, PMU/IPOS, or fallback-owner shortcuts. Validate with the relevant workflow_cli/gate scripts."

## 29) 2026-08-21 Reset/Clock Owner Cascade Checkpoint
- Reset/clock table-derived requirements now resolve to the current project's power/clock/reset owner from Stage 2 inventory/profile: PMU when PMU is the clock/reset sequencer, otherwise the project-specific clock/reset-management block.
- The rule is codified in `.github/copilot-instructions.md`, `.github/skills/workflow-stage-gate/SKILL.md`, and SRS/ARS/DRS generation-agent guidance.
- SRS/ARS/DRS generators now carry Stage 1 `derivation_kind`, `evidence_type`, and `notes` metadata and apply the reset/clock owner exception before normal Function-only ownership filtering.
- SRS/ARS/DRS crosscheckers load Stage 1 summary metadata and allow the same exception only for reset/clock structural derivations assigned to the resolved power/clock/reset owner.
- SRS and DRS block-section grouping now uses the same exception, so reset/clock rows appear under PMU rather than in residual unmapped sections for STBIO_AI.
- Validation completed: `python -m py_compile` passed; Stage 3 SRS PASS; Stage 4 ARS PASS; Stage 5 DRS PASS. STBIO_AI reset IDs `DDS_STBIO1_1050`, `DDS_STBIO1_1051`, `DDS_STBIO1_1052`, `DDS_STBIO1_2053`, and `DDS_STBIO1_1053` are PMU-owned in SRS and DRS traceability.

## 30) Latest Chat Bootstrap Prompt
Use this at the top of a new chat:

"Load STBIO_AI/local_memory/chat_handoff.md and STBIO_AI/local_memory/project_activity_log.md. Continue from the 2026-08-21 reset/clock owner cascade checkpoint. Preserve Stage 1-only source reads and Stage 2+ artifact-only execution. Treat Stage 2 profile and `block_inventory.csv` Function fields as the sole non-matrix ownership authority, except reset/clock table-derived requirements with structural Stage 1 provenance, which belong to the current project's power/clock/reset owner from Stage 2 inventory/profile: PMU when PMU is the clock/reset sequencer, otherwise the project-specific clock/reset-management block. Keep exact reset/clock hierarchy paths and source IDs in `source_req_id`/`Covers`; use authored `SRS-REQ-###`, `ARS-REQ-###`, and `DRS-REQ-###` namespaces downstream. Validate with the relevant workflow_cli/gate scripts."

## 31) 2026-08-21 Reset/Clock Statement Wording Propagation
- Reloaded updated `.github/copilot-instructions.md` and workflow-stage-gate reset/clock rules.
- Stage 1 reset/clock table derivation now writes statements as `The <source> signal shall be connected to the <destination> signal`, preserving optional frequency/F max and clock-gating column text when OCR exposes those fields.
- SRS and DRS generation-agent guidance now includes the updated reset/clock statement wording and `Covers:` rule.
- SRS and DRS block rendering now normalizes legacy reset/clock structural statements into the updated source/destination signal wording.
- Regenerated Stage 1, Stage 3 SRS, and Stage 5 DRS. Stage 3 and Stage 5 gates PASS. Stage 2 command returned no visible output and did not refresh its result artifact; SRS/DRS propagation was validated directly from refreshed Stage 1 plus current Stage 2 inventory.
- Verified STBIO_AI reset-derived IDs `DDS_STBIO1_1050`, `DDS_STBIO1_1051`, `DDS_STBIO1_1052`, `DDS_STBIO1_2053`, and `DDS_STBIO1_1053` render under PMU in SRS and DRS with the updated signal wording and PMU traceability.

## 32) Latest Chat Bootstrap Prompt
Use this at the top of a new chat:

"Load STBIO_AI/local_memory/chat_handoff.md and STBIO_AI/local_memory/project_activity_log.md. Continue from the 2026-08-21 reset/clock statement wording propagation checkpoint. Preserve Stage 1-only source reads and Stage 2+ artifact-only execution. Reset/clock connectivity table rows with source and destination/target fields derive requirements using `The <source> signal shall be connected to the <destination> signal`, appending exact frequency/F max and clock-gating column text when present. Assign those derived requirements to the current project's power/clock/reset owner from Stage 2 inventory/profile, PMU for STBIO_AI. Keep source IDs in `source_req_id`/`Covers`, use authored SRS/ARS/DRS namespaces downstream, and validate SRS/DRS with their gates."

## 33) 2026-08-21 Compact Reset/Clock and Interrupt Rule Patch
- Applied compact, file-local patches to avoid multi-file patch collisions.
- Removed invented absent clock-gating output. Reset/clock derived statements include clock-gating text only when the source table exposes it.
- Added interrupt table derivation from the source table's `Interrupt`, `bit`, and `Description` columns only. Derived interrupt rows preserve the original table requirement ID in `source_req_id`/`Covers`.
- Added interrupt structural-table exception to Stage 1 RAG crosscheck and SRS/DRS ownership checks. SRS/DRS route those rows only to a matching current Stage 2 inventory owner; for STBIO_AI this resolves to `IRQ logic`.
- Validation completed with direct launcher calls because the stage runner's hardcoded Python path is unstable in the current terminal: Stage 1 generation PASS, Stage 1 RAG/coverage/gate PASS, Stage 3 SRS gate PASS, Stage 5 DRS gate PASS.

## 34) Latest Chat Bootstrap Prompt
Use this at the top of a new chat:

"Load STBIO_AI/local_memory/chat_handoff.md and STBIO_AI/local_memory/project_activity_log.md. Continue from the 2026-08-21 compact reset/clock and interrupt rule patch checkpoint. Execute the current `.github/copilot-instructions.md` and workflow-stage-gate rules exactly: do not invent absent clock-gating text; derive reset/clock and interrupt table requirements only from table columns; preserve source IDs in `source_req_id`/`Covers`; assign reset/clock rows to the current power/clock/reset owner and interrupt rows to the matching current Stage 2 inventory owner. Validate with direct Python launcher commands if the stage runner's hardcoded Python path fails."

## 35) 2026-08-21 Checkpoint - Centralized SRS/ARS/DRS Authored IDs
- The general authored-ID policy is centralized in `.github/copilot-instructions.md` and `.github/skills/workflow-stage-gate/SKILL.md`.
- SRS, ARS, and DRS authored IDs must use their artifact-local namespace with exactly three decimal digits: `SRS-REQ-001`-`SRS-REQ-999`, `ARS-REQ-001`-`ARS-REQ-999`, and `DRS-REQ-001`-`DRS-REQ-999`.
- Removed duplicated ID-format rules from SRS/ARS/DRS generation and crosscheck agent files. Generators, crosscheckers, and Stage 3/4/5 validators enforce the shared pattern, uniqueness, bracketed headers, and traceability alignment.
- Regenerated downstream artifacts after the policy simplification.
- Validation: Stage 3 SRS PASS, Stage 4 ARS PASS, Stage 5 DRS PASS; no permissive variable-width authored-ID regex remains in the scripts; diagnostics are clean for all modified SRS/ARS/DRS scripts.
- DOCX conversion remains skipped because Pandoc is unavailable locally; Markdown, CSV, crosschecks, and gates pass.

## 36) Latest Chat Bootstrap Prompt
Use this at the top of a new chat:

"Load STBIO_AI/local_memory/chat_handoff.md and STBIO_AI/local_memory/project_activity_log.md. Continue from the 2026-08-21 centralized SRS/ARS/DRS authored-ID checkpoint. Treat `.github/copilot-instructions.md` and `.github/skills/workflow-stage-gate/SKILL.md` as the only authored-ID policy authority: use exactly three digits in artifact-local `SRS-REQ-###`, `ARS-REQ-###`, and `DRS-REQ-###` IDs, preserve upstream source IDs only in `source_req_id`/`Covers`, and validate with the Stage 3, Stage 4, and Stage 5 full gate runners."

## 37) 2026-08-21 Restore Checkpoint - Local Memory + Chat Handoff
- Restore request executed from the active STBIO_AI workspace.
- Verified required local memory files are present: `local_memory/chat_handoff.md`, `local_memory/project_activity_log.md`, `local_memory/environment.md`, and `local_memory/sync_manifest.json`.
- Synced local-memory manifest via `python scripts/sync_repo_memory_local.py`; result: `Memory sync: PASS (local files=3)`.
- Restored continuity baseline remains checkpoint-backed by local memory and current artifacts; no policy rollback was introduced.

## 38) Latest Chat Bootstrap Prompt
Use this at the top of a new chat:

"Load STBIO_AI/local_memory/chat_handoff.md and STBIO_AI/local_memory/project_activity_log.md. Continue from the 2026-08-21 restore checkpoint. Keep Stage 1-only source reads, Stage 2+ artifact-only execution, and the centralized authored-ID policy (`SRS-REQ-###`, `ARS-REQ-###`, `DRS-REQ-###`). Preserve source IDs only in `source_req_id`/`Covers` and validate changes with the stage gate runners."

## 39) Latest Restore Checkpoint - DCC Enumeration Exclusion (2026-08-27)
- Stage 1 now excludes non-normative encoded-value/table enumerations before tagged DDS requirement records are created. `DDS_STBIO1_395` is therefore absent from the active Stage 1 catalog and all dependent SRS/ARS/DRS traceability.
- Do not infer DCC requirements, block relationships, or DDS associations from partial OCR, page proximity, or unreadable image/table evidence. Create image-derived requirements only after a readable source image exposes the complete function names and relationships; preserve explicit image provenance and leave DDS coverage empty unless the image explicitly supplies it.
- Preserve the existing staged contract: Stage 1 is the only direct source-spec reader; Stage 2+ is artifact-driven. Keep Function-only ownership for ordinary downstream requirements, matrix source-row ownership for populated connection cells, and explicit `Unassigned` for unsupported mappings.
- Current regenerated validation: Stage 1 PASS (185 tagged requirements, 0 generated IDs); Stage 2 PASS; Stage 2A PASS (185 analyzed, 0 uncovered, `go`); Stage 3 PASS (142 generated); Stage 4 PASS; Stage 5 PASS. Source-keyed DRS-to-SRS coverage also passes.
- `SRS-REQ-042` and its DRS mapping resolve to `DDS_STBIO1_0014`. Do not restore the former shifted `_042` association.
- Pandoc and a usable local PDF renderer are unavailable. DOCX regeneration/visual verification and DCC image inspection remain pending until those capabilities or a readable rendered source image are provided.

### Next Chat Bootstrap Prompt
"Load `STBIO_AI/local_memory/chat_handoff.md` and `STBIO_AI/local_memory/project_activity_log.md`. Continue from the 2026-08-27 DCC enumeration exclusion checkpoint. Preserve Stage 1-only source reads and Stage 2+ artifact-only execution. Keep `DDS_STBIO1_395` excluded as a non-normative encoded enumeration; do not infer DCC functions or DDS links from partial OCR or unreadable images. Require readable full image labels and explicit provenance before adding image-derived requirements. Preserve Function-only ownership, matrix source-row ownership, artifact-local SRS/ARS/DRS IDs, and source-keyed DRS-to-SRS validation. Current Stage 0-5 gates pass; Pandoc/PDF rendering is unavailable, so DOCX and image verification remain pending."

## 40) Project-Agnostic Spec Generation (2026-08-27)
- SRS, ARS, and DRS generators use the common `config/project_context.json` `project_name` field for document titles/subtitles; generated STBIO output remains controlled by configuration rather than reusable code.
- Removed the final hard-coded `STBIO` example from `templates/SRS_gen_AI_template_prompt.md`. Reusable SRS/ARS/DRS generation surfaces contain no project-specific STBIO literals.
- New projects must initialize `project_name` in their own common `config/project_context.json`; do not add project names to generators, agent instructions, or templates.
- The common project config also initializes `ars_document_author` and `drs_document_author`; current values are `ARS Gen Spec Agent` and `DRS Gen Spec Agent`. ARS and DRS generators read their dedicated fields.
