#!/usr/bin/env python3
"""Preserve all tracked legacy NBA/CBA/football data and model artifacts verbatim."""
from __future__ import annotations
import argparse, json, subprocess, hashlib
from pathlib import Path

SPORT_ROOTS = {
    "nba": ["data/archive/nba/", "nba-quant-system-v10/data/", "nba-quant-system-v10/models/"],
    "cba": ["data/archive/cba/", "cba-quant-system-v10/data/", "cba-quant-system-v10/models/"],
    "football": ["data/archive/football/", "football-quant-system-v10/data/", "football-quant-system-v10/models/"],
}
DEST_ROOT = Path("historical_archive/LEGACY_MIGRATION/payloads")
MANIFEST = Path("historical_archive/LEGACY_MIGRATION/PAYLOAD_MIGRATION_MANIFEST.jsonl")
STATUS = Path("MIGRATION_STATUS.md")

def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, type=Path)
    args = ap.parse_args()
    source = args.source.resolve()
    if not (source / ".git").exists():
        raise SystemExit("Legacy source must be a git checkout")
    tracked = git(source, "ls-files", "-z").split("\0")
    existing = {}
    if MANIFEST.exists():
        for line in MANIFEST.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                p = row.get("source_path")
                if p:
                    old = existing.get(p)
                    sha = row.get("source_blob_sha")
                    if old and old != sha:
                        raise SystemExit(f"Conflicting existing manifest hashes for {p}")
                    existing[p] = sha
    added, copied, skipped = [], 0, 0
    by_sport = {s: 0 for s in SPORT_ROOTS}
    for rel in tracked:
        if not rel:
            continue
        sport = next((s for s, roots in SPORT_ROOTS.items() if any(rel.startswith(root) for root in roots)), None)
        if not sport:
            continue
        src = source / rel
        if not src.is_file():
            continue
        blob_sha = git(source, "rev-parse", f"HEAD:{rel}")
        dest = DEST_ROOT / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            current = hashlib.sha1(b"blob " + str(dest.stat().st_size).encode() + b"\\0" + dest.read_bytes()).hexdigest()
            if current != blob_sha:
                raise SystemExit(f"Destination collision; refusing overwrite: {dest}")
            skipped += 1
        else:
            dest.write_bytes(src.read_bytes())
            copied += 1
        if rel not in existing:
            added.append({
                "record_type": "legacy_payload_file",
                "sport": sport,
                "source_repository": "sky2rmyth/nba999",
                "source_ref": "main",
                "source_path": rel,
                "source_blob_sha": blob_sha,
                "destination_path": str(dest),
                "destination_blob_sha": blob_sha,
                "verification": "exact_git_blob_sha_match",
            })
            existing[rel] = blob_sha
            by_sport[sport] += 1
        elif existing[rel] != blob_sha:
            raise SystemExit(f"Source changed since prior migration; review required: {rel}")
    if added:
        with MANIFEST.open("a", encoding="utf-8") as f:
            for row in added:
                f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    summary = {
        "new_files_copied": copied,
        "already_present_identical": skipped,
        "new_manifest_entries": len(added),
        "new_entries_by_sport": by_sport,
        "total_manifest_entries": sum(1 for x in MANIFEST.read_text(encoding="utf-8").splitlines() if x.strip()),
    }
    checkpoint = "\n\n## Automated full legacy asset preservation\n"
    checkpoint += "- Source: read-only `sky2rmyth/nba999@main`; only tracked NBA/CBA/football archive, data, and model artifact paths are considered.\n"
    checkpoint += "- Migration copies files byte-for-byte, refuses destination conflicts, and records source/destination Git blob SHAs in the append-only manifest.\n"
    checkpoint += "- Run summary: `" + json.dumps(summary, ensure_ascii=False, sort_keys=True) + "`.\n"
    STATUS.write_text(STATUS.read_text(encoding="utf-8") + checkpoint, encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))

if __name__ == "__main__":
    main()
