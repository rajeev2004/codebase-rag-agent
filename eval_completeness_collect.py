import os
os.environ["HF_HUB_OFFLINE"] = "1"
import json
import time
import requests
import uuid

QUESTIONS_FILE = "eval_completeness.json"
API_URL = "http://127.0.0.1:8003/ask"
DELAY_BETWEEN_QUESTIONS = 20   # flat pause after every single question
MAX_RETRIES = 2
RETRY_WAIT = 90                 # if the answer looks like the fallback error, wait and retry

FALLBACK_TEXT = "I am having trouble generating the response right now."

questions = json.load(open(QUESTIONS_FILE))
results = []

for i, item in enumerate(questions):
    session_id = f"eval-{uuid.uuid4().hex[:8]}"
    answer = None

    for attempt in range(MAX_RETRIES + 1):
        resp = requests.post(API_URL, json={"question": item["question"], "session_id": session_id})
        if resp.status_code != 200:
            print(f"  HTTP {resp.status_code} on attempt {attempt+1}: {item['question'][:60]}")
            time.sleep(RETRY_WAIT)
            continue

        data = resp.json()
        answer = data["answer"]
        if answer == FALLBACK_TEXT and attempt < MAX_RETRIES:
            print(f"  Got fallback error, retrying in {RETRY_WAIT}s: {item['question'][:60]}")
            time.sleep(RETRY_WAIT)
            continue
        break

    results.append({**item, "answer": answer})
    print(f"[{i+1}/{len(questions)}] done: {item['question'][:60]}")
    time.sleep(DELAY_BETWEEN_QUESTIONS)

json.dump(results, open("eval_completeness_results.json", "w"), indent=2)
print("\nSaved raw results to eval_completeness_results.json")