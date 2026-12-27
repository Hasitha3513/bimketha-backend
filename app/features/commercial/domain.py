from decimal import ROUND_HALF_UP, Decimal

from app.features.inventory.commands import check

from .schemas import MODES, Calculation, CommercialPlan, CommercialSample


def money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def charge(plan: CommercialPlan, base: Decimal) -> Decimal:
    mode = plan.mode
    if mode in ("disabled", "zero", "free", "exempt"):
        return money(Decimal(0))
    if plan.decision == "D01" and (not base or base < plan.minimum):
        return money(Decimal(0))
    if mode == "inclusive":
        amount = base * plan.rate / (100 + plan.rate)
    elif mode in ("threshold", "monthly_target"):
        amount = plan.fixed if base >= plan.threshold else Decimal(0)
    elif mode in ("whole", "progressive"):
        amount = Decimal(0)
        for i, band in enumerate(plan.bands):
            if base < band.start:
                break
            if mode == "whole":
                amount = base * band.rate / 100
            else:
                end = (
                    min(base, plan.bands[i + 1].start)
                    if i + 1 < len(plan.bands)
                    else base
                )
                amount += (end - band.start) * band.rate / 100
    else:
        amount = plan.fixed + base * plan.rate / 100
    if plan.decision == "D02":
        amount = max(amount, plan.minimum)
    return money(min(amount, plan.cap) if plan.cap else amount)


def evaluate(plan: CommercialPlan, sample: CommercialSample) -> Calculation:
    check(plan.decision in MODES, 422)
    check(plan.starts <= sample.day <= plan.ends)
    original = charge(plan, sample.base)
    base = sample.base - sample.refund
    amount = charge(plan, base)
    return Calculation(
        original=original,
        amount=amount,
        change=amount - original,
        net=money(base - amount if plan.mode == "inclusive" else base),
        total=money(base + amount if plan.mode == "exclusive" else base),
    )
