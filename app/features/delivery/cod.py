from uuid import UUID

from sqlalchemy.orm import Session

from app.features.finance import service as finance
from app.features.inventory.commands import check, now
from app.features.orders import service as orders
from app.features.orders.models import Order, Quote
from app.features.orders.schemas import QuoteView
from app.features.payments.models import Payment
from app.features.pos.service import cod_drawer

from .models import Shipment
from .schemas import Fulfill


def process(
    db: Session,
    actor: UUID,
    s: Shipment,
    row: Order,
    q: Quote,
    p: Payment,
    data: Fulfill,
) -> bool:
    """Return true when the normal paid-return posting is still required."""
    action = data.action
    if p.method != "cod":
        check(data.cash is None and data.shift is None and action != "settle_cod", 422)
        return action == "post"
    check(p.amount == q.total and p.owner == row.owner and p.outlet == s.outlet)
    if action in ("deliver", "collect"):
        check(p.state == "pending" and row.state == "cod" and data.cash == p.amount)
        finance.capture(db, p.id, row.id, "cod", QuoteView.model_validate(q))
        p.state = row.state = "paid"
        s.collector = actor
        orders.emit(db, row, q)
    elif action == "post" and p.state == "pending":
        check(not s.collector and not data.shift and row.state == "cod")
        p.state = row.state = s.stage = "cancelled"
        row.closed = now()
        row.reason = data.reason
        orders.emit(db, row, q)
    elif action in ("settle_cod", "post"):
        refund = action == "post"
        check(p.state == "paid" and s.collector and bool(s.settlement) == refund)
        if not refund:
            check(s.collector != actor, 403)
            check(data.cash == p.amount)
        check(data.shift, 422)
        assert data.shift
        cod_drawer(db, s.outlet, actor, data.shift, row.id, p.amount, refund)
        finance.transfer_cod(db, s.outlet, actor, row.id, data.shift, p.amount, refund)
        if not refund:
            s.settlement = data.shift
        return refund
    return False
