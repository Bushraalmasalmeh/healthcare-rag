"""Fill the site with demo data so every screen has something to show.

    python scripts/seed_demo.py           # demo admin + staff accounts, 30 days of sample usage
    python scripts/seed_demo.py --clear   # remove the sample usage and the demo accounts

- Accounts: one admin and one staff member. Their sign-in details are written to
  data/demo-logins.txt (not in git). Running again gives them new passwords.
- Usage: made-up records in logs/, each marked "demo": true, so the dashboard charts have data.
  The dashboard says when sample data is included. Real records are never touched.
"""
from __future__ import annotations

import argparse
import json
import random
import secrets
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from healthcare_rag import config  # noqa: E402
from healthcare_rag.api.accounts import Accounts  # noqa: E402

DEMO_USERS = [("admin@marjaa.demo", "Demo Admin", "admin", "en"), ("staff@marjaa.demo", "Demo Staff", "staff", "ar")]
LOGINS_FILE = config.BASE_DIR / "data" / "demo-logins.txt"
WARNINGS = ["low_confidence", "low_confidence", "number_not_in_sources", "uncited_answer", "wrong_language"]


def clear_usage(log_dir: Path) -> int:
    removed = 0
    for path in log_dir.glob("queries-*.jsonl"):
        lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        keep = [ln for ln in lines if not json.loads(ln).get("demo")]
        removed += len(lines) - len(keep)
        if keep:
            path.write_text("\n".join(keep) + "\n", encoding="utf-8")
        else:
            path.unlink()
    return removed


def seed_usage(log_dir: Path, days: int) -> int:
    rng = random.Random(7)
    log_dir.mkdir(parents=True, exist_ok=True)
    pool = [secrets.token_hex(8) for _ in range(60)]      # some questions get asked more than once
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    written = 0
    for back in range(days - 1, -1, -1):
        day = today - timedelta(days=back)
        busy = 4 if day.weekday() in (4, 5) else 14        # quieter on Friday and Saturday
        records = []
        for _ in range(rng.randint(busy // 2, busy)):
            when = day + timedelta(hours=rng.randint(7, 16), minutes=rng.randint(0, 59), seconds=rng.randint(0, 59))
            refused = rng.random() < 0.12
            emergency = rng.random() < 0.03
            retrieval = round(rng.uniform(0.8, 1.9), 3)
            generation = 0.0 if refused else round(rng.uniform(1.8, 6.5), 3)
            records.append({
                "time": when.isoformat(timespec="seconds"),
                "channel": rng.choices(["web", "api", "ui"], [80, 8, 12])[0],
                "question_id": rng.choice(pool) if rng.random() < 0.35 else secrets.token_hex(8),
                "question_chars": rng.randint(22, 110),
                "language": rng.choices(["ar", "en"], [45, 55])[0],
                "refused": refused, "emergency": emergency,
                "sources": 0 if refused else rng.randint(2, 5),
                "citations": 0 if refused else rng.randint(1, 3),
                "best_score": round(rng.uniform(0.05, 0.3), 4) if refused else round(rng.uniform(0.55, 0.99), 4),
                "warnings": (["no_relevant_passage"] if refused
                             else [rng.choice(WARNINGS)] if rng.random() < 0.15 else []),
                "seconds": {"retrieval": retrieval, "generation": generation, "total": round(retrieval + generation, 3)},
                "demo": True,
            })
        records.sort(key=lambda r: r["time"])
        with (log_dir / f"queries-{day.date().isoformat()}.jsonl").open("a", encoding="utf-8") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in records)
        written += len(records)
    return written


def seed_accounts(accounts: Accounts) -> None:
    existing = {u["email"]: u for u in accounts.users()}
    lines = ["Demo sign-in details for the local site (made by scripts/seed_demo.py). Not for real use.", ""]
    for email, name, role, language in DEMO_USERS:
        password = "Demo-" + secrets.token_hex(5) + "-7"
        if email in existing:
            accounts.set_password(existing[email]["id"], password)
        else:
            accounts.join(accounts.create_invite(role, None)["code"], email, name, password, language)
        lines += [f"{role}", f"  email:    {email}", f"  password: {password}", ""]
    LOGINS_FILE.write_text("\n".join(lines), encoding="utf-8")
    config.FIRST_ADMIN_FILE.unlink(missing_ok=True)      # an admin exists now, so that code no longer works


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--clear", action="store_true", help="remove the sample usage and the demo accounts")
    parser.add_argument("--days", type=int, default=30, help="how many days of sample usage to write")
    args = parser.parse_args()

    removed = clear_usage(config.LOG_DIR) if config.LOG_DIR.is_dir() else 0
    accounts = Accounts(config.ACCOUNTS_DB)
    if args.clear:
        emails = tuple(u[0] for u in DEMO_USERS)
        for user in accounts.users():
            if user["email"] in emails:
                accounts._run("DELETE FROM sessions WHERE user_id=?", (user["id"],))
                accounts._run("DELETE FROM users WHERE id=?", (user["id"],))
        LOGINS_FILE.unlink(missing_ok=True)
        print(f"Removed {removed} sample usage records and the demo accounts.")
        return
    written = seed_usage(config.LOG_DIR, args.days)
    seed_accounts(accounts)
    print(f"Wrote {written} sample usage records over {args.days} days.")
    print(f"Demo admin and staff accounts are ready. Sign-in details: {LOGINS_FILE}")


if __name__ == "__main__":
    main()
