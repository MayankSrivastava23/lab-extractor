"""
batch_extract.py – Process a folder of lab reports and produce a summary CSV + per-report JSONs.

Usage:
    python batch_extract.py ./samples/ --output-dir ./output/

Design notes:
- Sequential (not parallel) to stay within Anthropic rate limits at prototype scale.
- Adds a small sleep between calls to be polite to the API.
- Summarises cost at the end so you can extrapolate to 10k/day.
"""

import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

# Allow running from project root
sys.path.insert(0, str(Path(__file__).parent))
from src.extractor import extract

SUPPORTED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".webp", ".tiff", ".tif", ".bmp"}


def batch_extract(input_dir: str, output_dir: str, api_key: str | None = None):
    input_path  = Path(input_dir)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    files = sorted([
        f for f in input_path.iterdir()
        if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS
    ])

    if not files:
        print(f"No supported files found in {input_dir}")
        return

    print(f"Found {len(files)} file(s). Starting extraction...\n")

    summary_rows = []
    total_cost   = 0.0
    total_tests  = 0
    failures     = []

    for i, file_path in enumerate(files, 1):
        print(f"[{i}/{len(files)}] {file_path.name} ... ", end="", flush=True)
        try:
            result = extract(file_path, api_key=api_key)

            # Save per-report JSON
            json_out = output_path / f"{file_path.stem}_extracted.json"
            json_out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

            n_tests   = len(result["tests"])
            n_warn    = len(result["extraction_warnings"])
            cost      = result["cost_usd"]
            total_cost  += cost
            total_tests += n_tests

            print(f"OK  | tests={n_tests:<3}  warnings={n_warn:<2}  cost=${cost:.5f}")

            summary_rows.append({
                "file":       file_path.name,
                "status":     "ok",
                "tests":      n_tests,
                "warnings":   n_warn,
                "pages":      result["pages_processed"],
                "cost_usd":   cost,
                "output":     str(json_out),
                "error":      "",
            })
        except Exception as e:
            print(f"FAIL | {e}")
            failures.append(file_path.name)
            summary_rows.append({
                "file":     file_path.name,
                "status":   "error",
                "tests":    0,
                "warnings": 0,
                "pages":    0,
                "cost_usd": 0,
                "output":   "",
                "error":    str(e),
            })

        # Be polite: small delay between API calls
        if i < len(files):
            time.sleep(0.5)

    # Write summary CSV
    csv_out = output_path / "batch_summary.csv"
    with open(csv_out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
        writer.writeheader()
        writer.writerows(summary_rows)

    print(f"\n{'='*55}")
    print(f"  Reports processed : {len(files)}")
    print(f"  Failures          : {len(failures)}")
    print(f"  Total tests found : {total_tests}")
    print(f"  Total cost        : ${total_cost:.4f}")
    print(f"  Cost per report   : ${total_cost/len(files):.5f}")
    daily_10k = (total_cost / len(files)) * 10_000 if files else 0
    print(f"  Cost @ 10k/day    : ${daily_10k:.2f}/day  (~${daily_10k*30:.0f}/month)")
    print(f"  Summary CSV       : {csv_out}")
    print(f"{'='*55}")

    if failures:
        print(f"\n⚠ Failed files: {', '.join(failures)}")


def main():
    parser = argparse.ArgumentParser(description="Batch-process lab reports")
    parser.add_argument("input_dir",  help="Directory containing lab report files")
    parser.add_argument("--output-dir", "-o", default="./output", help="Where to write results")
    parser.add_argument("--api-key", help="Anthropic API key")
    args = parser.parse_args()

    batch_extract(args.input_dir, args.output_dir, api_key=args.api_key)


if __name__ == "__main__":
    main()
