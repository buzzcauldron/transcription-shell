#!/usr/bin/env python3
"""Audit Bridges computus HTR jobs for missing per-page YAML.

Each page image 01_pages_2500/<stem>.jpg should have
03_artifacts_2500/<stem>/<stem>_transcription.yaml.
"""
import argparse
import json
import re
import sys
from pathlib import Path


def sanitize_job_id(stem):
    s = re.sub(r"[^a-zA-Z0-9._-]+", "_", stem).strip("._-")
    return (s[:120] if s else "job")


def yaml_for_page(artifacts_dir, page_stem):
    job_id = sanitize_job_id(page_stem)
    return artifacts_dir / job_id / (page_stem + "_transcription.yaml")


def audit_job(job_dir):
    pages_dir = job_dir / "01_pages_2500"
    art_dir = job_dir / "03_artifacts_2500"
    if not pages_dir.is_dir():
        return {
            "job_id": job_dir.name,
            "pages": 0,
            "yaml_ok": 0,
            "missing": 0,
            "status": "no_pages_dir",
            "missing_stems": [],
        }

    pages = sorted(pages_dir.glob("*.jpg"))
    missing_stems = []
    yaml_ok = 0
    for page in pages:
        ypath = yaml_for_page(art_dir, page.stem)
        if ypath.is_file() and ypath.stat().st_size > 0:
            yaml_ok += 1
        else:
            missing_stems.append(page.stem)

    if not pages:
        status = "empty"
    elif not missing_stems:
        status = "complete"
    elif yaml_ok == 0:
        status = "none"
    else:
        status = "partial"

    return {
        "job_id": job_dir.name,
        "pages": len(pages),
        "yaml_ok": yaml_ok,
        "missing": len(missing_stems),
        "status": status,
        "missing_stems": missing_stems,
    }


def load_job_ids(list_path, jobs_root):
    if list_path and list_path.is_file():
        ids = []
        for line in list_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            ids.append(line.split("\t", 1)[0].strip())
        return ids
    return sorted(p.name for p in jobs_root.iterdir() if p.is_dir())


def main():
    ap = argparse.ArgumentParser(description="Audit Bridges computus HTR gaps")
    ap.add_argument(
        "--jobs-root",
        type=Path,
        default=Path("/ocean/projects/hum260002p/sstrickland/computus_htr_jobs"),
    )
    ap.add_argument("--list", type=Path, help="TSV of job_id<TAB>expected_pages")
    ap.add_argument("--write-retry", type=Path, help="Write retry TSV (job_id<TAB>missing_pages)")
    ap.add_argument("--write-report", type=Path, help="Write full JSON audit report")
    ap.add_argument("--min-missing", type=int, default=1, help="Min missing pages to include in retry list")
    args = ap.parse_args()

    jobs_root = args.jobs_root
    if not jobs_root.is_dir():
        print("ERROR: jobs root not found: %s" % jobs_root, file=sys.stderr)
        return 1

    job_ids = load_job_ids(args.list, jobs_root)
    rows = [audit_job(jobs_root / jid) for jid in job_ids]

    total_pages = sum(r["pages"] for r in rows)
    total_yaml = sum(r["yaml_ok"] for r in rows)
    total_missing = sum(r["missing"] for r in rows)
    retry_rows = [r for r in rows if r["missing"] >= args.min_missing and r["pages"] > 0]

    print("jobs=%d pages=%d yaml_ok=%d missing=%d" % (len(rows), total_pages, total_yaml, total_missing))
    print(
        "complete=%d partial=%d none=%d retry_candidates=%d"
        % (
            sum(1 for r in rows if r["status"] == "complete"),
            sum(1 for r in rows if r["status"] == "partial"),
            sum(1 for r in rows if r["status"] == "none"),
            len(retry_rows),
        )
    )

    for r in sorted(retry_rows, key=lambda x: -x["missing"]):
        print("  %s: %d/%d yaml (%d missing)" % (r["job_id"], r["yaml_ok"], r["pages"], r["missing"]))

    if args.write_retry:
        lines = ["%s\t%d" % (r["job_id"], r["missing"]) for r in retry_rows]
        args.write_retry.parent.mkdir(parents=True, exist_ok=True)
        args.write_retry.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        print("wrote retry list (%d jobs): %s" % (len(lines), args.write_retry))

    if args.write_report:
        payload = {
            "jobs_root": str(jobs_root),
            "list": str(args.list) if args.list else None,
            "summary": {
                "jobs": len(rows),
                "pages": total_pages,
                "yaml_ok": total_yaml,
                "missing": total_missing,
                "retry_candidates": len(retry_rows),
            },
            "jobs": rows,
        }
        args.write_report.parent.mkdir(parents=True, exist_ok=True)
        args.write_report.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print("wrote report: %s" % args.write_report)

    return 0 if not retry_rows else 2


if __name__ == "__main__":
    sys.exit(main())
