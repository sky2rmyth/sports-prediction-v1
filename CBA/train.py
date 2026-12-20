"""Train the CBA candidate model from a chronological completed-games CSV."""
from __future__ import annotations

import argparse
import csv
import json
import pickle
import json
from pathlib import Path

from CBA.model import CBAPregameModel

REQUIRED = ["date","home_team","away_team","home_score","away_score"]


def load_games(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        missing = set(REQUIRED).difference(reader.fieldnames or [])
        if missing:
            raise ValueError(f"CSV missing columns: {sorted(missing)}")
        rows = list(reader)
    if not rows:
        raise ValueError("training CSV is empty")
    for number, row in enumerate(rows, start=2):
        if not row["date"] or not row["home_team"] or not row["away_team"]:
            raise ValueError(f"row {number}: date/team fields cannot be empty")
        if row["home_team"] == row["away_team"]:
            raise ValueError(f"row {number}: home and away teams must differ")
        try:
            row["home_score"] = float(row["home_score"])
            row["away_score"] = float(row["away_score"])
        except ValueError as exc:
            raise ValueError(f"row {number}: invalid score") from exc
        if row["home_score"] < 0 or row["away_score"] < 0:
            raise ValueError(f"row {number}: scores cannot be negative")
    return sorted(rows, key=lambda item: item["date"])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, help="CSV containing completed historical games")
    parser.add_argument("--output", required=True, help="Output model artifact path")
    args = parser.parse_args()
    games = load_games(args.input)
    model = CBAPregameModel().fit(games)
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.suffix.lower() == ".json":
        target.write_text(json.dumps(model.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    else:
        with target.open("wb") as stream:
            pickle.dump(model, stream, protocol=pickle.HIGHEST_PROTOCOL)
    print(json.dumps({"sport": "CBA", "trained_games": model.trained_games,
                      "artifact": str(target)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
