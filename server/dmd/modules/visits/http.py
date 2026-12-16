from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from dmd.core.db import get_db
from dmd.core.errors import Forbidden
from dmd.modules.identity.contract import Principal, actor, auth, require, roles_at, scope_nodes
from dmd.modules.patients import contract as patients

from . import service

router = APIRouter(prefix="/api/visits", tags=["visits"])


def _visit(db: Session, p: Principal, visit_id: str, permission: str = "visits.work"):
    v = service.get(db, visit_id)
    require(db, p, permission, v.node_id)
    return v


def _role(db: Session, p: Principal, v) -> str:
    """Роль пользователя на текущем этапе визита."""
    service._editable(v) if v.document_id else None      # подписанный визит: точная причина, а не «не ваш этап»
    card, mine = service.card_of(db, v), roles_at(db, p, v.node_id)
    if card and card["role"] in mine:
        return card["role"]
    raise Forbidden("visits.not_your_stage", "Визит сейчас на другом этапе — с ним работает другая роль.")


def _summary(db: Session, v) -> dict:
    return {"id": v.id, "stage": v.stage, "urgent": v.urgent, "purpose": v.purpose, "signed": v.document_id is not None, "document_id": v.document_id,
            "patient": patients.info(db, v.patient_id), "booking": service.bookings.of_visit(db, v), "kind": service.kind_out(db, v)}


class VisitIn(BaseModel):
    patient_id: str
    purpose: str = ""
    track: str | None = None      # регистратура может сразу отметить тип обращения; медсестра его подтверждает или меняет


@router.post("", status_code=201)
def create(body: VisitIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    node = patients.info(db, body.patient_id)["node_id"]
    require(db, p, "visits.create", node)
    route = service.registry.published(db, service.ROUTE)
    mine = roles_at(db, p, node)
    role = next((r for r in mine if any(r in t["who"] for t in route["transitions"] if t["from"] == route["stages"][0])), "")
    # Врач без регистратуры и медсестры: принимает пациента сам, визит сразу на его этапе, доврачебный осмотр заполняет он.
    doctor = not role and (card := service.card_of_stage(db, route, route["stages"][2])) is not None and card["role"] in mine
    return _summary(db, service.create(db, actor(request, p), role, patient_id=body.patient_id, purpose=body.purpose, took=doctor, track=body.track))


@router.post("/{visit_id}/no-show")
def no_show(visit_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Пациент не явился. Отмечает регистратура: визит закрывается и пропадает из очередей."""
    v = service.get(db, visit_id)
    require(db, p, "visits.create", v.node_id)
    return _summary(db, service.no_show(db, actor(request, p), v))


@router.get("/{visit_id}/referrals/{code}/slots")
def referral_slots(visit_id: str, code: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Свободные времена специалистов профиля, на которого выдано направление."""
    v = _visit(db, p, visit_id)
    _role(db, p, v)
    return service.specialists.slots(db, v, code)


class BookIn(BaseModel):
    slot: str


@router.post("/{visit_id}/referrals/{code}/book", status_code=201)
def referral_book(visit_id: str, code: str, body: BookIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    v = _visit(db, p, visit_id)
    _role(db, p, v)
    return service.specialists.book(db, actor(request, p), v, code, body.slot)


class KindIn(BaseModel):
    value: str


@router.put("/{visit_id}/kind")
def set_kind(visit_id: str, body: KindIn, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Первичный или повторный визит — выбор врача на своём этапе."""
    v = _visit(db, p, visit_id)
    _role(db, p, v)
    return service.set_kind(db, v, body.value)


class TrackIn(BaseModel):
    value: str | None = None


@router.put("/{visit_id}/track")
def set_track(visit_id: str, body: TrackIn, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Тип обращения (острое / хроническое / профилактика) — медсестра или врач на своём этапе; null — вернуть подсказку системы."""
    v = _visit(db, p, visit_id)
    _role(db, p, v)
    if not (service.card_of(db, v) or {}).get("track_choice"):
        raise Forbidden("visits.no_track_here", "На этом этапе тип обращения не выбирается.")
    return service.set_track(db, v, body.value)


@router.get("/{visit_id}/dynamics")
def dynamics(visit_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    v = _visit(db, p, visit_id)
    _role(db, p, v)
    return service.dynamics(db, v)


@router.get("/queue")
def queue(with_: str = Query("", alias="with"), p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Очередь роли. Регистратура видит всех, кто сейчас на приёме; врач с with=nurse — ещё и тех, кого можно принять самому."""
    roles = [r.code for _, r in p.grants]
    try:
        nodes = scope_nodes(db, p, "visits.work")
    except Forbidden:        # права работать с визитами нет — регистратура: общий список, без права открывать карточки
        return service.queue(db, scope_nodes(db, p, "visits.create"), roles, everyone=True)
    return service.queue(db, nodes, roles, with_nurse=with_ == "nurse")


@router.get("/today")
def today(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Регистратура: где сейчас каждый пациент сегодняшнего приёма."""
    return service.today_list(db, scope_nodes(db, p, "visits.create"))


@router.post("/{visit_id}/take")
def take(visit_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Врач принимает пациента, который ждёт медсестру."""
    v = _visit(db, p, visit_id)
    return _summary(db, service.take(db, actor(request, p), v, roles_at(db, p, v.node_id)))


@router.get("/{visit_id}")
def get(visit_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return _summary(db, _visit(db, p, visit_id))


@router.get("/{visit_id}/history")
def history(visit_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """История амбулаторных карт — роли, чья карточка её открывает (врач на своём этапе)."""
    v = _visit(db, p, visit_id)
    _role(db, p, v)
    return service.history(db, v)


@router.post("/{visit_id}/history/seen")
def history_seen(visit_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    v = _visit(db, p, visit_id)
    _role(db, p, v)
    service.mark_history_seen(db, actor(request, p), v)
    return service.history(db, v)


@router.get("/{visit_id}/card")
def card(visit_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Карточка визита для роли пользователя: шаги и формы, положенные этому пациенту; данные другой роли — только для просмотра."""
    v = _visit(db, p, visit_id)
    role = _role(db, p, v)
    service.require_history(db, v)
    c = service.card_of(db, v)
    steps = service.compose(db, v, c)
    summary = _summary(db, v)
    if not any(st.get("kind") for st in c["steps"]):        # выбор «первичный / повторный» есть только у карточки, где он что-то меняет
        summary["kind"] = None
    summary["track"] = service.track_out(db, v) if c.get("track_choice") else None
    checklist = service.prevent_checklist(db, v, c) if c.get("checklist") and service.track_of(db, v) == "prevent" else None
    return {"visit": summary, "card": {"code": c["code"], "title": c["title"], "role": role}, "steps": steps,
            "attention": service.attention(db, v) if any(s["block"] == "attention" for s in steps) else [],
            "danger": service.danger(db, v), "flags": service.vital_flags(db, v), "dx": [service.dx_out(d) for d in service.dx_list(db, v.id)],
            "orders": service.orders_out(db, v.id), "rx": service.rx_out(db, v.id), "next": service.next_moves(db, v, role),
            "todo": service.incomplete_steps(db, v), "checklist": checklist, "passport": service.passport(db, v, c) if c.get("passport") else None}


class FormIn(BaseModel):
    answers: dict[str, Any] = {}
    finish: bool = False
    refused: bool = False


@router.put("/{visit_id}/forms/{form_code}")
def save_form(visit_id: str, form_code: str, body: FormIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    v = _visit(db, p, visit_id)
    return service.save_form(db, actor(request, p), v, _role(db, p, v), form_code, body.answers, finish=body.finish, refused=body.refused)


@router.post("/{visit_id}/forms/{form_code}/repeat")
def repeat_form(visit_id: str, form_code: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Хроника: «как в прошлый раз» — ответы прошлой подписанной карты черновиком; врач сверяет и закрывает форму сам."""
    v = _visit(db, p, visit_id)
    return service.repeat_last(db, actor(request, p), v, _role(db, p, v), form_code)


@router.get("/{visit_id}/next-control")
def next_control(visit_id: str, days: int | None = None, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Пациент на диспансерном учёте: когда прийти снова (предложение системы) и свободное время в этот день."""
    v = _visit(db, p, visit_id)
    _role(db, p, v)
    return service.next_control(db, v, days)


class NextIn(BaseModel):
    day: str
    time: str


@router.post("/{visit_id}/next-control", status_code=201)
def book_next(visit_id: str, body: NextIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    v = _visit(db, p, visit_id)
    _role(db, p, v)
    return service.book_next(db, actor(request, p), v, body.day, body.time)


class MoveIn(BaseModel):
    to: str


@router.post("/{visit_id}/move")
def move(visit_id: str, body: MoveIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    v = _visit(db, p, visit_id)
    res = service.move(db, actor(request, p), v, _role(db, p, v), body.to)
    return {"stage": v.stage, "urgent": v.urgent, "branched": res["branched"]}


@router.get("/{visit_id}/dx/frequent")
def dx_frequent(visit_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.dx_frequent(db, _visit(db, p, visit_id), p.account.id)


@router.get("/{visit_id}/dx/search")
def dx_search(visit_id: str, q: str = "", p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.dx_search(db, _visit(db, p, visit_id), q)


class DxIn(BaseModel):
    code: str
    kind: str | None = None
    suspected: bool = False


@router.post("/{visit_id}/dx", status_code=201)
def dx_add(visit_id: str, body: DxIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    v = _visit(db, p, visit_id)
    _role(db, p, v)
    d = service.dx_add(db, actor(request, p), v, body.code, body.kind, body.suspected)
    return service.dx_out(d)


class DxKindIn(BaseModel):
    kind: str


@router.put("/{visit_id}/dx/{code}/kind")
def dx_kind(visit_id: str, code: str, body: DxKindIn, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    v = _visit(db, p, visit_id)
    _role(db, p, v)
    d = service.dx_set_kind(db, v, code, body.kind)
    return service.dx_out(d)


@router.get("/{visit_id}/dx/{code}/variants")
def dx_variants(visit_id: str, code: str, base: int | None = None, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    _visit(db, p, visit_id)
    return service.icd_variants.bases(db, code) if base is None else service.icd_variants.rows(db, code, base)


@router.get("/{visit_id}/dx/{code}/route")
def dx_route(visit_id: str, code: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Подсказка маршрута по реестру DMED: проект, не утверждён — показывается с пометкой, ничего не решает сама."""
    return {"route": service.dx_route(db, _visit(db, p, visit_id), code)}


class DxClinicalIn(BaseModel):
    base: int | None = None
    segs: list[int] = []
    values: dict[str, str] = {}


@router.put("/{visit_id}/dx/{code}/clinical")
def dx_clinical(visit_id: str, code: str, body: DxClinicalIn, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    v = _visit(db, p, visit_id)
    _role(db, p, v)
    choice = None if body.base is None else {"base": body.base, "segs": body.segs, "values": body.values}
    return service.dx_out(service.dx_set_clinical(db, v, code, choice))


class DxSuspectedIn(BaseModel):
    suspected: bool


@router.put("/{visit_id}/dx/{code}/suspected")
def dx_suspected(visit_id: str, code: str, body: DxSuspectedIn, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    v = _visit(db, p, visit_id)
    _role(db, p, v)
    return service.dx_out(service.dx_set_suspected(db, v, code, body.suspected))


@router.delete("/{visit_id}/dx/{code}")
def dx_remove(visit_id: str, code: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    v = _visit(db, p, visit_id)
    _role(db, p, v)
    service.dx_remove(db, v, code)
    return {"status": "ok"}


@router.get("/{visit_id}/advice")
def advice(visit_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Прогноз: предупреждения и заметки правил с основаниями."""
    return service.advice(db, _visit(db, p, visit_id))


@router.get("/{visit_id}/catalog")
def catalog(visit_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    _visit(db, p, visit_id)
    return service.catalog(db)


@router.get("/{visit_id}/protocols")
def protocols(visit_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.visit_protocols(db, _visit(db, p, visit_id))


@router.get("/{visit_id}/suggestions")
def suggestions(visit_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.suggestions(db, _visit(db, p, visit_id))


class OrderIn(BaseModel):
    kind: str
    code: str


class OrdersIn(BaseModel):
    items: list[OrderIn]
    education: bool = False      # темы обучения пациента сохраняются отдельно от назначений


@router.put("/{visit_id}/orders")
def set_orders(visit_id: str, body: OrdersIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    v = _visit(db, p, visit_id)
    _role(db, p, v)
    service.set_orders(db, actor(request, p), v, [x.model_dump() for x in body.items], body.education)
    return service.orders_out(db, v.id)


@router.get("/{visit_id}/risk-group")
def risk_group(visit_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.risk_group(db, _visit(db, p, visit_id))


class GroupIn(BaseModel):
    group: int


@router.put("/{visit_id}/risk-group")
def confirm_risk_group(visit_id: str, body: GroupIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Группу подтверждает или меняет врач (ТЗ, Б.2, строка 28)."""
    v = _visit(db, p, visit_id, "visits.sign")
    _role(db, p, v)
    return service.confirm_risk_group(db, actor(request, p), v, body.group)


class RxIn(BaseModel):
    code: str
    dose: str | None = None
    freq: int | None = None
    days: int | None = None
    amount: float | None = None     # жидкая форма: объём на приём (мл или капли); не задан — по весу ребёнка
    reason: dict | None = None      # обоснование из рекомендации: {text, source, refs}


class RxListIn(BaseModel):
    items: list[RxIn]


@router.get("/{visit_id}/rx/catalog")
def rx_catalog(visit_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    _visit(db, p, visit_id)
    return service.rx_catalog(db)


@router.put("/{visit_id}/rx")
def set_rx(visit_id: str, body: RxListIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Рецепты по МНН. Строка рецепта на латыни собирается сервером: Rp.: Tab. Enalaprili 0,01 N. 60 D.S."""
    v = _visit(db, p, visit_id, "visits.sign")
    _role(db, p, v)
    return service.set_rx(db, actor(request, p), v, [x.model_dump() for x in body.items])


class SignIn(BaseModel):
    risk_group: int | None = None      # группа риска подтверждается вместе с подписью, одной транзакцией


@router.get("/{visit_id}/prints")
def prints(visit_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Печатные формы, доступные для подписанного визита."""
    v = _visit(db, p, visit_id)
    return service.print_forms(db, v)


@router.get("/{visit_id}/print/{code}")
def print_form(visit_id: str, code: str, lang: str = "uz", p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.print_form(db, _visit(db, p, visit_id), code, lang)


@router.get("/{visit_id}/control-day")
def control_day(visit_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Дата повторного приёма, которую система предлагает сейчас: запись на контроль или график диспансерного наблюдения."""
    return {"control": service.control_day(db, _visit(db, p, visit_id))}


@router.get("/{visit_id}/review")
def review(visit_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Проверка карты перед подписью: расхождения, которые врач подтверждает или исправляет (docs/24-card-review.md)."""
    v = _visit(db, p, visit_id)
    items = service.review(db, v)
    service.review_seen(db, v, items)
    return {"items": items}


class ReviewIn(BaseModel):
    ok: bool


@router.put("/{visit_id}/review/{code}")
def review_confirm(visit_id: str, code: str, body: ReviewIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    v = _visit(db, p, visit_id, "visits.sign")
    role = _role(db, p, v)
    return {"items": service.review_confirm(db, actor(request, p), v, role, code, body.ok)}


@router.post("/{visit_id}/sign")
def sign(visit_id: str, request: Request, body: SignIn | None = None, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    v = _visit(db, p, visit_id, "visits.sign")
    role = _role(db, p, v)
    if body and body.risk_group is not None:
        service.confirm_risk_group(db, actor(request, p), v, body.risk_group)
    doc = service.sign(db, actor(request, p), v, role, p.account.display_name)
    return {"document_id": doc["id"], "sha256": doc["sha256"], "signature": doc["signature"], "signed_at": doc["signed_at"], "stage": v.stage, "visit_id": v.id, "text": doc["content"].get("text"),
            "memo": doc.get("memo"), "memo_to": service.memo_channel(db, v.patient_id) if doc.get("memo") else None}
