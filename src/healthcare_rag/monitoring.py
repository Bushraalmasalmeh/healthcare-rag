"""Privacy-safe usage logging and a summary for monitoring.

What is logged per question (one JSON line, daily files in logs/):
    time, channel (ui/api), question_id, question length, language, refused, emergency,
    number of sources and citations, best relevance score, warning TYPES, timings.
What is NOT logged by default: the question text, the answer text, the sources' text.

question_id is an HMAC of the normalized question with a secret key created on first use
(logs/.key). It lets you count repeated questions without storing them, and cannot be reversed
by hashing guesses unless someone also has the key. Set LOG_QUESTIONS=true only if users have
agreed to their questions being stored (for example, to improve the evaluation set).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import statistics
import threading
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from healthcare_rag import config

WARNING_CODES = [  # (substring in the warning text, short code)
    ("No passage passed", "no_relevant_passage"),
    ("cites no sources", "uncited_answer"),
    ("Low confidence", "low_confidence"),
    ("numbers do not appear", "number_not_in_sources"),
    ("mostly not Arabic", "wrong_language"),
    ("Chinese/Japanese/Korean", "unexpected_script"),
    ("non-existent sources", "invalid_citation"),
]
FILE_RE = re.compile(r"queries-(\d{4}-\d{2}-\d{2})\.jsonl$")


def warning_code(text: str) -> str:
    return next((code for needle, code in WARNING_CODES if needle in text), "other")


class QueryLogger:
    def __init__(self, log_dir: Path = config.LOG_DIR, enabled: bool = config.LOG_QUERIES,
                 log_questions: bool = config.LOG_QUESTIONS, retention_days: int = config.LOG_RETENTION_DAYS):
        self.log_dir = log_dir
        self.enabled = enabled
        self.log_questions = log_questions
        self.retention_days = retention_days
        self._lock = threading.Lock()
        self._key: bytes | None = None
        self._pruned_on: date | None = None

    # ---- helpers -------------------------------------------------------------------------
    def _secret(self) -> bytes:
        if self._key is None:
            key_file = self.log_dir / ".key"
            if not key_file.exists():
                self.log_dir.mkdir(parents=True, exist_ok=True)
                key_file.write_text(secrets.token_hex(32), encoding="utf-8")
            self._key = bytes.fromhex(key_file.read_text(encoding="utf-8").strip())
        return self._key

    def question_id(self, question: str) -> str:
        normalized = " ".join(question.lower().split())
        return hmac.new(self._secret(), normalized.encode("utf-8"), hashlib.sha256).hexdigest()[:16]

    def _prune(self, today: date) -> None:
        if self._pruned_on == today or self.retention_days <= 0:
            return
        cutoff = today - timedelta(days=self.retention_days)
        for path in self.log_dir.glob("queries-*.jsonl"):
            match = FILE_RE.search(path.name)
            if match and date.fromisoformat(match.group(1)) < cutoff:
                path.unlink(missing_ok=True)
        self._pruned_on = today

    # ---- logging ---------------------------------------------------------------------------
    def log(self, answer, channel: str) -> None:
        """Record one answered question. Never raises: logging must not break answering."""
        if not self.enabled:
            return
        try:
            now = datetime.now(timezone.utc)
            record = {
                "time": now.isoformat(timespec="seconds"),
                "channel": channel,
                "question_id": self.question_id(answer.question),
                "question_chars": len(answer.question),
                "language": answer.language,
                "refused": answer.refused,
                "emergency": answer.emergency,
                "sources": len(answer.sources),
                "citations": len(answer.cited),
                "best_score": (round(answer.retrieval.best_score, 4)
                               if answer.retrieval.best_score is not None else None),
                "warnings": sorted({warning_code(w) for w in answer.warnings}),
                "seconds": {k.removesuffix("_s"): round(v, 3) for k, v in answer.timings.items()},
            }
            if self.log_questions:
                record["question"] = answer.question
            with self._lock:
                self.log_dir.mkdir(parents=True, exist_ok=True)
                self._prune(now.date())
                with (self.log_dir / f"queries-{now.date().isoformat()}.jsonl").open("a", encoding="utf-8") as f:
                    f.write(json.dumps(record, ensure_ascii=False) + "\n")
        except Exception:   # disk full, permissions...: never fail the user's request because of a log
            pass


def read_records(log_dir: Path = config.LOG_DIR, days: int | None = None) -> list[dict]:
    since = date.today() - timedelta(days=days - 1) if days else None
    records = []
    for path in sorted(log_dir.glob("queries-*.jsonl")):
        match = FILE_RE.search(path.name)
        if not match or (since and date.fromisoformat(match.group(1)) < since):
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return records


def summarize(records: list[dict]) -> dict:
    """Numbers to watch: usage, refusals, emergencies, warning types, speed."""
    n = len(records)
    if not n:
        return {"questions": 0}
    totals = sorted(r["seconds"].get("total", 0.0) for r in records)
    answered = [r for r in records if not r["refused"]]
    warnings = Counter(w for r in records for w in r["warnings"])
    repeats = Counter(r["question_id"] for r in records)

    def pct(count: int, of: int) -> float:
        return round(100 * count / of, 1) if of else 0.0

    return {
        "questions": n,
        "first": records[0]["time"], "last": records[-1]["time"],
        "by_channel": dict(Counter(r["channel"] for r in records)),
        "by_language": dict(Counter(r["language"] for r in records)),
        "refused_pct": pct(n - len(answered), n),
        "emergencies": sum(r["emergency"] for r in records),
        "answers_with_warning_pct": pct(sum(bool(r["warnings"]) for r in answered), len(answered)),
        "warning_counts": dict(warnings.most_common()),
        "seconds_median": round(statistics.median(totals), 2),
        "seconds_p95": round(totals[min(len(totals) - 1, int(0.95 * len(totals)))], 2),
        "repeated_questions": sum(1 for c in repeats.values() if c > 1),
        "by_day": dict(sorted(Counter(r["time"][:10] for r in records).items())),
        "sample": sum(1 for r in records if r.get("demo")),   # made by scripts/seed_demo.py
    }
