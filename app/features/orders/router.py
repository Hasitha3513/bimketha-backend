from uuid import UUID

from fastapi import APIRouter, Query

from app.db.session import DB
from app.features.governance.schemas import Key
from app.features.governance.service import require
from app.features.identity.dependencies import User

from . import center, mail, notifications, service, templates
from .schemas import (
    Activity,
    Cancel,
    ChangeMail,
    Checkout,
    CustomerOrderView,
    FailedNotice,
    MailHistory,
    MailPreview,
    MailSettings,
    MailTrial,
    OrderNotice,
    QueueItem,
    QuoteView,
    RequestQuote,
    RetryNotice,
    RetryReceipt,
    ReviewCommand,
    ReviewNote,
    TemplateCommand,
    TemplateDesk,
    TemplateEntry,
)

router = APIRouter(tags=["orders"])


@router.post("/quotes")
def quote(db: DB, user: User, data: RequestQuote) -> QuoteView:
    return service.quote(db, user.id, data)


@router.post("/orders", status_code=201)
def checkout(db: DB, user: User, data: Checkout) -> CustomerOrderView:
    return service.checkout(db, user.id, data)


@router.get("/orders")
def history(db: DB, user: User) -> list[CustomerOrderView]:
    return service.history(db, user.id)


@router.get("/orders/{id}")
def detail(db: DB, user: User, id: UUID) -> CustomerOrderView:
    return service.detail(db, user.id, id)


@router.post("/orders/{id}/cancel")
def cancel(db: DB, user: User, id: UUID, data: Cancel) -> CustomerOrderView:
    return service.cancel(db, user.id, id, data)


NOTICES = "/outlets/{outlet}/order-notices"


@router.get(NOTICES)
def inbox(
    db: DB, user: User, outlet: Key, page: int = Query(0, ge=0, le=1000000)
) -> list[OrderNotice]:
    return notifications.inbox(db, user.id, outlet, page)


@router.post(NOTICES + "/{event}/read")
def read_notice(db: DB, user: User, outlet: Key, event: UUID) -> OrderNotice:
    return notifications.mark_read(db, user.id, outlet, event)


@router.get(NOTICES + "/failed")
def failed_notices(
    db: DB, user: User, outlet: Key, page: int = Query(0, ge=0, le=1000000)
) -> list[FailedNotice]:
    return notifications.failures(db, user.id, outlet, page)


@router.post(NOTICES + "/{event}/retry")
def retry_notice(
    db: DB, user: User, outlet: Key, event: UUID, data: RetryNotice
) -> RetryReceipt:
    return notifications.retry(db, user.id, outlet, event, data)


@router.get(NOTICES + "/email")
def email_preferences(db: DB, user: User, outlet: Key) -> MailSettings:
    return mail.settings(db, user.id, outlet)


@router.post(NOTICES + "/email")
def save_email_preferences(
    db: DB, user: User, outlet: Key, data: ChangeMail
) -> MailSettings:
    return mail.change(db, user.id, outlet, data)


@router.get(NOTICES + "/email/history")
def email_history(
    db: DB, user: User, outlet: Key, page: int = Query(0, ge=0, le=1000000)
) -> list[MailHistory]:
    return mail.history(db, user.id, outlet, page)


TEMPLATES = NOTICES + "/email/templates"


@router.get(TEMPLATES)
def mail_templates(
    db: DB, user: User, outlet: Key, page: int = Query(0, ge=0, le=1000000)
) -> TemplateDesk:
    return templates.desk(db, user.id, outlet, page)


@router.post(TEMPLATES)
def edit_template(
    db: DB, user: User, outlet: Key, data: TemplateCommand
) -> TemplateEntry:
    return templates.command(db, user.id, outlet, data)


@router.post(TEMPLATES + "/preview")
def preview_template(db: DB, user: User, outlet: Key, data: MailTrial) -> MailPreview:
    require(db, user.id, outlet, *templates.STAFF, area="orders")
    return templates.preview(data.content, data.locale, data.state)


@router.get("/orders/{id}/activity")
def activity(db: DB, user: User, id: UUID) -> Activity:
    return center.activity(db, user.id, id)


@router.get("/outlets/{outlet}/order-center")
def order_queue(
    db: DB,
    user: User,
    outlet: Key,
    kind: center.QueueFilter = "all",
    order_id: UUID | None = None,
    page: int = Query(0, ge=0, le=1000000),
) -> list[QueueItem]:
    return center.queue(db, user.id, outlet, kind, order_id, page)


@router.post("/outlets/{outlet}/order-center/{id}")
def triage(
    db: DB, user: User, outlet: Key, id: UUID, data: ReviewCommand
) -> ReviewNote:
    return center.review(db, user.id, outlet, id, data)
