"""Summarize the usage logs (no question text is stored unless LOG_QUESTIONS=true).

Usage (from the project root, venv activated):
    python scripts/usage_report.py            # all kept logs
    python scripts/usage_report.py --days 7   # last 7 days
"""
import argparse
import sys

from healthcare_rag import config
from healthcare_rag.monitoring import read_records, summarize

WHAT_TO_WATCH = """
What to watch:
  refused_pct rising      -> users ask about topics the documents don't cover: add documents
  low_confidence /
  number_not_in_sources   -> check those answers; consider better PDFs or a stronger model
  seconds_p95 rising      -> GPU memory pressure, laptop on battery, or the model was unloaded
  emergencies             -> make sure staff know the assistant redirects these to urgent care
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--days", type=int, default=None)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    summary = summarize(read_records(config.LOG_DIR, args.days))
    if not summary["questions"]:
        print(f"No questions logged yet in {config.LOG_DIR}.")
        return 0
    for key, value in summary.items():
        print(f"{key:26} {value}")
    print(WHAT_TO_WATCH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
