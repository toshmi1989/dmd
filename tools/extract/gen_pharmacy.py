"""Каталог аптеки (dict.pharmacy.catalog) из Прототипа (app/hnpharm.py: CAT): лекарства и расходные материалы кабинетов.

Ключи лекарств совпадают с кодами МНН справочника рецептов (dict.inn). Цены, упаковки, минимальный запас и перечень реимбурсации — РАБОЧИЕ значения Прототипа:
в его ТЗ сказано, что точный перечень реимбурсации не проверен и требует решения заказчика.
Запуск: python3 gen_pharmacy.py [путь к hnpharm.py]
"""
import ast, json, os, re, sys
from translit import lat

SRC = sys.argv[1] if len(sys.argv) > 1 else '/home/user/uzi/app/hnpharm.py'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'descriptions', 'dict', 'dict.pharmacy.catalog.json')
tree = ast.parse(open(SRC, encoding='utf-8').read())
CAT = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') == 'CAT')
SUPPLY = ('syr5', 'glov', 'alc', 'band', 'cotton', 'dez', 'strip', 'tube', 'ecgp', 'mask')
def units(pack):
    m = re.search(r'№\s*(\d+)', pack)
    return int(m.group(1)) if m else 1
items = []
for code, (name, pack, price, reimb, minimum) in CAT.items():
    items.append({'code': code, 'title': {'ru': name, 'uz': lat(name)}, 'pack': {'ru': pack, 'uz': lat(pack)}, 'pack_units': units(pack), 'price': price,
                  'reimbursed': bool(reimb), 'min_packs': minimum, 'supply': code in SUPPLY})
doc = {'code': 'dict.pharmacy.catalog', 'version': 1, 'title': {'ru': 'Каталог аптеки: лекарства и расходные материалы', 'uz': 'Dorixona katalogi: dorilar va sarf materiallari'},
       'basis': {'state': 'undetermined', 'note': 'Содержание — из Прототипа (app/hnpharm.py: CAT). Цены, упаковки, минимальный запас и перечень реимбурсации — рабочие значения; точный перечень реимбурсации заказчик ещё не подтвердил (журнал Прототипа: «не проверено и требует решения заказчика»).'},
       'items': items}
json.dump(doc, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(len(items), 'items,', sum(1 for i in items if i['reimbursed']), 'reimbursed ->', os.path.relpath(OUT))
