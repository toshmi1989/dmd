"""Узбекская кириллица → латиница: oʻ, gʻ — с U+02BB; ъ — U+02BC; ц — ts между гласными, иначе s; е — ye в начале слова и после гласной."""
import re
M = {'а':'a','б':'b','в':'v','г':'g','д':'d','ж':'j','з':'z','и':'i','й':'y','к':'k','л':'l','м':'m','н':'n','о':'o','п':'p','р':'r','с':'s','т':'t',
     'у':'u','ф':'f','х':'x','ч':'ch','ш':'sh','щ':'shch','ы':'i','э':'e','ю':'yu','я':'ya','ё':'yo','ў':'oʻ','қ':'q','ғ':'gʻ','ҳ':'h','ь':''}
VOW = set('аеёиоуэюяўыАЕЁИОУЭЮЯЎЫ')
CYR = re.compile('[А-Яа-яЁёЎўҚқҒғҲҳ]')
def lat(s: str) -> str:
    out = []
    n = len(s)
    for i, ch in enumerate(s):
        lo = ch.lower()
        prev = s[i-1] if i else ''
        nxt = s[i+1] if i + 1 < n else ''
        if not CYR.match(ch):
            out.append(ch); continue
        start = not CYR.match(prev) if prev else True
        if lo == 'е':
            r = 'ye' if (start or prev in VOW or prev in 'ъьЪЬ') else 'e'
        elif lo == 'ц':
            r = 'ts' if (prev in VOW and nxt in VOW) else 's'
        elif lo == 'ъ':
            r = '' if nxt.lower() in ('е', 'ё', 'ю', 'я') else 'ʼ'
        else:
            r = M[lo]
        if ch != lo and r:                       # заглавная: «Ш» → «Sh», в аббревиатуре тоже («ЮИК» → «YuIK»)
            r = r[0].upper() + r[1:]
        out.append(r)
    return ''.join(out)
def has_cyr(s): return bool(CYR.search(s))
if __name__ == '__main__':
    for t in ['Кўкракда чап қўл, елка, бўйин ёки пастки жағга тарқаладиган оғриқ','Ҳансираш ёки ҳаво етишмаслиги безовта қиладими?','нитроглицерин ичилгандан','Маълумотнома / меҳнатга лаёқатсизлик варақаси','Ёндош','Цикл, инфекция, процент, объектив, эътибор','ЭКГ, ЮҚТК, ЎСОК, ЖССТ, Щёткина','таъсир суръат мўъжиза шеър','Юрак-қон томир','Ҳа|Йўқ, Билмайман','Ҳозир чекади','Оёққа']:
        print(lat(t))
