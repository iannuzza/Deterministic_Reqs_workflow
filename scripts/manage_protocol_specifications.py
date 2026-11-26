"""Import and query protocol-reference PDFs without changing project requirements."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from retrieval.protocol_specifications import (
    import_protocol_specification, list_protocol_specifications, protocol_review_packet,
    propose_protocol_analysis, query_protocol_specifications, update_protocol_identity,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("import", "list", "inspect", "identify", "query", "propose-analysis", "diagnostics"))
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--source", type=Path)
    parser.add_argument("--protocol-type", default="")
    parser.add_argument("--reference-id", default="")
    parser.add_argument("--variant", default="")
    parser.add_argument("--specification-id", default="")
    parser.add_argument("--revision", default="")
    parser.add_argument("--title", default="")
    parser.add_argument("--user-id", default="")
    parser.add_argument("--query", default="")
    parser.add_argument("--analysis-json", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "import":
            if args.source is None:
                parser.error("--source is required for import.")
            result = import_protocol_specification(
                args.repo_root, args.source, args.protocol_type, actor=args.user_id,
                variant=args.variant, specification_id=args.specification_id,
                revision=args.revision, title=args.title,
            )
        elif args.action == "list":
            result = list_protocol_specifications(args.repo_root)
        elif args.action == "inspect":
            result = protocol_review_packet(args.repo_root, args.reference_id)
        elif args.action == "identify":
            result = update_protocol_identity(
                args.repo_root, args.reference_id, actor=args.user_id, variant=args.variant,
                specification_id=args.specification_id, revision=args.revision, title=args.title,
            )
        elif args.action == "diagnostics":
            from retrieval.protocol_quality import protocol_readability_report

            result = protocol_readability_report(args.repo_root, args.reference_id, refresh=True)
        elif args.action == "propose-analysis":
            if args.analysis_json is None:
                parser.error("--analysis-json is required for propose-analysis.")
            result = propose_protocol_analysis(
                args.repo_root, args.reference_id,
                json.loads(args.analysis_json.read_text(encoding="utf-8")), actor=args.user_id,
            )
        else:
            result = query_protocol_specifications(
                args.repo_root, args.protocol_type, args.reference_id, args.query,
            )
    except (OSError, ValueError, sqlite3.Error, RuntimeError) as exc:
        parser.exit(1, "Protocol reference operation failed: " + str(exc) + "\n")
    print(json.dumps(result, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
