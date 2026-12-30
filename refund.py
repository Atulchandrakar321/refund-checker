#!/usr/bin/env python3
"""Chai Corner Cafe refund decision CLI with an attractive React Ink UI.

Implements the SOP in AGENT.md / "Cafe refund SOP.pdf" in Python; the UI lives
in refund_ink/refund_ink_ui.mjs with a colorized Python fallback.

Run:
    python refund.py
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from enum import Enum
from typing import Callable


MAX_DAYS_FOR_REFUND = 7
MANAGER_APPROVAL_THRESHOLD_INR = 500.0
ALLOWED_PAYMENT_METHODS = {"cash", "upi"}

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
CYAN = "\033[96m"
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
MAGENTA = "\033[95m"
WHITE = "\033[97m"


class Decision(Enum):
    APPROVE = "approve"
    REJECT = "reject"
    NEEDS_MANAGER_APPROVAL = "needs_manager_approval"


@dataclass(frozen=True)
class RefundRequest:
    days_since_purchase: int
    has_bill: bool
    is_opened: bool
    amount_inr: float
    payment_method: str  # "cash" or "upi"


@dataclass(frozen=True)
class RefundResult:
    decision: Decision
    reasons: tuple[str, ...]
    amount_inr: float
    payment_method: str


def normalize_payment_method(value: str) -> str:
    """Normalize and validate payment method (SOP: cash or UPI only)."""
    method = value.strip().lower()
    if method not in ALLOWED_PAYMENT_METHODS:
        allowed = ", ".join(sorted(ALLOWED_PAYMENT_METHODS))
        raise ValueError(f"Payment method must be one of: {allowed}.")
    return method


def decide_refund(request: RefundRequest) -> RefundResult:
    """Apply the cafe refund SOP and return a decision.

    Rules (in SOP order):
    1. Refund allowed only within 7 days of purchase.
    2. Customer must show the bill.
    3. Opened food/drink gets no refund.
    4. Refunds above INR 500 need manager approval.
    """
    payment_method = normalize_payment_method(request.payment_method)
    if request.days_since_purchase < 0:
        raise ValueError("Days since purchase cannot be negative.")
    if request.amount_inr < 0:
        raise ValueError("Refund amount cannot be negative.")

    reasons: list[str] = []

    # Rules 1-3: any failure => Reject.
    if request.days_since_purchase > MAX_DAYS_FOR_REFUND:
        reasons.append(
            f"Purchase is {request.days_since_purchase} day(s) old; refund is allowed only within {MAX_DAYS_FOR_REFUND} days."
        )
    if not request.has_bill:
        reasons.append("Customer did not show the bill.")
    if request.is_opened:
        reasons.append("Food/drink has been opened; opened items are not refundable.")

    if reasons:
        return RefundResult(
            decision=Decision.REJECT,
            reasons=tuple(reasons),
            amount_inr=request.amount_inr,
            payment_method=payment_method,
        )

    # Rule 4: above INR 500 needs manager approval. Exactly 500 does not.
    if request.amount_inr > MANAGER_APPROVAL_THRESHOLD_INR:
        return RefundResult(
            decision=Decision.NEEDS_MANAGER_APPROVAL,
            reasons=(
                f"Amount is INR {format_inr(request.amount_inr)}, which is above INR {format_inr(MANAGER_APPROVAL_THRESHOLD_INR)}; manager approval is required.",
            ),
            amount_inr=request.amount_inr,
            payment_method=payment_method,
        )

    return RefundResult(
        decision=Decision.APPROVE,
        reasons=("All SOP checks passed.",),
        amount_inr=request.amount_inr,
        payment_method=payment_method,
    )


def format_inr(amount: float) -> str:
    """Format an INR amount without unnecessary decimals."""
    if float(amount).is_integer():
        return str(int(amount))
    return f"{amount:.2f}".rstrip("0").rstrip(".")


def decide_from_json(payload: str) -> str:
    """Evaluate a JSON refund request using the SOP; return JSON (used by the Ink UI)."""
    data = json.loads(payload)
    request = RefundRequest(
        days_since_purchase=int(data["days_since_purchase"]),
        has_bill=bool(data["has_bill"]),
        is_opened=bool(data["is_opened"]),
        amount_inr=float(data["amount_inr"]),
        payment_method=str(data["payment_method"]),
    )
    result = decide_refund(request)
    return json.dumps(
        {
            "decision": result.decision.value,
            "reasons": list(result.reasons),
            "amount_inr": result.amount_inr,
            "payment_method": result.payment_method,
        }
    )


def _enable_windows_ansi() -> None:
    if os.name != "nt":
        return
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)) == 0:
            return
        ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        kernel32.SetConsoleMode(handle, mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING)
    except Exception:
        return


def _configure_console() -> None:
    """Best-effort UTF-8 output and ANSI support for Windows consoles."""
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    _enable_windows_ansi()


def prompt_text(prompt: str, input_fn: Callable[[str], str] = input) -> str:
    while True:
        value = input_fn(prompt).strip()
        if value:
            return value
        print("  Please enter a value.")


def prompt_int(prompt: str, *, min_value: int | None = None, input_fn: Callable[[str], str] = input) -> int:
    while True:
        raw = prompt_text(prompt, input_fn=input_fn)
        try:
            value = int(raw)
        except ValueError:
            print("  Please enter a whole number (e.g., 2).")
            continue
        if min_value is not None and value < min_value:
            print(f"  Value must be {min_value} or more.")
            continue
        return value


def prompt_amount(prompt: str, input_fn: Callable[[str], str] = input) -> float:
    while True:
        raw = prompt_text(prompt, input_fn=input_fn).replace(",", "").replace("₹", "").replace("INR", "").strip()
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a valid amount (e.g., 450 or 450.50).")
            continue
        if value < 0:
            print("  Amount cannot be negative.")
            continue
        return value


def prompt_yes_no(prompt: str, input_fn: Callable[[str], str] = input) -> bool:
    while True:
        raw = prompt_text(prompt, input_fn=input_fn).lower()
        if raw in {"y", "yes"}:
            return True
        if raw in {"n", "no"}:
            return False
        print("  Please answer with 'y' or 'n'.")


def prompt_payment_method(prompt: str, input_fn: Callable[[str], str] = input) -> str:
    while True:
        raw = prompt_text(prompt, input_fn=input_fn)
        try:
            return normalize_payment_method(raw)
        except ValueError as exc:
            print(f"  {exc}")


def _play_intro() -> None:
    """Play the coffee shop refund intro (only in interactive terminals)."""
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return
    try:
        import refund_dance
        refund_dance.play_intro()
    except Exception:
        pass  # Intro is decorative; never block a refund check.


def _play_approval_dance() -> None:
    """Play the pixel mascot dance when a refund is approved."""
    try:
        import refund_dance
        refund_dance.play_dance(color=sys.stdout.isatty())
    except Exception:
        pass  # Dance is decorative; the decision is already displayed.


def display_result(result: RefundResult) -> None:
    icons = {
        Decision.APPROVE: "✅",
        Decision.REJECT: "❌",
        Decision.NEEDS_MANAGER_APPROVAL: "🟡",
    }
    titles = {
        Decision.APPROVE: "APPROVED",
        Decision.REJECT: "NOT APPROVED",
        Decision.NEEDS_MANAGER_APPROVAL: "MANAGER APPROVAL NEEDED",
    }
    badges = {
        Decision.APPROVE: "[ APPROVED ]",
        Decision.REJECT: "[ NOT APPROVED ]",
        Decision.NEEDS_MANAGER_APPROVAL: "[ ASK MANAGER ]",
    }

    icon = icons[result.decision]
    title = titles[result.decision]
    badge = badges[result.decision]
    color = {
        Decision.APPROVE: GREEN,
        Decision.REJECT: RED,
        Decision.NEEDS_MANAGER_APPROVAL: YELLOW,
    }[result.decision]

    print()
    print(f"{CYAN}{BOLD}╔══════════════════════════════════════════╗{RESET}")
    print(f"{CYAN}{BOLD}║      ☕  CHAI CORNER CAFE  •  REFUND     ║{RESET}")
    print(f"{CYAN}{BOLD}╚══════════════════════════════════════════╝{RESET}")
    print()
    print(f"  {color}{BOLD}{icon}  {title}  {icon}{RESET}")
    print(f"  {color}{badge}{RESET}")
    print()
    print(f"  {DIM}Amount :{RESET} {WHITE}{BOLD}INR {format_inr(result.amount_inr)}{RESET}")
    print(f"  {DIM}Payment:{RESET} {WHITE}{BOLD}{result.payment_method.upper()}{RESET} {DIM}(refund via same method){RESET}")
    print()
    print(f"  {MAGENTA}{BOLD}Details:{RESET}")
    for reason in result.reasons:
        print(f"   {color}•{RESET} {reason}")

    if result.decision is Decision.APPROVE:
        print()
        print(f"  {GREEN}{BOLD}>>> Pay back INR {format_inr(result.amount_inr)} via {result.payment_method.upper()}.{RESET}")
        _play_approval_dance()
    elif result.decision is Decision.NEEDS_MANAGER_APPROVAL:
        print()
        print(f"  {YELLOW}{BOLD}>>> Escalate to manager for approval before issuing refund.{RESET}")
    else:
        print()
        print(f"  {RED}{BOLD}>>> No refund will be issued.{RESET}")

    print()
    print(f"  {DIM}------------------------------------------{RESET}")
    print(f"  {BOLD}FINAL DECISION: {color}{icon} {title}{RESET}")
    print(f"  {DIM}------------------------------------------{RESET}")


def collect_request(input_fn: Callable[[str], str] = input) -> RefundRequest:
    print()
    print(f"{CYAN}{BOLD}☕  Chai Corner Cafe - Refund Checker{RESET}")
    print(f"{DIM}Answer the questions below to check refund eligibility.{RESET}")
    print(f"{DIM}SOP: within 7 days · bill required · unopened · > INR 500 needs manager{RESET}")
    print()

    days_since_purchase = prompt_int(f"{CYAN}Days since purchase: {RESET}", min_value=0, input_fn=input_fn)
    has_bill = prompt_yes_no(f"{CYAN}Do you have the bill? (y/n): {RESET}", input_fn=input_fn)
    is_opened = prompt_yes_no(f"{CYAN}Was the food/drink opened? (y/n): {RESET}", input_fn=input_fn)
    amount_inr = prompt_amount(f"{CYAN}Refund amount (INR): {RESET}", input_fn=input_fn)
    payment_method = prompt_payment_method(f"{CYAN}Original payment method (cash/upi): {RESET}", input_fn=input_fn)

    return RefundRequest(
        days_since_purchase=days_since_purchase,
        has_bill=has_bill,
        is_opened=is_opened,
        amount_inr=amount_inr,
        payment_method=payment_method,
    )


def run_ink_ui() -> int:
    """Launch the React Ink UI (Node.js) for an attractive interactive experience."""
    root = os.path.dirname(os.path.abspath(__file__))
    ui_dir = os.path.join(root, "refund_ink")
    script = os.path.join(ui_dir, "refund_ink_ui.mjs")
    node_modules = os.path.join(ui_dir, "node_modules")

    node = shutil.which("node")
    if not node or not os.path.isfile(script) or not os.path.isdir(node_modules):
        return run_python_fallback()

    # In non-interactive terminals, Ink raw-mode input won't work; use Python fallback.
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        return run_python_fallback()

    env = os.environ.copy()
    env["REFUND_PYTHON"] = sys.executable
    env["REFUND_POLICY_SCRIPT"] = os.path.abspath(__file__)
    env["REFUND_DANCE_SCRIPT"] = os.path.join(root, "refund_dance.py")
    _play_intro()
    try:
        completed = subprocess.run([node, script], cwd=root, env=env)
        return int(completed.returncode)
    except KeyboardInterrupt:
        print("\n\nRefund check cancelled.")
        return 130
    except Exception:
        # Fall back to Python UI if Node/Ink fails for any reason.
        return run_python_fallback()


def run_python_fallback() -> int:
    _configure_console()
    _play_intro()
    try:
        request = collect_request()
        result = decide_refund(request)
    except (KeyboardInterrupt, EOFError):
        print("\n\nRefund check cancelled.")
        return 130
    except ValueError as exc:
        print(f"\nError: {exc}")
        return 1

    display_result(result)
    return 0


def main(argv: list[str] | None = None) -> int:
    """Entry point: JSON policy mode for the Ink UI, otherwise the interactive app."""
    args = sys.argv[1:] if argv is None else list(argv)
    if len(args) == 2 and args[0] == "--decide":
        try:
            print(decide_from_json(args[1]))
            return 0
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
    # Use the Ink UI in interactive terminals; Python fallback keeps it runnable everywhere.
    return run_ink_ui()


if __name__ == "__main__":
    raise SystemExit(main())
