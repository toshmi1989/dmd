"""HL7 FHIR R4: запись визита → Bundle (ТЗ раздел 10; формат обмена с государственными системами, регламент уточняется у МЗ).
Собирается из подписанного документа, поэтому текст старой карты не меняется при правке форм. Ресурсы: Patient, Encounter, Condition, ServiceRequest, MedicationRequest, Composition."""
import uuid

NS = uuid.UUID("6f1b2c9e-1f3a-4c55-9a60-0d2e7a2c5b11")
GENDER = {"m": "male", "f": "female"}


def _id(*parts: str) -> str:
    return str(uuid.uuid5(NS, ":".join(parts)))


def bundle_of_visit(doc: dict) -> dict:
    c = doc["content"]
    pat, visit = c["patient"], c["visit"]
    pid, eid = _id("patient", pat["id"]), _id("encounter", visit["id"])
    entries = [{"fullUrl": f"urn:uuid:{pid}", "resource": {"resourceType": "Patient", "id": pid, "identifier": [{"system": "urn:dmd:patient", "value": pat["id"]}],
                                                              "name": [{"text": pat["full_name"]}], "gender": GENDER.get(pat.get("sex"), "unknown"), "birthDate": pat.get("birth_date")}},
               {"fullUrl": f"urn:uuid:{eid}", "resource": {"resourceType": "Encounter", "id": eid, "status": "finished", "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode", "code": "AMB"},
                                                           "subject": {"reference": f"urn:uuid:{pid}"}, "period": {"start": visit.get("created_at"), "end": doc["signed_at"]}, "reasonCode": [{"text": visit.get("purpose") or ""}]}}]
    for d in c.get("dx", []):
        cid = _id("condition", visit["id"], d["code"])
        entries.append({"fullUrl": f"urn:uuid:{cid}", "resource": {"resourceType": "Condition", "id": cid, "subject": {"reference": f"urn:uuid:{pid}"}, "encounter": {"reference": f"urn:uuid:{eid}"},
                                                                   "code": {"coding": [{"system": "http://hl7.org/fhir/sid/icd-10", "code": d["code"], "display": (d.get("title") or {}).get("ru") or ""}]},
                                                                   "category": [{"text": "primary" if d.get("kind", "main") == "main" else "secondary"}]}})
    for o in c.get("orders", []):
        oid = _id("request", visit["id"], o["kind"], o["code"])
        entries.append({"fullUrl": f"urn:uuid:{oid}", "resource": {"resourceType": "ServiceRequest", "id": oid, "status": "active", "intent": "order", "subject": {"reference": f"urn:uuid:{pid}"},
                                                                   "encounter": {"reference": f"urn:uuid:{eid}"}, "category": [{"text": o["kind"]}], "code": {"coding": [{"system": f"urn:dmd:{o['kind']}", "code": o["code"]}], "text": (o.get("title") or {}).get("ru") if isinstance(o.get("title"), dict) else o.get("title")}}})
    for r in c.get("rx", []):
        rid = _id("rx", visit["id"], r["code"])
        entries.append({"fullUrl": f"urn:uuid:{rid}", "resource": {"resourceType": "MedicationRequest", "id": rid, "status": "active", "intent": "order", "subject": {"reference": f"urn:uuid:{pid}"},
                                                                   "encounter": {"reference": f"urn:uuid:{eid}"}, "medicationCodeableConcept": {"coding": [{"system": "urn:dmd:inn", "code": r["code"]}], "text": r.get("line")},
                                                                   "dosageInstruction": [{"text": r.get("signa") or ""}]}})
    sections = [{"title": s["title"], "text": {"status": "generated", "div": "<div>" + "<br/>".join(s["lines"]).replace("&", "&amp;").replace("<", "&lt;") + "</div>"}} for s in (c.get("text") or {}).get("ru", [])]
    comp = _id("composition", doc["id"])
    entries.insert(0, {"fullUrl": f"urn:uuid:{comp}", "resource": {"resourceType": "Composition", "id": comp, "status": "final", "type": {"text": "Амбулаторная запись визита"}, "subject": {"reference": f"urn:uuid:{pid}"},
                                                                  "encounter": {"reference": f"urn:uuid:{eid}"}, "date": doc["signed_at"], "title": "Запись визита", "section": sections,
                                                                  "attester": [{"mode": "legal", "time": doc["signed_at"]}]}})
    return {"resourceType": "Bundle", "id": _id("bundle", doc["id"]), "type": "document", "timestamp": doc["signed_at"], "identifier": {"system": "urn:dmd:sha256", "value": doc["sha256"]}, "entry": entries}
