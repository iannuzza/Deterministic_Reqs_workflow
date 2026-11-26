"""Review pending figure draft inputs using the configured RAG and governed records."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from graphical_evidence_pilot import (
    apply_behavioral_figure_reviews, compile_deterministic_figure_review,
    compile_first_figure_draft, compile_phase_inventory_review, repair_pending_figure_image,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--workbook", type=Path, required=True)
    parser.add_argument("--user-id", required=True)
    parser.add_argument("--propose-reuse-id", action="append", default=[],
                        help="Explicitly request an additional RAG-supported reuse proposal for this candidate ID.")
    parser.add_argument("--repair-image-id",
                        help="Replace only one pending review image with its exact RAG crop; preserve workbook cells.")
    parser.add_argument("--behavioral-review", type=Path,
                        help="Apply source-bound behavioral proposals and proven caption-reference page reviews.")
    parser.add_argument("--authorize-reviewed-updates", action="store_true",
                        help="Explicitly authorize affected reviewed description changes with reapproval.")
    parser.add_argument("--analyze-images", action="store_true",
                        help="Derive U/V from configured cached pixels using local OCR and geometry only.")
    parser.add_argument("--candidate-id", action="append", default=[],
                        help="Limit deterministic image analysis to explicitly selected current candidate IDs.")
    parser.add_argument("--repair-phase-inventories", action="store_true",
                        help="Repair source-defined phase inventories while preserving other reviewed clauses.")
    parser.add_argument("--regenerate-all-descriptions", action="store_true",
                        help="Freshly generate EVERY active description from cached pixels/native source, including timing/math; never retain legacy text.")
    args = parser.parse_args()
    if args.regenerate_all_descriptions:
        if args.candidate_id or args.behavioral_review or args.repair_image_id or args.propose_reuse_id or args.repair_phase_inventories:
            parser.error("Full regeneration cannot be combined with partial or legacy review actions.")
        if not args.authorize_reviewed_updates:
            parser.error("Full regeneration requires --authorize-reviewed-updates.")
        result = compile_deterministic_figure_review(
            args.repo_root, args.workbook, args.user_id,
            authorize_reviewed_updates=True, regenerate_all_descriptions=True,
        )
        report = args.workbook.with_name("figure_deterministic_full_regeneration.json")
        report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2))
        return
    if args.repair_phase_inventories:
        if args.analyze_images or args.behavioral_review or args.repair_image_id or args.propose_reuse_id:
            parser.error("Phase-inventory repair cannot be combined with other review actions.")
        if not args.candidate_id:
            parser.error("--repair-phase-inventories requires explicit --candidate-id selectors.")
        result = compile_phase_inventory_review(
            args.repo_root, args.workbook, args.user_id, candidate_ids=tuple(args.candidate_id),
            authorize_reviewed_updates=args.authorize_reviewed_updates,
        )
        report = args.workbook.with_name("figure_phase_inventory_review.json")
        report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({key: value for key, value in result.items() if key != "analyses"}, indent=2))
        return
    if args.analyze_images:
        if args.behavioral_review or args.repair_image_id or args.propose_reuse_id:
            parser.error("--analyze-images cannot consume authored observations, image repair or reuse proposals.")
        result = compile_deterministic_figure_review(
            args.repo_root, args.workbook, args.user_id, candidate_ids=tuple(args.candidate_id),
            authorize_reviewed_updates=args.authorize_reviewed_updates,
        )
        report = args.workbook.with_name("figure_deterministic_review.json")
        report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2))
        return
    if args.candidate_id:
        parser.error("--candidate-id requires --analyze-images or --repair-phase-inventories.")
    if args.behavioral_review:
        if args.repair_image_id or args.propose_reuse_id:
            parser.error("Behavioral review cannot be combined with image repair or reuse proposals.")
        payload = json.loads(args.behavioral_review.read_text(encoding="utf-8"))
        result = apply_behavioral_figure_reviews(
            args.repo_root, args.workbook, payload.get("proposals", {}), args.user_id,
            authorize_reviewed_updates=args.authorize_reviewed_updates,
            caption_reviews=payload.get("caption_reviews", {}),
        )
        report = args.workbook.with_name("figure_behavioral_review.json")
        report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2))
        return
    if args.authorize_reviewed_updates:
        parser.error("--authorize-reviewed-updates requires --behavioral-review.")
    if args.repair_image_id:
        if args.propose_reuse_id:
            parser.error("--repair-image-id cannot be combined with --propose-reuse-id.")
        print(json.dumps(repair_pending_figure_image(
            args.repo_root, args.workbook, args.repair_image_id, args.user_id,
        ), indent=2))
        return
    result = compile_first_figure_draft(
        args.repo_root, args.workbook, args.user_id,
        propose_reuse_ids=tuple(args.propose_reuse_id),
    )
    report = args.workbook.with_name("figure_pending_review.json")
    report.write_text(json.dumps(result, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    findings = result["pending_review_findings"]
    print(json.dumps({
        "status": result["status"], "prepared_by": result["prepared_by"],
        "updated_rows": result["updated_rows"], "updated_cells": result["updated_cells"],
        "description_rewrites": result["description_rewrites"],
        "audit_report": result["audit_report"],
        "RAG_query_routes": result["RAG_query_routes"],
        "interpretation_crosscheck": result["interpretation_crosscheck"],
        "reviewed_pending_items": len(findings),
        "items_with_complete_draft_fields": sum(not row["missing_fields"] for row in findings),
        "remaining_input_gaps": dict(Counter(field for row in findings for field in row["missing_fields"])),
        "unresolved_scopes": len(result["unresolved"]), "approvals_granted": result["approvals_granted"],
        "report": str(report), "backup": result["backup"],
    }, indent=2))


if __name__ == "__main__":
    main()
