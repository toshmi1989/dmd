"""Печатные формы как данные (ТЗ 6.2.6): шаблон = блоки + подстановки по кодам + условия. Чистые функции: по подписанному документу строят то, что печатается."""
from dmd.modules.forms import contract as forms

from . import templating

BASE_VARS = ["patient.full_name", "patient.birth_date", "patient.age", "patient.sex", "visit.purpose", "visit.date", "visit.kind", "risk_group", "signer", "signed_at", "sha256"]
ITEM_VARS = {"dx": ["code", "title", "kind", "suspected"], "rx": ["code", "dose", "freq", "days", "line", "signa"], "orders": ["kind", "code", "title", "reason"]}
BLOCKS = ("heading", "text", "record", "list", "signature")


def _pick(t, lang: str) -> str:
    if isinstance(t, dict):
        return t.get(lang) or t.get("ru") or t.get("uz") or ""
    return "" if t is None else str(t)


NET_VARS = {"net_epicrisis": ["epicrisis.diagnosis", "epicrisis.outcome", "epicrisis.treatment", "epicrisis.recommendations", "from_node", "to_node"],
            "net_conclusion": ["conclusion.text", "conclusion.recommendations", "from_node", "to_node"]}
HEAD_VARS = ["patient.full_name", "patient.birth_date", "patient.age", "patient.sex", "signer", "signed_at", "sha256"]


def net_values(content: dict, meta: dict) -> dict:
    p = content.get("patient", {})
    out = {"patient.full_name": p.get("full_name"), "patient.birth_date": p.get("birth_date"), "patient.age": p.get("age"), "patient.sex": p.get("sex"), "from_node": content.get("from_node"), "to_node": content.get("to_node"),
           "signer": (meta.get("signature") or {}).get("signer_name") or (meta.get("signature") or {}).get("signer") or "", "signed_at": (meta.get("signed_at") or "")[:16].replace("T", " "), "sha256": meta.get("sha256", "")}
    for k in ("epicrisis", "conclusion"):
        for f, v in (content.get(k) or {}).items():
            out[f"{k}.{f}"] = v
    return out


def base_values(content: dict, meta: dict) -> dict:
    if "epicrisis" in content or "conclusion" in content:
        return net_values(content, meta)
    p, v = content.get("patient", {}), content.get("visit", {})
    return {"patient.full_name": p.get("full_name"), "patient.birth_date": p.get("birth_date"), "patient.age": p.get("age"), "patient.sex": p.get("sex"), "visit.purpose": v.get("purpose") or "",
            "visit.date": (v.get("created_at") or "")[:10], "visit.kind": v.get("kind"), "risk_group": content.get("risk_group"), "signer": (meta.get("signature") or {}).get("signer_name") or (meta.get("signature") or {}).get("signer") or "",
            "signed_at": (meta.get("signed_at") or "")[:16].replace("T", " "), "sha256": meta.get("sha256", "")}


def render(template: dict, content: dict, meta: dict, lang: str) -> dict:
    vals = base_values(content, meta)
    out = []
    for b in template["blocks"]:
        if "if" in b and not forms.evaluate(b["if"], vals, None):
            continue
        t = b["type"]
        if t in ("heading", "text"):
            out.append({"type": t, "text": templating.fill(_pick(b["text"], lang), vals)})
        elif t == "record":
            out += [{"type": "section", "title": s["title"], "lines": s["lines"]} for s in (content.get("text") or {}).get(lang, [])]
        elif t == "list":
            items = content.get(b["source"], [])
            if b.get("kinds"):
                items = [i for i in items if i.get("kind") in b["kinds"]]
            lines = [templating.fill(_pick(b["line"], lang), {**vals, **{k: (_pick(v, lang) if isinstance(v, dict) else v) for k, v in i.items()}}) for i in items]
            if lines or b.get("empty"):
                out.append({"type": "section", "title": _pick(b.get("title"), lang), "lines": lines or [_pick(b["empty"], lang)]})
        elif t == "signature":
            out.append({"type": "signature", "text": templating.fill(_pick(b.get("text") or {"ru": "Подписано: {signer}, {signed_at}. SHA-256 {sha256}", "uz": "Imzolagan: {signer}, {signed_at}. SHA-256 {sha256}"}, lang), vals)})
    return {"code": template["code"], "title": _pick(template["title"], lang), "blocks": out}


def errors(template: dict) -> list[str]:
    """Проверка шаблона до публикации: подстановки и условия берут только то, что источник даёт."""
    errs = []
    for i, b in enumerate(template["blocks"], 1):
        where = f"блок {i} ({b['type']})"
        if b["type"] not in BLOCKS:
            errs.append(f"{where}: неизвестный вид блока")
            continue
        allowed = (HEAD_VARS + NET_VARS[template["source"]] if template["source"] in NET_VARS else BASE_VARS) + (ITEM_VARS.get(b.get("source"), []) if b["type"] == "list" else [])
        if b["type"] == "list" and b.get("source") not in ITEM_VARS:
            errs.append(f"{where}: источник должен быть dx, rx или orders")
        texts = [b.get("text"), b.get("line"), b.get("title"), b.get("empty")]
        for tx in texts:
            for lang in ("ru", "uz"):
                for ph in templating.placeholders(_pick(tx, lang) if isinstance(tx, dict) else ""):
                    if ph not in allowed:
                        errs.append(f"{where}: подстановка «{{{ph}}}» не существует (есть: {', '.join(allowed)})")
        from .service import _refs_in
        errs += [f"{where}: условие ссылается на «{r}», которого нет среди значений документа" for r in _refs_in(b.get("if", {})) if r not in (HEAD_VARS + NET_VARS[template["source"]] if template["source"] in NET_VARS else BASE_VARS)]
    return list(dict.fromkeys(errs))
