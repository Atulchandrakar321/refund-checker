# AGENT.md — Cafe Refund SOP (Python)

## Purpose
This repository is a Python project that implements the **Chai Corner Café — Standard Operating Procedure: Customer Refunds**.

The source of truth for business rules is `Cafe refund SOP.pdf` (in the repo root). When code and this document disagree, follow the SOP and update code/tests accordingly.

## SOP (source of truth)

**Refund rules**
1. A refund is allowed only within **7 days** of purchase.
2. The customer must show the **bill**.
3. Food or drink that has been **opened** gets **no refund**.
4. Refunds above **INR 500** need **manager approval**.

**Decision logic (apply in order)**
- If **any** of rules 1–3 fails: **Reject**.
- If rules 1–3 pass and the amount is **above INR 500**: **Ask manager**.
- Otherwise: **Approve**.

**Payout**
- Refunds are paid back the **same way** the customer paid (**cash** or **UPI**).

> Note: The PDF renders the currency symbol ambiguously; the confirmed manager-approval threshold is **INR 500**.

## Implementation guidance

- Model the decision as pure, testable logic (no I/O in the core decision function).
- Suggested inputs for the decision function: `days_since_purchase` (int), `has_bill` (bool), `is_opened` (bool), `amount_inr` (number), `payment_method` (`"cash" | "upi"`).
- Suggested outcome: an explicit result such as `approve` / `reject` / `needs_manager_approval`, plus a clear reason when rejecting or escalating.
- Enforce the SOP literally:
  - "Within 7 days" means `days_since_purchase <= 7` is eligible (do not tighten/loosen without confirming).
  - "Above INR 500" means `amount_inr > 500` triggers manager approval (500 exactly does **not** require approval).
  - Validate/normalize `payment_method` to `cash` or `upi`; refunds must use the original payment method.
- Keep business rules in one place (e.g., a `refund_policy`/`rules` module) so they are easy to audit against the SOP.

## Project conventions

- Target Python 3.10+ (use type hints and `dataclasses`/`Enum` where they clarify the domain).
- Keep the code small and readable; prefer explicit names over abbreviations.
- Add/keep docstrings for public functions that state the rule they implement.
- No new dependencies unless clearly justified; prefer the standard library.

Suggested layout (adapt to what exists; do not churn structure unnecessarily):
```text
.
├── AGENT.md
├── Cafe refund SOP.pdf
├── pyproject.toml / requirements.txt   (if/when deps or tooling are added)
├── src/ or <package_name>/             # application code
│   └── refund_policy.py                # core SOP decision logic
└── tests/
    └── test_refund_policy.py
```

## Testing

- Use `pytest` for tests when a test setup exists or is added.
- Cover at least these cases (mirror the SOP):
  - Reject when purchase is older than 7 days.
  - Reject when bill is missing.
  - Reject when item is opened.
  - Reject when multiple rule-1–3 conditions fail (reason should be clear/deterministic).
  - Approve when rules 1–3 pass and amount is <= INR 500.
  - "Ask manager" when rules 1–3 pass and amount is > INR 500.
  - Boundary: exactly 7 days (allowed) and exactly INR 500 (no manager approval).
  - Payment method is preserved/validated as cash or UPI.

Run (once configured):
```bash
python -m pytest -q
```

## Agent working guidelines

- Read the relevant code and tests before editing; preserve existing style and public APIs unless the change requires otherwise.
- Do not invent refund rules beyond the SOP. If a case is ambiguous, surface the ambiguity and pick the most literal reading.
- When changing decision logic, update/add tests in the same change.
- Keep changes minimal and focused; avoid unrelated refactors.
- Prefer Windows-compatible commands in examples (`python`, `py -m pytest`) when giving run instructions.
