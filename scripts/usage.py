"""What play has cost, by world, role and model.

    uv run python scripts/usage.py [events.db]"""
import sqlite3
import sys
from pathlib import Path

db = sqlite3.connect(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "events.db")
for title, column in (("world", "task_id"), ("role", "note"), ("model", "model")):
    print(f"\n{title:24}{'calls':>7}{'tokens in':>12}{'out':>9}{'cost $':>10}")
    for name, calls, tin, tout, cost in db.execute(
            f"SELECT {column}, COUNT(*), SUM(tokens_in), SUM(tokens_out), SUM(cost_usd) FROM events "
            "WHERE kind='call' AND task_id LIKE 'play:%' GROUP BY 1 ORDER BY 5 DESC"):
        print(f"{str(name):24}{calls:>7}{tin:>12}{tout:>9}{cost:>10.4f}")
