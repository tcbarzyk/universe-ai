"""Who was where before the story opens, as a table, and what is wrong with it. SPOILERS.

    PYTHONPATH=src uv run python scripts/past.py packs/station_nine
"""

import sys

from rpg.module import load_module
from rpg.past import grid, problems

if __name__ == "__main__":
    town = load_module(sys.argv[1])
    for row in (table := grid(town)):
        print(" | ".join(row))
    print("\n".join(problems(town)) or ("Nothing wrong." if table else "This town has no [past]."))
