"""JSON Schema видов описаний. Формат формы, правила и перехода — Приложение А ТЗ. Описание, не прошедшее схему, не публикуется."""

TEXT = {"type": "object", "properties": {"uz": {"type": "string"}, "ru": {"type": "string"}}, "minProperties": 1, "additionalProperties": False}
LEAF_OPS = ["eq", "ne", "gt", "gte", "lt", "lte", "in", "contains", "filled", "prefix"]
CONDITION = {
    "$id": "condition", "type": "object",
    "oneOf": [
        {"required": ["all"], "properties": {"all": {"type": "array", "items": {"$ref": "condition"}, "minItems": 1}}, "additionalProperties": False},
        {"required": ["any"], "properties": {"any": {"type": "array", "items": {"$ref": "condition"}, "minItems": 1}}, "additionalProperties": False},
        {"required": ["not"], "properties": {"not": {"$ref": "condition"}}, "additionalProperties": False},
        # Подсчёт выполненных условий: «не менее N из» (результаты опросников по приказу).
        {"required": ["count"], "properties": {"count": {"type": "array", "items": {"$ref": "condition"}, "minItems": 1}, **{op: {"type": "number"} for op in ("eq", "gt", "gte", "lt", "lte")}}, "minProperties": 2, "maxProperties": 2, "additionalProperties": False},
        {"required": ["field"], "properties": {"field": {"type": "string"}, **{op: {} for op in LEAF_OPS}}, "minProperties": 2, "maxProperties": 2, "additionalProperties": False},
        {"required": ["calc"], "properties": {"calc": {"type": "string"}, **{op: {} for op in LEAF_OPS}}, "minProperties": 2, "maxProperties": 2, "additionalProperties": False},
        {"required": ["patient"], "properties": {"patient": {"enum": ["sex", "age", "age_months", "pregnant", "chronic_count", "chronic"]}, **{op: {} for op in LEAF_OPS}}, "minProperties": 2, "maxProperties": 2, "additionalProperties": False},
    ],
}
HEAD = {"code": {"type": "string", "pattern": r"^[a-z][a-z0-9_.]*$"}, "version": {"type": "integer", "minimum": 1},
        "title": TEXT, "basis": {"type": "object"},
        # Какие ключи вправе переопределить тип учреждения и учреждение (ТЗ 6.6); задаёт администратор сети.
        "overridable": {"type": "array", "items": {"type": "string"}, "uniqueItems": True}}

FIELD = {
    "type": "object", "required": ["code", "type", "label"], "additionalProperties": False,
    "properties": {
        "code": {"type": "string", "pattern": r"^[a-z][a-z0-9_]*$"},      # постоянный код поля (ТЗ 3.3)
        "type": {"enum": ["text", "number", "choice", "multi", "yesno", "date", "calc", "section", "note"]},
        "label": TEXT, "hint": TEXT, "required": {"type": "boolean"},
        # Вывод из использования: поле не показывается и не требуется, но остаётся в схеме — старые карты его хранят (ТЗ 6.4.4).
        "retired": {"type": "boolean"}, "normal": {"type": "string"},
        "unit": {"type": "string"}, "min": {"type": "number"}, "max": {"type": "number"},
        # Текст — не длиннее maxlen (по умолчанию 4000); дата — не раньше past_days дней назад и не позже future_days вперёд.
        "maxlen": {"type": "integer", "minimum": 1}, "past_days": {"type": "integer", "minimum": 0}, "future_days": {"type": "integer", "minimum": 0},
        # У варианта — постоянный код; правила сравнивают код, не текст (ТЗ 3.3).
        "options": {"type": "array", "minItems": 1, "items": {"type": "object", "required": ["code", "label"], "additionalProperties": False,
                                                              "properties": {"code": {"type": "string"}, "label": TEXT, "say": TEXT, "level": {"enum": ["warn", "danger"]}}}},
        "show_if": {"$ref": "condition"}, "require_if": {"$ref": "condition"}, "formula": {"type": "string"},
        # «Не спрашивать дважды»: значение берётся из ответа другой формы этого визита (map — перевод вариантов; below — порог для числа).
        "from": {"type": "object", "additionalProperties": False, "properties": {"form": {"type": "string"}, "field": {"type": "string"}, "orders": {"type": "string"}, "value": {"type": "string"}, "control": {"enum": ["day"]},
                 "map": {"type": "object"}, "below": {"type": "object", "required": ["lt", "then", "else"], "properties": {"lt": {"type": "number"}, "then": {"type": "string"}, "else": {"type": "string"}}}}},
        "asks": {"type": "array", "items": {"type": "string"}}, "sees": {"type": "array", "items": {"type": "string"}},
        # У раздела: коды жалоб медсестры, при которых раздел открывается первым (острое обращение — короткий путь).
        "focus": {"type": "array", "items": {"type": "string"}},
        # false — вопрос требует осмотра (бледность, лимфоузлы): в дистанционном опросе не задаётся (ТЗ 7.3).
        "remote": {"type": "boolean"},
        # Как задать вопрос вслух (голосовой помощник), если подпись поля короткая: «Boʻy» → «Boʻyingiz necha santimetr?».
        "say": TEXT,
        # Балльная анкета: баллы ответа ({код: балл} у выбора, полосы [{lt|lte, p}] у числа) и итоговое расчётное поле со «score».
        "points": {"oneOf": [{"type": "object", "additionalProperties": {"type": "number"}},
                             {"type": "array", "minItems": 1, "items": {"type": "object", "required": ["p"], "additionalProperties": False,
                                                                       "properties": {"p": {"type": "number"}, "lt": {"type": "number"}, "lte": {"type": "number"}}}}]},
        "score": {"type": "object", "additionalProperties": False, "properties": {"patient": {"type": "object", "additionalProperties": {"type": "array"}}}},
    },
}
SCHEMAS = {
    "form": {"type": "object", "required": ["code", "version", "title", "fields"], "additionalProperties": False, "properties": {
        **HEAD, "applies": {"type": "object", "additionalProperties": False, "properties": {
            "sex": {"enum": ["f", "m"]}, "age_min": {"type": "number"}, "age_max": {"type": "number"}, "period_months": {"type": "number"},
            "ages": {"type": "array", "items": {"type": "integer"}, "minItems": 1}, "pregnant": {"type": "boolean"}}},
        "fields": {"type": "array", "minItems": 1, "items": FIELD},
        # Что показать вместо результата, пока ответы другой роли не получены («Врач дополнит при осмотре»).
        "waiting_text": TEXT,
        # Только дистанционный опросник (ТЗ 7.3): в карту очного визита по префиксу шага не попадает — очно эти вопросы уже задаёт другая форма.
        "remote_only": {"type": "boolean"},
        # Примеры формы: ответы → что должно получиться; прогоняются при проверке пакета (эталонные сценарии).
        "tests": {"type": "array", "items": {"type": "object", "required": ["given", "expect"]}},
        # Проверки ввода между полями и по правдоподобию: формула expr вне [min, max] → block (нельзя сохранить) или confirm
        # (сохранить можно после «перемерил, верно»); fix — исправление в одно касание (рост 1,75 → 175). prev_<поле>, prev_days —
        # значение из последней подписанной карты и сколько дней назад.
        "checks": {"type": "array", "items": {"type": "object", "required": ["code", "expr", "level", "fields", "text"], "additionalProperties": False, "properties": {
            "code": {"type": "string", "pattern": r"^[a-z][a-z0-9_]*$"}, "expr": {"type": "string"}, "min": {"type": "number"}, "max": {"type": "number"},
            "level": {"enum": ["block", "confirm"]}, "fields": {"type": "array", "minItems": 1, "items": {"type": "string"}}, "text": TEXT,
            "when": {"$ref": "condition"},
            "fix": {"type": "object", "required": ["field", "expr"], "additionalProperties": False, "properties": {"field": {"type": "string"}, "expr": {"type": "string"}}}}}},
        "result": {"type": "array", "items": {"type": "object", "required": ["level", "when", "text"], "additionalProperties": False, "properties": {
            "level": {"enum": ["ok", "warn", "bad"]}, "when": {"$ref": "condition"}, "text": TEXT,
            "suggest": {"type": "array", "items": {"type": "object", "minProperties": 1, "maxProperties": 1}}}}}}},
    "rule": {"type": "object", "required": ["code", "version", "when", "then"], "additionalProperties": False, "properties": {
        **HEAD, "when": {"$ref": "condition"}, "then": {"type": "array", "minItems": 1}, "explain": TEXT,
        # Откуда правило: документ из dict.protocols (sources) и страница — врач открывает PDF на этой странице (ТЗ 6.2.4).
        "refs": {"type": "array", "items": {"type": "object", "required": ["src"], "additionalProperties": False, "properties": {"src": {"type": "string"}, "page": {"type": "integer", "minimum": 1}}}}, "grounds": {"type": "array", "items": {"type": "object", "required": ["when", "text"], "additionalProperties": False, "properties": {"when": {"$ref": "condition"}, "text": TEXT}}},
        "allow_conflict_with": {"type": "array", "items": {"type": "string"}},
        "allow_conflict_with": {"type": "array", "items": {"type": "string"}},
        "tests": {"type": "array", "items": {"type": "object", "required": ["given", "expect"]}}}},
    "route": {"type": "object", "required": ["code", "version", "title", "stages", "transitions"], "additionalProperties": False, "properties": {
        **HEAD, "stages": {"type": "array", "minItems": 2, "items": {"type": "string"}},
        "transitions": {"type": "array", "minItems": 1, "items": {"type": "object", "required": ["from", "to", "who"], "additionalProperties": False, "properties": {
            "from": {"type": "string"}, "to": {"type": "string"}, "who": {"type": "array", "items": {"type": "string"}, "minItems": 1},
            "require": {"type": "array", "items": {"type": "string"}},
            "branch": {"type": "array", "items": {"type": "object", "required": ["when", "to"], "properties": {"when": {"$ref": "condition"}, "to": {"type": "string"}}}},
            "notify": {"type": "array", "items": {"type": "string"}}, "sla_minutes": {"type": "integer", "minimum": 1}}}},
        "cards": {"type": "object", "additionalProperties": {"type": "string"}}}},
    "dict": {"type": "object", "required": ["code", "version", "title"], "properties": HEAD},
    # Показатель/отчёт (ТЗ 6.2.8): что считаем (источник), какие записи берём (фильтр), как режем (разрезы), чем меряем (число или доля).
    "report": {"type": "object", "required": ["code", "version", "title", "source", "measure"], "additionalProperties": False, "properties": {
        **HEAD, "source": {"enum": ["visits"]}, "filter": {"$ref": "condition"},
        "group_by": {"type": "array", "maxItems": 2, "items": {"enum": ["day", "month", "node_id", "stage", "urgent", "kind", "signed", "risk_group", "sex", "age_group", "dx", "dx_group", "review_item"]}},
        "measure": {"oneOf": [{"type": "object", "required": ["type"], "additionalProperties": False, "properties": {"type": {"const": "count"}}},
                              {"type": "object", "required": ["type", "where"], "additionalProperties": False, "properties": {"type": {"const": "share"}, "where": {"$ref": "condition"}}}]}}},
    # Печатная форма (ТЗ 6.2.6): блоки с подстановками и условиями. locked — утверждённая МЗ форма: менять может только тот, у кого право registry.locked.
    "document": {"type": "object", "required": ["code", "version", "title", "source", "blocks"], "additionalProperties": False, "properties": {
        **HEAD, "source": {"enum": ["visit_record", "net_epicrisis", "net_conclusion"]}, "locked": {"type": "boolean"},
        "blocks": {"type": "array", "minItems": 1, "items": {"type": "object", "required": ["type"], "additionalProperties": False, "properties": {
            "type": {"enum": ["heading", "text", "record", "list", "signature"]}, "text": TEXT, "line": TEXT, "title": TEXT, "empty": TEXT, "if": {"$ref": "condition"},
            "source": {"enum": ["dx", "rx", "orders"]}, "kinds": {"type": "array", "items": {"type": "string"}}}}}}},
    # Уведомление (ТЗ 6.2.7): событие → условие по его данным → каналы → текст uz/ru с подстановками из данных события.
    "notice": {"type": "object", "required": ["code", "version", "title", "event", "channels", "text"], "additionalProperties": False, "properties": {
        **HEAD, "event": {"type": "string"}, "when": {"$ref": "condition"}, "kind": {"enum": ["booking", "visit", "result", "rx"]},
        "channels": {"type": "array", "minItems": 1, "uniqueItems": True, "items": {"enum": ["cabinet", "telegram"]}}, "text": TEXT}},
    # Эталонный сценарий (ТЗ 6.4.5): факты визита → какие правила обязаны сработать / промолчать, как должен вести себя маршрут. Прогоняется на каждом пакете до публикации.
    "scenario": {"type": "object", "required": ["code", "version", "title", "given", "expect"], "additionalProperties": False, "properties": {
        **HEAD, "patient": {"type": "object"}, "given": {"type": "object"},
        "expect": {"type": "object", "additionalProperties": False, "properties": {
            "fires": {"type": "array", "items": {"type": "string"}}, "silent": {"type": "array", "items": {"type": "string"}},
            "route": {"type": "array", "items": {"type": "object", "required": ["route", "from", "to", "role", "allowed"], "additionalProperties": False, "properties": {
                "route": {"type": "string"}, "from": {"type": "string"}, "to": {"type": "string"}, "role": {"type": "string"}, "data": {"type": "object"},
                "allowed": {"type": "boolean"}, "lands": {"type": "string"}}}}}}}},
    "role": {"type": "object", "required": ["code", "version", "title", "permissions"], "additionalProperties": False, "properties": {
        **HEAD, "permissions": {"type": "array", "items": {"type": "string"}}, "requires_2fa": {"type": "boolean"}, "requires_password": {"type": "boolean"},
        "idle_minutes": {"type": "integer", "minimum": 1}, "workplace": {"type": "string"}, "service": {"type": "boolean"}}},
    "workplace": {"type": "object", "required": ["code", "version", "title", "sections"], "additionalProperties": False, "properties": {
        **HEAD, "sections": {"type": "array", "minItems": 1, "items": {"type": "object", "required": ["code", "title"], "additionalProperties": False, "properties": {
            "code": {"type": "string"}, "title": TEXT, "icon": {"type": "string"}, "permission": {"type": "string"}, "basis": {"type": "object"},
            # Группа в меню и подсказка «зачем этот раздел» — для понятной навигации (раздел без группы показывается как раньше).
            "group": {"type": "string"}, "hint": TEXT}}}}},
}
SCHEMAS["card"] = {"type": "object", "required": ["code", "version", "title", "role", "stage", "steps"], "additionalProperties": False, "properties": {
    **HEAD, "role": {"type": "string"}, "stage": {"type": "string"},
    # История карт перед визитом (ТЗ 7.1 А): требовать ли просмотр и сколько последних карт показывать целиком.
    "history": {"type": "object", "additionalProperties": False, "properties": {"require_seen": {"type": "boolean"}, "full": {"type": "integer", "minimum": 1}}},
    # На этой карточке выбирается тип обращения (острое / хроническое / профилактика).
    "track_choice": {"type": "boolean"},
    # Профилактический приём: измерения, которые входят в чек-лист (анкеты скрининга, программы и прививки добавляются сами).
    "checklist": {"type": "array", "items": {"type": "string"}},
    # Паспорт пациента над визитом: какие измерения (поля формы, по визитам) и анализы («исследование.показатель») показывать в динамике.
    "passport": {"type": "object", "additionalProperties": False, "properties": {
      "measures": {"type": "array", "items": {"type": "object", "required": ["key", "title", "form", "fields"], "additionalProperties": False, "properties": {
        "key": {"type": "string", "pattern": r"^[a-z][a-z0-9_]*$"}, "title": TEXT, "form": {"type": "string"}, "fields": {"type": "array", "minItems": 1, "items": {"type": "string"}}, "unit": {"type": "string"}}}},
      "labs": {"type": "array", "items": {"type": "string", "pattern": r"^[a-z0-9_]+\.[a-z0-9_]+$"}}}},
    "steps": {"type": "array", "minItems": 1, "items": {"type": "object", "required": ["code", "title"], "additionalProperties": False,
      # Безопасность не зависит от типа обращения: шаги-блоки (внимание, диагноз, план, рецепты, подпись), «только просмотр» и скрининги «tracks» не принимают.
      "if": {"anyOf": [{"required": ["block"]}, {"required": ["readonly"]}, {"required": ["select"]}]}, "then": {"not": {"anyOf": [{"required": ["tracks"]}, {"required": ["repeat"]}]}}, "properties": {
        "code": {"type": "string", "pattern": r"^[a-z][a-z0-9_]*$"}, "title": TEXT,
        "forms": {"type": "array", "items": {"type": "string"}}, "select": {"type": "object", "required": ["prefix"], "additionalProperties": False, "properties": {"prefix": {"type": "string"}}},
        "readonly": {"type": "boolean"}, "mixed": {"type": "boolean"}, "period_dict": {"type": "string"}, "block": {"enum": ["dx", "plan", "rx", "sign", "attention", "advice", "education", "dynamics"]}, "kind": {"enum": ["first", "repeated"]}, "took": {"type": "boolean"}, "as_role": {"type": "string"},
        # Короткий путь: шаг показывается только при этих типах обращения (тип не определён — показывается всегда).
        "tracks": {"type": "array", "minItems": 1, "uniqueItems": True, "items": {"enum": ["acute", "chronic", "prevent"]}},
        # Хроника: ответы можно взять из прошлой подписанной карты («как в прошлый раз»); осмотр так не помечается.
        "repeat": {"type": "boolean"}}}}}}
NUM = {"type": "number", "minimum": 0}
NORM_RULE = {"type": "object", "required": ["type"], "additionalProperties": False, "properties": {
    "type": {"enum": ["per_institution", "per_population", "fixed", "per_equipped_room", "per_beds", "per_area", "per_10000", "by_doctor_rate", "round_the_clock", "manual"]},
    "n": NUM, "per": {"type": "number", "exclusiveMinimum": 0}, "with_attached": {"type": "boolean"}, "min": NUM, "max": NUM, "if_population_gt": NUM, "if_building": {"type": "boolean"},
    "equipment": {"type": "string", "minLength": 1}, "per_population": {"type": "number", "exclusiveMinimum": 0}, "profile": {"type": "string", "minLength": 1}, "more_than": NUM,
    "per_m2": {"type": "number", "exclusiveMinimum": 0}, "rate": NUM, "of": {"type": "array", "items": {"type": "string"}, "minItems": 1}, "rates": NUM},
    "allOf": [{"if": {"properties": {"type": {"const": t}}}, "then": {"required": req}} for t, req in {
        "per_institution": ["n"], "fixed": ["n"], "per_population": ["per"], "per_equipped_room": ["equipment"], "per_area": ["per_m2"],
        "per_10000": ["rate"], "by_doctor_rate": ["of"], "round_the_clock": ["rates"]}.items()]}
# Справочники с собственной схемой: содержание проверяется до публикации (ТЗ 6.2.3).
DICT_SCHEMAS = {"dict.staff.norms": {"type": "object", "required": ["code", "version", "title", "rounding", "sets"], "additionalProperties": False, "properties": {
    **HEAD,
    "rounding": {"type": "object", "minProperties": 1, "additionalProperties": {"oneOf": [
        {"type": "object", "required": ["mode", "threshold"], "additionalProperties": False, "properties": {"mode": {"const": "threshold"}, "threshold": {"type": "number", "exclusiveMinimum": 0, "maximum": 1}}},
        {"type": "object", "required": ["mode", "step"], "additionalProperties": False, "properties": {"mode": {"const": "step"}, "step": {"type": "number", "exclusiveMinimum": 0, "maximum": 1}}}]}},
    # Переопределения норм по модели учреждения (единый стандарт 2026): должность → другое правило.
    "model_overrides": {"type": "object", "additionalProperties": {"type": "object", "required": ["posts"], "additionalProperties": False, "properties": {"basis": {"type": "string"}, "posts": {"type": "object", "additionalProperties": {
        "type": "object", "additionalProperties": False, "properties": {"rule": NORM_RULE, "basis": {"type": "string"}, "note": {"type": "string"}}}}}}},
    "team": {"type": "object", "required": ["population", "tolerance"], "additionalProperties": False, "properties": {"population": {"type": "number", "exclusiveMinimum": 0}, "tolerance": NUM}},
    "sets": {"type": "object", "additionalProperties": {"type": "object", "required": ["rounding", "posts"], "additionalProperties": False, "properties": {
        "rounding": {"type": "string"}, "teams": {"type": "boolean"},
        "posts": {"type": "array", "items": {"type": "object", "required": ["post", "title", "rule"], "additionalProperties": False, "properties": {
            "post": {"type": "string", "pattern": r"^[a-z][a-z0-9_]*$"}, "title": TEXT, "role": {"type": "string"}, "rule": NORM_RULE,
            "basis": {"type": "string"}, "note": {"type": "string"}, "combined_with": {"type": "string"}}}}}}}}}}
PREFIX_KIND = {"card": "card", "scr": "form", "form": "form", "rule": "rule", "route": "route", "dict": "dict", "role": "role", "wp": "workplace", "scn": "scenario", "ntf": "notice", "doc": "document", "rep": "report"}
