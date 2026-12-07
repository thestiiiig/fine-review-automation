"""
Fine Review Request Triage - a small RPA-style automation (all data is fake).

Process:
  1. Read raw review requests
  2. Extract fields (ref, name, amount, reason) and score confidence
  3. Validate required fields and business rules
  4. Check for duplicates
  5. Route: valid -> auto-queue, exceptions -> human review
  6. Write report and error log
"""
import argparse
import csv
import logging
import os
import re
from collections import Counter
from datetime import datetime

INPUT_FILE = "data/requests.csv"
MAX_AMOUNT = 5000          # business rule: above this goes to a human
MIN_CONFIDENCE = 0.75      # business rule: below this goes to a human

os.makedirs("output", exist_ok=True)

logging.basicConfig(
    filename="output/error_log.txt",
    filemode="w",
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

logging.getLogger("httpx").setLevel(logging.WARNING)


def extract_fields(text):
    """Pull fields out of messy free text. Returns (fields dict, confidence 0-1)."""
    ref = re.search(r"\bFR-\d{6}\b", text)
    name = re.search(r"Name:\s*([A-Z][A-Za-z'\-]+(?: [A-Z][A-Za-z'\-]+)+)", text)
    amount = re.search(r"\$\s?([\d,]+(?:\.\d{1,2})?)", text)
    reason = re.search(r"Reason:\s*(.+?)(?:\.\s|\.$|$)", text)

    fields = {
        "ref": ref.group(0) if ref else None,
        "name": name.group(1) if name else None,
        "amount": float(amount.group(1).replace(",", "")) if amount else None,
        "reason": reason.group(1).strip() if reason else None,
    }
    confidence = sum(v is not None for v in fields.values()) / len(fields)
    return fields, confidence


def validate(fields, confidence):
    """Return a list of problems. Empty list means the record is valid."""
    problems = []
    for key in ("ref", "name", "amount", "reason"):
        if fields[key] is None:
            problems.append(f"missing {key}")
    if fields["amount"] is not None:
        if fields["amount"] <= 0:
            problems.append("amount must be greater than zero")
        elif fields["amount"] > MAX_AMOUNT:
            problems.append(f"amount exceeds auto-approve limit (${MAX_AMOUNT})")
    if confidence < MIN_CONFIDENCE and not problems:
        problems.append("low extraction confidence")
    return problems


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--llm", action="store_true",
                        help="use the LLM extractor instead of regex")
    args = parser.parse_args()
    if args.llm:
        from llm_extract import extract_fields_llm as extractor
    else:
        extractor = extract_fields

    valid, exceptions = [], []
    seen_refs = set()

    with open(INPUT_FILE, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    for row in rows:
        rid = row["id"]
        fields, confidence = extractor(row["raw_text"])
        problems = validate(fields, confidence)

        if fields["ref"] and fields["ref"] in seen_refs:
            problems.append("duplicate reference")
        if fields["ref"]:
            seen_refs.add(fields["ref"])

        record = {"id": rid, **fields, "confidence": round(confidence, 2)}
        if problems:
            record["problems"] = "; ".join(problems)
            exceptions.append(record)
            logging.warning("Request %s sent to human review: %s", rid, record["problems"])
        else:
            valid.append(record)
            logging.info("Request %s processed automatically", rid)

    write_csv("output/valid.csv", valid, ["id", "ref", "name", "amount", "reason", "confidence"])
    write_csv("output/exceptions.csv", exceptions,
              ["id", "ref", "name", "amount", "reason", "confidence", "problems"])
    write_report(len(rows), valid, exceptions)
    print(f"Processed {len(rows)} requests: {len(valid)} automatic, {len(exceptions)} for human review.")
    print("See the output/ folder.")


def write_csv(path, records, columns):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(records)


def write_report(total, valid, exceptions):
    reasons = Counter()
    for rec in exceptions:
        for p in rec["problems"].split("; "):
            reasons[p] += 1
    lines = [
        "FINE REVIEW TRIAGE REPORT",
        f"Run time: {datetime.now():%Y-%m-%d %H:%M}",
        f"Total requests:        {total}",
        f"Processed automatically: {len(valid)} ({len(valid) / total:.0%})",
        f"Sent to human review:    {len(exceptions)} ({len(exceptions) / total:.0%})",
        "",
        "Exception reasons:",
    ]
    lines += [f"  - {reason}: {count}" for reason, count in reasons.most_common()]
    with open("output/report.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()