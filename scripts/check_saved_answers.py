"""Check a random sample of saved chat answers for sentences their cited sources do not support.

Run: uv run --env-file .env python scripts/check_saved_answers.py [sample size]
Reads chat_turns and calls the verifier model once per sampled answer; changes nothing.
"""

import sys

from ai_learning_project.db.documents import _connect
from ai_learning_project.verification import find_unsupported

sample = int(sys.argv[1]) if len(sys.argv) > 1 else 50

with _connect() as conn:
    turns = conn.execute(
        "SELECT question, answer, sources FROM chat_turns ORDER BY random() LIMIT %s",
        (sample,),
    ).fetchall()

flagged = 0
for turn in turns:
    try:
        unsupported = find_unsupported(turn)
    except Exception as error:  # one failed check must not stop the run
        print(f"check failed for {turn['question']!r}: {error}")
        continue
    if unsupported:
        flagged += 1
        print(f"\n{turn['question']}\n  unsupported: {unsupported}")

print(f"\n{flagged} of {len(turns)} sampled answers had unsupported sentences")
