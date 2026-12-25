from __future__ import annotations

import time
from dataclasses import dataclass

from models import (
    SILVER_VALUE,
    BankLoan,
    CurrencyType,
    FactionStanding,
    Party,
    Wallet,
)

# ---------------------------------------------------------------------------
# Result Containers
# ---------------------------------------------------------------------------

@dataclass
class ExchangeResult:
    success: bool
    from_type: CurrencyType
    to_type: CurrencyType
    qty_from: int
    qty_to: int
    fee_silver: int
    remainder_silver: int
    message: str


@dataclass
class LootRepaymentResult:
    original_loot_silver: int
    deducted_for_loans: int
    net_loot_silver: int
    loans_paid_off: int
    bank_exp_gained: int
    defaulted_loans: list[BankLoan]
    trigger_ambush: bool
    messages: list[str]


# ---------------------------------------------------------------------------
# 1. Currency Exchange (5% Fee on Checkout Total)
# ---------------------------------------------------------------------------

def _deduct_silver_from_wallet(wallet: Wallet, amount_silver: int) -> bool:
    """
    Deduct an arbitrary silver value from a Wallet using higher denominations
    if needed, returning change in lower denominations.
    """
    total = wallet.total_in_silver()
    if total < amount_silver:
        return False

    remaining = total - amount_silver
    wallet.gem, remaining = divmod(remaining, SILVER_VALUE[CurrencyType.GEM])
    wallet.platinum, remaining = divmod(remaining, SILVER_VALUE[CurrencyType.PLATINUM])
    wallet.gold, remaining = divmod(remaining, SILVER_VALUE[CurrencyType.GOLD])
    wallet.silver = remaining
    return True


def exchange_currency(
    wallet: Wallet,
    from_type: CurrencyType,
    to_type: CurrencyType,
    qty_from: int,
) -> ExchangeResult:
    """
    Convert `qty_from` of `from_type` into `to_type`.
    Charges a single 5% fee on the checkout total of the higher-value
    denomination involved in the exchange.
    """
    if from_type == to_type or qty_from <= 0:
        return ExchangeResult(
            success=False, from_type=from_type, to_type=to_type,
            qty_from=qty_from, qty_to=0, fee_silver=0, remainder_silver=0,
            message="Invalid exchange parameters.",
        )

    if wallet.get(from_type) < qty_from:
        return ExchangeResult(
            success=False, from_type=from_type, to_type=to_type,
            qty_from=qty_from, qty_to=0, fee_silver=0, remainder_silver=0,
            message=f"Insufficient {from_type.value} to exchange.",
        )

    from_rate = SILVER_VALUE[from_type]
    to_rate = SILVER_VALUE[to_type]
    gross_silver = qty_from * from_rate

    # Determine how many whole units of `to_type` fit in the gross value
    qty_to, remainder_silver = divmod(gross_silver, to_rate)
    if qty_to <= 0:
        return ExchangeResult(
            success=False, from_type=from_type, to_type=to_type,
            qty_from=qty_from, qty_to=0, fee_silver=0, remainder_silver=0,
            message=f"Amount is too small to yield at least 1 {to_type.value}.",
        )

    # Fee is 5% of the higher-value denomination's total at checkout
    higher_value_total = max(qty_from * from_rate, qty_to * to_rate)
    fee_silver = max(1, round(higher_value_total * 0.05))

    # Must be able to cover the 5% fee (from remaining wallet + conversion remainder)
    if wallet.total_in_silver() - (qty_to * to_rate) < fee_silver:
        return ExchangeResult(
            success=False, from_type=from_type, to_type=to_type,
            qty_from=qty_from, qty_to=0, fee_silver=fee_silver, remainder_silver=0,
            message=f"Cannot cover the 5% checkout fee ({fee_silver} Silver).",
        )

    # Execute atomically via wallet normalization
    wallet.add(from_type, -qty_from)
    wallet.add(to_type, qty_to)
    if remainder_silver > 0:
        wallet.add(CurrencyType.SILVER, remainder_silver)

    _deduct_silver_from_wallet(wallet, fee_silver)

    return ExchangeResult(
        success=True,
        from_type=from_type,
        to_type=to_type,
        qty_from=qty_from,
        qty_to=qty_to,
        fee_silver=fee_silver,
        remainder_silver=remainder_silver,
        message=(
            f"Exchanged {qty_from} {from_type.value} -> {qty_to} {to_type.value} "
            f"(5% fee: {fee_silver} Silver, change: {remainder_silver} Silver)."
        ),
    )


# ---------------------------------------------------------------------------
# 2. Bank Loans (10% - 33% Interest & Auto-Deduction on Loot)
# ---------------------------------------------------------------------------

def get_bank_interest_rate(bank_faction: FactionStanding | None) -> float:
    """
    Map Bank Faction Level (1..5) to interest rate:
      Level 1 -> 0.33 (33%)
      Level 2 -> 0.2725
      Level 3 -> 0.215
      Level 4 -> 0.1575
      Level 5 -> 0.10 (10%)
    """
    level = bank_faction.level if bank_faction else 1
    level = max(1, min(5, level))
    rate = 0.33 - ((level - 1) * (0.23 / 4))
    return round(rate, 4)


def take_bank_loan(
    party: Party,
    bank_faction_id: str,
    principal_silver: int,
    duration_seconds: float = 7 * 24 * 3600,
    now_ts: float | None = None,
) -> BankLoan:
    """Issue a loan to the party, depositing principal into their wallet."""
    now = now_ts if now_ts is not None else time.time()
    bank_faction = party.factions.get(bank_faction_id)
    interest_rate = get_bank_interest_rate(bank_faction)
    total_owed = round(principal_silver * (1.0 + interest_rate))

    loan = BankLoan(
        principal_silver=principal_silver,
        interest_rate=interest_rate,
        remaining_silver=total_owed,
        due_timestamp=now + duration_seconds,
        active=True,
    )
    party.active_loans.append(loan)
    party.wallet.add(CurrencyType.SILVER, principal_silver)
    return loan


def process_loot_with_loans(
    party: Party,
    loot_silver: int,
    bank_faction_id: str,
    now_ts: float | None = None,
) -> LootRepaymentResult:
    """
    Auto-deduct active loan balances from incoming loot.
    - On-time payoff grants Bank faction XP.
    - Past-due unpaid loans drop Bank faction level and flag a high-level ambush.
    """
    now = now_ts if now_ts is not None else time.time()
    remaining_loot = max(0, loot_silver)
    deducted = 0
    paid_off = 0
    bank_exp_gained = 0
    defaulted: list[BankLoan] = []
    messages: list[str] = []

    bank_faction = party.factions.get(bank_faction_id)

    for loan in party.active_loans:
        if not loan.active:
            continue

        # 1. Auto-deduct from incoming loot first
        if remaining_loot > 0 and loan.remaining_silver > 0:
            payment = min(remaining_loot, loan.remaining_silver)
            loan.remaining_silver -= payment
            remaining_loot -= payment
            deducted += payment

        # 2. Check payoff
        if loan.remaining_silver <= 0:
            loan.active = False
            paid_off += 1
            if now <= loan.due_timestamp:
                xp = max(25, round(loan.principal_silver * 0.05))
                bank_exp_gained += xp
                if bank_faction:
                    bank_faction.adjust_exp(xp)
                messages.append(f"Loan paid in full on time! (+{xp} Bank Faction XP)")
            else:
                messages.append("Overdue loan finally cleared.")
            continue

        # 3. Check default (past due and still owes balance)
        if now > loan.due_timestamp:
            loan.active = False
            defaulted.append(loan)
            if bank_faction:
                bank_faction.level = max(1, bank_faction.level - 1)
                bank_faction.exp = 0
            messages.append(
                "Loan defaulted! Bank reputation dropped and debt collectors are inbound."
            )

    # Keep only still-active loans
    party.active_loans = [ln for ln in party.active_loans if ln.active]

    # Deposit net loot into wallet
    if remaining_loot > 0:
        party.wallet.add(CurrencyType.SILVER, remaining_loot)

    return LootRepaymentResult(
        original_loot_silver=loot_silver,
        deducted_for_loans=deducted,
        net_loot_silver=remaining_loot,
        loans_paid_off=paid_off,
        bank_exp_gained=bank_exp_gained,
        defaulted_loans=defaulted,
        trigger_ambush=len(defaulted) > 0,
        messages=messages,
    )


# ---------------------------------------------------------------------------
# 3. Opposed Faction EXP Adjustments (/+ and /-)
# ---------------------------------------------------------------------------

def apply_faction_shift(
    factions: dict[str, FactionStanding],
    faction_id: str,
    delta_exp: int,
    opposing_ratio: float = 0.5,
) -> dict[str, int]:
    """
    Apply a quest's /+ (positive) or /- (negative) faction EXP shift.
    If the faction has an `opposed_faction_id`, the rival automatically shifts
    in the opposite direction scaled by `opposing_ratio`.

    Returns a dict of {faction_id: actual_delta_applied}.
    """
    applied: dict[str, int] = {}
    target = factions.get(faction_id)
    if not target:
        return applied

    target.adjust_exp(delta_exp)
    applied[faction_id] = delta_exp

    if target.opposed_faction_id and target.opposed_faction_id in factions:
        rival = factions[target.opposed_faction_id]
        rival_delta = -round(delta_exp * opposing_ratio)
        if rival_delta != 0:
            rival.adjust_exp(rival_delta)
            applied[rival.faction_id] = rival_delta

    return applied
