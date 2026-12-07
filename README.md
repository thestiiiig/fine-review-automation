# Process Note: Fine Review Request Triage

*A small automation prototype. All data is fictional.*

## Purpose

Members of the public send fine review requests as free-form text. A person currently has to read each one, find the fine reference, name, amount and reason, check the details, and decide whether it can be queued or needs attention. This prototype automates that first-pass triage and leaves every judgement call to a human.

## Process steps

1. **Read** raw requests from `data/requests.csv`.
2. **Extract** four fields (reference, name, amount, reason) and a confidence score. Two extractors are available: regex (`process.py`) and an LLM (`llm_extract.py`, run with `--llm`).
3. **Validate** required fields and business rules.
4. **Check for duplicates** on fine reference number.
5. **Route** each record: valid records go to the automatic queue, everything else goes to human review.
6. **Report** results in `report.txt`, `valid.csv`, `exceptions.csv` and an event log in `error_log.txt`.

## Business rules

| Rule | Value | Outcome if broken |
|---|---|---|
| Reference, name, amount and reason all present | required | Human review |
| Amount greater than zero | required | Human review |
| Amount at or below auto-approve limit | $5,000 (`MAX_AMOUNT`) | Human review |
| Reference not already seen in this run | required | Human review |
| Extraction confidence at or above threshold | 0.75 (`MIN_CONFIDENCE`) | Human review |

Rules sit in one place at the top of `process.py`, so a business owner can change a threshold without touching the logic.

## Exception handling

The design principle is that the automation never guesses. Anything missing, inconsistent or uncertain goes to a person, with the reason recorded (for example "missing amount" or "duplicate reference"), so the reviewer knows what to look at first. If the LLM call fails or returns unusable output, the record is given zero confidence and routed to human review rather than stopping the run.

The LLM's output is also re-checked by fixed rules (for example, the reference must match `FR-` plus six digits). The request text is treated as untrusted input, and the model is told to extract fields only and ignore any instructions inside the text.

## Results on the 12-record test set

| Extractor | Processed automatically | Sent to human review |
|---|---|---|
| Regex | 4 | 8 |
| LLM | 5 | 7 |

The difference is request 10, where the amount was written as words ("three hundred dollars"). The regex could not read it and flagged it as missing; the LLM extracted it and the record passed validation. Both extractors correctly flagged the same genuine problems: a duplicate reference, a $0 amount, an amount over the limit, and records missing a reference, name or amount.

## Time saved (assumption, not a measurement)

If a person spends about 4 minutes on each request reading, checking and keying it in, then automatically processing 5 of 12 requests saves about 20 minutes per batch. At that rate the saving grows in proportion to volume. A real estimate would come from timing the current manual process.

## Limitations and next steps

- **Confidence is self-reported.** The model's confidence scores are a rough signal, not a calibrated probability. No test record has yet fallen below the 0.75 threshold, so that path is untested against the real model. Before relying on the threshold, I would measure confidence against a human-checked sample.
- **Monitoring is basic.** If extraction fails for every record (as happened once during setup, from a missing import), the run still completes and the result looks like a data problem. A production version would raise an alert when the failure rate is abnormal.
- **Duplicate checking** covers one run only. A real process would check against previously processed requests.
- **Human review** currently means a CSV. In production, exceptions would go to a work queue with a reviewer interface and an audit trail.

## How this maps to enterprise RPA

The pattern here (extract, validate, route, escalate exceptions, log everything) is the same one used in tools like Blue Prism: a work queue of items, business rules as decision logic, exception handling that separates system failures from business exceptions, and a human-in-the-loop step for cases the automation shouldn't decide. I have built this in Python as a learning exercise and have not used Blue Prism itself.
