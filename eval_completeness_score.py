import json

results = json.load(open("eval_completeness_results.json"))

total = len(results)
fully_passed = 0
rows = []

for item in results:
    answer = item.get("answer") or ""
    answer_lower = answer.lower()
    must_mention = item["must_mention"]

    hits = [term for term in must_mention if term.lower() in answer_lower]
    misses = [term for term in must_mention if term.lower() not in answer_lower]

    passed = len(misses) == 0
    if passed:
        fully_passed += 1

    rows.append({
        "question": item["question"][:70],
        "expected_file": item["expected_file"],
        "hit_count": len(hits),
        "total_terms": len(must_mention),
        "misses": misses,
        "passed": passed,
        "status_code": item.get("status_code"),
    })

print(f"Fully passed: {fully_passed}/{total} ({fully_passed/total*100:.0f}%)\n")

for r in rows:
    marker = "PASS" if r["passed"] else "FAIL"
    print(f"[{marker}] {r['hit_count']}/{r['total_terms']}  {r['question']}")
    if r["misses"]:
        print(f"       missing: {r['misses']}")
    if r["status_code"]:
        print(f"       HTTP error: {r['status_code']}")

json.dump(rows, open("eval_completeness_scored.json", "w"), indent=2)
print("\nSaved detailed scoring to eval_completeness_scored.json")