"""Наследование «сеть → тип учреждения → учреждение» (ТЗ 6.6). Сетевое описание объявляет, какие ключи можно переопределять (overridable);
учреждение и тип переопределяют только их. Обязательное ядро (код, версия, основание, всё остальное) не переопределяется.
Когда сеть меняет тот же ключ после переопределения, переопределение сохраняется, а расхождение показывается администратору учреждения."""
import copy
import hashlib
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.db import new_id
from dmd.core.errors import DomainError, NotFound
from dmd.modules.org import contract as org

from . import service
from .models import Override

PROTECTED = {"code", "version", "basis", "overridable", "tests", "source", "locked"}


def digest(v) -> str:
    return hashlib.sha256(json.dumps(v, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def allowed(content: dict) -> list[str]:
    return [k for k in content.get("overridable", []) if k not in PROTECTED]


def _chain(db: Session, node_id: str) -> list[tuple[str, str]]:
    """От корня к узлу: (тип, id) — тип применяется раньше узла того же уровня."""
    out = []
    for nid in reversed(org.ancestors(db, node_id)):
        out.append(("type", org.node_info(db, nid)["type"]))
        out.append(("node", nid))
    return out


def resolved(db: Session, code: str, node_id: str | None) -> dict:
    base = service.published(db, code)
    keys = allowed(base)
    if not keys or not node_id:
        return base
    rows = {(o.level, o.target): o for o in db.scalars(select(Override).where(Override.code == code))}
    out = copy.deepcopy(base)
    for step in _chain(db, node_id):
        o = rows.get(step)
        if o:
            for k, v in o.patch.items():
                if k in keys:
                    out[k] = copy.deepcopy(v)
    return out


def conflicts(db: Session, code: str | None = None) -> list[dict]:
    """Переопределения, у которых сеть с тех пор изменила тот же ключ и администратор ещё не подтвердил."""
    q = select(Override)
    if code:
        q = q.where(Override.code == code)
    out = []
    for o in db.scalars(q):
        base = service.published(db, o.code)
        changed = [k for k in o.patch if digest(base.get(k)) != o.base_hashes.get(k)]
        if changed and not o.acknowledged:
            out.append({"code": o.code, "level": o.level, "target": o.target, "keys": changed})
    return out


def overridable_list(db: Session) -> list[dict]:
    return [{"code": r.code, "title": r.content.get("title"), "keys": allowed(r.content)} for r in service.listing(db) if allowed(r.content)]


def overrides_of(db: Session, node_id: str) -> list[dict]:
    """Переопределения, видимые из учреждения: его собственные и своего типа (для справки)."""
    node = org.node_info(db, node_id)
    out = []
    for o in db.scalars(select(Override).where(((Override.level == "node") & (Override.target == node_id)) | ((Override.level == "type") & (Override.target == node["type"]))).order_by(Override.code)):
        base = service.published(db, o.code)
        out.append({"code": o.code, "level": o.level, "target": o.target, "patch": o.patch, "conflict": (not o.acknowledged) and any(digest(base.get(k)) != o.base_hashes.get(k) for k in o.patch)})
    return out


def set_override(db: Session, actor: events.Actor, code: str, level: str, target: str, patch: dict) -> Override:
    base = service.published(db, code)
    keys = allowed(base)
    if not keys:
        raise DomainError("registry.not_overridable", "Это описание нельзя переопределять: сеть не разрешила ни одного ключа.")
    bad = [k for k in patch if k not in keys]
    if bad:
        raise DomainError("registry.key_not_allowed", f"Ключи не разрешены сетью для переопределения: {', '.join(bad)}.", keys=bad, allowed=keys)
    merged = {**copy.deepcopy(base), **copy.deepcopy(patch)}
    errs = service.validate(merged)
    if errs:
        raise DomainError("registry.invalid", "Описание с переопределением не проходит проверку.", errors=errs[:10])
    if level not in ("type", "node"):
        raise DomainError("registry.bad_level", "Уровень — тип учреждения или учреждение.")
    o = db.scalar(select(Override).where(Override.code == code, Override.level == level, Override.target == target)) or Override(id=new_id(), code=code, level=level, target=target)
    o.patch, o.base_hashes, o.acknowledged = patch, {k: digest(base.get(k)) for k in patch}, False
    o.updated_by, o.updated_at = actor.account_id, clock.now()
    db.add(o)
    db.flush()
    events.publish(db, events.Event("registry.override.set", {"code": code, "level": level, "target": target, "keys": sorted(patch)}, target if level == "node" else None, f"override:{code}"), actor)
    return o


def remove(db: Session, actor: events.Actor, code: str, level: str, target: str) -> None:
    o = db.scalar(select(Override).where(Override.code == code, Override.level == level, Override.target == target))
    if not o:
        raise NotFound("registry.override_not_found", "Переопределения нет.")
    db.delete(o)
    db.flush()
    events.publish(db, events.Event("registry.override.removed", {"code": code, "level": level, "target": target}, target if level == "node" else None, f"override:{code}"), actor)


def acknowledge(db: Session, actor: events.Actor, code: str, level: str, target: str) -> None:
    o = db.scalar(select(Override).where(Override.code == code, Override.level == level, Override.target == target))
    if not o:
        raise NotFound("registry.override_not_found", "Переопределения нет.")
    base = service.published(db, code)
    o.base_hashes, o.acknowledged = {k: digest(base.get(k)) for k in o.patch}, True
    db.flush()
