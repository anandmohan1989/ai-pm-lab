"""Stage 1 cleaning: simulated conversations -> messy production logs -> scrubbed, de-duplicated logs.

    uv run python scripts/clean_logs.py data/raw/<run folder>

Steps (all free and local):
  1. plant duplicates and split off the answer key           (src/simulator/production_logs.py)
  2. scrub PII with regular expressions                       (evals/cleaning/pii.py)
  3. find exact duplicates                                    (evals/cleaning/dedup.py)
  4. catch report: how much of the planted PII and duplicates was found

Writes into the same folder: logs.jsonl, answer_key.jsonl, injected_duplicates.json,
logs_scrubbed.jsonl, cleaning_report.json.
"""

import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

from common.config import project_path
from evals.cleaning.dedup import exact_duplicates
from evals.cleaning.pii import leaked, scrub_conversation
from simulator.production_logs import build_logs, write_logs

run_dir = Path(sys.argv[1])
results = [json.loads(line) for line in (run_dir / "conversations.jsonl").open()]
tax = yaml.safe_load(project_path("data/labels/intent_taxonomy.yaml").read_text())

# 1. production logs + separate answer key
# --no-duplicates: a top-up batch is cleaned without planting copies (the main run already tests dedup)
plant = "--no-duplicates" not in sys.argv
logs, key, injected = build_logs(results, tax["duplicates"]["exact"] if plant else 0,
                                 tax["duplicates"]["near"] if plant else 0)
write_logs(run_dir, logs, key, injected)
print(f"Logs: {len(logs)} conversations ({len(logs) - len(injected)} unique + "
      f"{sum(i['kind'] == 'exact' for i in injected)} exact + "
      f"{sum(i['kind'] == 'near' for i in injected)} near duplicates planted)\n")

# 2. scrub
scrubbed, findings = [], []
for conv in logs:
    clean, f = scrub_conversation(conv)
    scrubbed.append(clean)
    findings += [{**x, "conversation_id": conv["conversation_id"]} for x in f]
with (run_dir / "logs_scrubbed.jsonl").open("w") as fh:
    for c in scrubbed:
        fh.write(json.dumps(c, ensure_ascii=False) + "\n")

# 3. catch report for the planted PII (only the original conversations; copies repeat them)
originals = {c["conversation_id"]: c for c in scrubbed if not c["conversation_id"].startswith("C9")}
by_kind = defaultdict(lambda: {"planted": 0, "caught": 0})
leaks = []
for cid, conv in originals.items():
    text = " ".join(t["text"] for t in conv["transcript"])
    for p in key[cid]["scenario"]["pii"]:
        k = by_kind[p["kind"]]
        k["planted"] += 1
        if leaked(p["value"], p["kind"], text):
            leaks.append({"conversation_id": cid, **p})
        else:
            k["caught"] += 1
planted = sum(k["planted"] for k in by_kind.values())
caught = sum(k["caught"] for k in by_kind.values())

# Names: regex can't catch them. How often does the customer's own name survive?
names_left = sum(  # whole word only: "Riya" must not match inside "shukriya"
    re.search(rf"\b{re.escape(key[cid]['scenario']['customer_name'].split()[0])}\b",
              " ".join(t["text"] for t in conv["transcript"]), re.I) is not None
    for cid, conv in originals.items())

found_by = Counter((f["kind"], f["role"]) for f in findings)

# 4. exact duplicates vs what was planted
groups = exact_duplicates(logs)
found_ids = {cid for g in groups for cid in g}
planted_exact = [i for i in injected if i["kind"] == "exact"]
planted_near = [i for i in injected if i["kind"] == "near"]
hit = lambda items: sum(i["conversation_id"] in found_ids for i in items)  # noqa: E731
natural = [g for g in groups if not any(cid.startswith("C9") for cid in g)]

report = {
    "pii": {"planted": planted, "caught": caught, "catch_rate": round(caught / max(planted, 1), 3),
            "by_kind": dict(by_kind), "leaks": leaks[:20],
            "customer_first_name_still_visible_in": f"{names_left} of {len(originals)} conversations",
            "regex_findings_by_kind_and_role": {f"{k}/{r}": n for (k, r), n in found_by.most_common()}},
    "duplicates": {"exact_planted": len(planted_exact), "exact_found": hit(planted_exact),
                   "near_planted": len(planted_near), "near_found_by_exact_pass": hit(planted_near),
                   "natural_duplicate_groups": len(natural),
                   "natural_examples": natural[:5]},
}
(run_dir / "cleaning_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))

print(f"PII: caught {caught}/{planted} planted values ({report['pii']['catch_rate']:.0%})")
for kind, k in sorted(by_kind.items()):
    print(f"   {kind:<13} {k['caught']}/{k['planted']}")
print(f"   customer's first name still visible in {names_left}/{len(originals)} conversations "
      "(regex can't catch names)")
print("   regex findings (kind/who said it):", dict(found_by.most_common(12)))
print(f"\nDuplicates: exact {hit(planted_exact)}/{len(planted_exact)} found; "
      f"near {hit(planted_near)}/{len(planted_near)} found by the exact pass; "
      f"{len(natural)} natural duplicate groups")
rng = random.Random(0)
print("\nRandom regex findings to eyeball for false positives:")
for f in rng.sample(findings, min(12, len(findings))):
    print(f"   {f['kind']:<11} {f['role']:<8} {f['value']!r}")
print(f"\nSaved: {run_dir}/cleaning_report.json")
