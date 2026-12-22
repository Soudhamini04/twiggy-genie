"""Time-based simulator: persist ordered events, catch up after restarts."""
from datetime import timedelta, timezone
from sqlalchemy import select, update

from ..commerce_schemas import OrderOutput, OrderLine, EventOutput
from ..models import Order, OrderItem, OrderEvent, utc_now
from .commerce import CommerceError

# Demo clock (seconds), independent of the actual estimated delivery minutes.
SCHEDULE = ((0, "PLACED"), (8, "ACCEPTED"), (16, "PREPARING"),
            (28, "OUT_FOR_DELIVERY"), (45, "DELIVERED"))
STATUSES = [status for _, status in SCHEDULE]
TERMINAL = {"DELIVERED", "CANCELLED"}


def as_utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def locked_order(db, order_id, user_id=None):
    predicates = [Order.id == order_id]
    if user_id is not None:
        predicates.append(Order.user_id == user_id)
    result = db.execute(update(Order).where(*predicates).values(status=Order.status)
                       .execution_options(synchronize_session=False))
    if result.rowcount != 1:
        raise CommerceError("order_not_found", "Order not found", 404)
    return db.scalar(select(Order).where(*predicates).execution_options(populate_existing=True))


def advance_order(db, order, now=None):
    if order.status in TERMINAL:
        return
    now = now or utc_now()
    placed = as_utc(order.placed_at)
    elapsed = (now - placed).total_seconds()
    current_index = STATUSES.index(order.status)
    for index, (seconds, status) in enumerate(SCHEDULE):
        if index > current_index and elapsed >= seconds:
            at = placed + timedelta(seconds=seconds)
            db.add(OrderEvent(order_id=order.id, status=status, created_at=at))
            order.status = status
            order.updated_at = at


def order_dto(db, order):
    items = db.scalars(select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.dish_id)).all()
    events = db.scalars(select(OrderEvent).where(OrderEvent.order_id == order.id).order_by(OrderEvent.created_at)).all()
    return OrderOutput(order_id=order.id, restaurant_id=order.restaurant_id, status=order.status,
                       total=order.total_paise / 100, eta_minutes=order.eta_minutes,
                       placed_at=as_utc(order.placed_at),
                       items=[OrderLine(dish_id=i.dish_id, name=i.name, price=i.unit_price_paise / 100,
                                        quantity=i.quantity, veg_type=i.veg_type,
                                        jain_friendly=i.jain_friendly, allergens=i.allergens) for i in items],
                       events=[EventOutput(status=e.status, created_at=as_utc(e.created_at)) for e in events])


def track_order(db, user_id, order_id):
    order = locked_order(db, order_id, user_id)
    advance_order(db, order)
    db.flush()
    result = order_dto(db, order)
    db.commit()
    return result


def cancel_order(db, user_id, order_id):
    order = locked_order(db, order_id, user_id)
    advance_order(db, order)
    if order.status == "CANCELLED":
        result = order_dto(db, order)
        db.commit()
        return result
    if order.status not in {"PLACED", "ACCEPTED"}:
        # Persist the simulated progression even if cancellation isn't allowed.
        db.commit()
        raise CommerceError("too_late_to_cancel", "Order is already being prepared or delivered", 409)
    order.status = "CANCELLED"
    order.updated_at = utc_now()
    db.add(OrderEvent(order_id=order.id, status="CANCELLED", created_at=order.updated_at))
    db.flush()
    result = order_dto(db, order)
    db.commit()
    return result


def tick_all(db):
    ids = db.scalars(select(Order.id).where(Order.status.not_in(TERMINAL))).all()
    db.rollback()
    for order_id in ids:
        try:
            order = locked_order(db, order_id)
            advance_order(db, order)
            db.commit()
        except CommerceError:
            db.rollback()
