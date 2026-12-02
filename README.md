# Requirements workflow source export

The export does not include operational source documents, approved snapshots or published artifacts. Supply them locally through the workflow's normal configuration and approval process.

On the first Stage 5 run, DRS generation checks the new Markdown and DOCX against
the selected snapshot and document contract, then captures their local table
preservation baseline. Keep that baseline with the DRS contract metadata for
later runs; do not copy it from another project.

This is a source checkpoint, not an approved release. The example configuration
contains no authority, and a full S0-to-Final-SysML run from a clean clone has
not been certified.

## Start a project

1. Create and activate a Python 3.11 virtual environment, then install
   `requirements.txt`. On Windows, create it with `py -3.11 -m venv .venv`.
2. Copy `config/project_context.example.json` to
   `config/project_context.json` and set a unique `project_name`.
3. Copy `config/domain_vocabulary.example.json` to
   `config/domain_vocabulary.json` and add only vocabulary approved for the
   local project.
4. Set `sysml_model_path` to the intended system-model filename directly under
   `artifacts/stage2_mirco_arc/sysml/`. Its filename stem determines the
   generated root SysML definition and the structural owner used for source
   `I/O List` tables. If an architecture-model manifest exists, its model path
   must match this setting.
5. Put the new project's source documents in the ignored `specs/` directory
   and set `source_spec_path` in `config/project_context.json` to the primary
   document (for example, `specs/primary.pdf`). Use a PDF for the full
   architecture workflow: Stage 2 verifies the immutable cached PDF source.
   HTML input is supported for early extraction and validation but cannot
   supply that cache. If the source uses explicit
   requirement IDs, set `requirement_id_rules.source_req_id_patterns` and
   `requirement_id_rules.table_req_id_patterns` to lists of regexes matching
   the IDs used in the text and tables. Keep captions and figure legends
   separate from unrelated table rows. If bracketed source IDs are used
   without a `Requirement` label, set `requirement_id_rules.tag_requires_label`
   to `false` for that source convention.
6. Copy `config/stage2_mirco_arc_profile.example.json` to
   `config/stage2_mirco_arc_profile.json`. Replace the example block definitions
   and mapping terms with the project's initial taxonomy, keeping the
   `Unassigned` placeholder. The project context points Stage 2 at this same
   file. Stage 1 updates the local seed; it is not an approved architecture
   or a snapshot. Describe real interfaces, interactions and functions during
   architecture review, before approval.
   To link source requirements to architecture roles in Stage 0, define
   the local `config/ontology_role_taxonomy.json` using the role names in
   the source (for example, `{"role_groups":{"equipment":["Control Unit"]}}`).
   These links are evidence for review, not approved mappings.
   Before Stage 2A, review the source for a connection matrix and record
   its edges in `artifacts/stage1_requirements/source_matrix_edges.csv`
   with the columns `source_req_id,from_block,to_block`. Use a header-only
   CSV only if the reviewed source has no connection matrix.
7. Run `python scripts/workflow_cli.py init-db` to initialize the local
   canonical SQLite database (`data/canonical/canonical_store.sqlite`).
   In a fresh clone only the migration history is populated. Running the
   command again applies any pending migrations; it does not import data or
   reset an existing database. Keep one clone and one canonical database
   per project. Do not copy a database, approval or snapshot into a new project.
8. Prepare and validate the first requirements summary with
   `python scripts/workflow_cli.py run --stage 1`. It builds the OCR extracts
   and the RAG index from the new source documents, separately from the
   canonical database. Set `ocr_index_path` in the local project context
   to `artifacts/stage1_requirements/ocr_extracts/index.csv` for Stage 0
   caption-to-evidence checks. The Stage 0 ontology runner consumes that summary;
   on a fresh project, run `python scripts/workflow_cli.py run --stage 0`
   after the summary is validated. Run `python scripts/workflow_cli.py --help`
   for the other stages and validators, or open the local GUI with
   `python scripts/workflow_gui.py`.
9. After reviewing the passing Stage 1 summary against the source, admit
   the primary requirements with
   `python scripts/ingest_primary_canonical.py --reviewer "<reviewer>"`.
   This is an approval step, not part of `init-db`. Run Stage 2 after
   canonical intake; downstream generation still requires the normal
   architecture mapping review and approved snapshot.
   Before freezing, check that the source PDF includes descriptive evidence
   for the SRS overview: system purpose, capabilities, architectural
   domains, external boundaries and operating concept. Review the
   extracted descriptive content and approve its applicable SRS
   destinations in the architecture workbook. Normative mappings alone
   do not supply this prose. If the evidence is missing, revise the source
   and repeat the normal intake and review rather than editing the
   snapshot or generated SRS.
   For a CLI-only run, before Stage 6 derive the source port catalog with
   `python scripts/extract_source_io_catalog.py`. Use the reviewed inventory
   names in source I/O table titles; the extractor normalizes spelling
   separators but does not infer a block from project-specific aliases.
   Resolve any ownership findings before generating the structural SysML models
   with `python scripts/generate_architecture_sysml.py --snapshot-id "<snapshot-id>"`.
   Use the same approved snapshot as for the specifications. The IPOS gates
   check the corresponding block models; this is separate from Final SysML.
   Keep source documents, generated indexes, approved snapshots and runtime
   configuration out of version control.

The example uses a synthetic project identity and contains no source data or
authority. Approval and snapshot selection still use the normal workflow gates.

## Architecture Mapping Review text

The review sync checks exact requirement text and generated previews against
the CSV, visible worksheet and hidden baseline. Edit the decision fields, not
the generated text. If a project has an explicitly approved snapshot with
complete text, set its ID in the local `architecture_mapping_text_snapshot_id`
setting. Stage 2 uses it only for a verified strict prefix with unambiguous
source linkage, and a changed statement requires a fresh review decision.

## Optional Stage 1 tagged-source recovery

For a project with an explicitly reviewed recovery, create `config/stage1_tagged_recoveries.local.json`. Do not version the file. The keys must match the configured table requirement ID pattern; values are the reviewed wording from the active source:

```json
{
  "approved_statements": {
    "DEMOREQ100": "The example control shall retain its selected mode."
  }
}
```

Without this file no recovery exceptions apply. Recovered entries require a matching tag in the current OCR index. A normally extracted entry takes precedence over a recovery. Recovery is not a substitute for workflow approval or S2B freeze.

## IPOS validation in Final SysML

The generated specification DOCX files use
`templates/specification-reference.docx`, the neutral Pandoc default style
reference. Install Pandoc for downstream document generation. Do not copy
reference files from another project's generated output.

The IPOS document contract report builds one claim plan per call from the
current functional input. It shares that plan across source projections,
without caching it across reports. Semantic checks still read back the final
prose, and publication and materialization checks still inspect the Markdown,
DOCX and applicable audit artifacts.

Final SysML writes `[FINAL_SYSML_TIMING]` milestones to the execution stream
used by the GUI log. Each timed operation has a timestamped START and an END
with elapsed seconds. Nested timings appear inside their parent operations;
do not sum overlapping durations. Timing `OK` indicates completion of the
operation, not implementation readiness; use the existing validator and
checklist verdicts for that.

During a global validation with an existing governed readiness report, the
declaration check can use the global coherence result computed in that same
call. It re-resolves the selected snapshot and compares input fingerprints
before and after the core pass, including the Stage 1 OCR index and text
extracts. It still derives a fresh assessment and checks the stored reports
and model declarations. Scoped IPOS checks and the standalone report writer
continue to run an independent global coherence check when required. An
existing readiness report with an older binding must be refreshed through
the normal workflow, not reused as authority.

Each SysML descriptive projection uses the same freshly built IPOS claim
plan and overview for preflight, emitted content and residuals. The
standalone readiness writer still independently reassesses current inputs
before accepting an assessment; no projection is retained across calls.
