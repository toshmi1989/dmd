"""Свободные реплики пациента по телефону: не ответ на вопрос, а «кто это?», «повторите», «зачем?», «перезвоните», «не звоните».

Робот отвечает готовой фразой, а не сочинённой: такую фразу можно заранее записать живым голосом или подготовить нейроголосом
(сочинённый на лету текст пришлось бы синтезировать во время звонка — на процессоре это десятки секунд), и в ней нет медицинских советов.
Вопросы, на которые у робота нет готового ответа, записываются для медсестры — она перезвонит.

Распознаём правилами (ключевые слова) и, если включён ИИ, — им же (ai.interpret). Правила проверяются только когда ответ на вопрос
не понят: «ovqatdan keyin» — ответ, а не «перезвоните позже».
"""
import re

from .understand import norm

# Повторить вопрос; объяснить, кто звонит; зачем; сколько времени; перезвонить позже; больше не звонить; позвать человека; другой вопрос
INTENTS = ("repeat", "who", "why", "how_long", "later", "stop", "human", "question")
CONTINUE = ("repeat", "who", "why", "how_long", "question")      # ответили — и снова тот же вопрос
MAX_TALK = 3                     # столько реплик подряд на один вопрос — дальше как «не понял» (чтобы разговор не шёл по кругу)

WORDS = {
    "repeat": ("takror", "qaytar", "tushunmadim", "eshitmadim", "eshitilmay", "nima dedingiz", "yana bir bor", "yana bir marta", "qayta ayting",
               "повтор", "не понял", "не поняла", "не расслыш", "не слыш", "что вы сказали", "что сказали", "ещё раз", "еще раз"),
    "who": ("kimsiz", "kim bu", "siz kim", "kim gapir", "qayerdan", "qaysi poliklinika", "qaysi shifoxona", "robotmisiz", "robot",
            "кто это", "кто вы", "кто говорит", "откуда звон", "вы кто", "это робот", "вы робот"),
    "why": ("nega", "nimaga", "nima uchun", "nimaga kerak", "kim koʻradi", "kim koradi", "maxfiy",
            "зачем", "почему", "для чего", "кто увидит", "конфиденц"),
    "how_long": ("qancha vaqt", "necha minut", "nechta savol", "koʻp savol", "kop savol", "uzoq davom", "tezroq",
                 "сколько времени", "займ", "сколько вопросов", "долго", "много вопросов"),
    "later": ("keyinroq", "keyin qoʻngʻiroq", "keyin qongiroq", "hozir band", "bandman", "band man", "vaqtim yoʻq", "vaqtim yoq", "hozir mumkin emas",
              "перезвон", "позже", "сейчас занят", "сейчас занята", "неудобно", "нет времени"),
    "stop": ("qoʻngʻiroq qilmang", "qongiroq qilmang", "bezovta qilmang", "qiziqmayman", "javob bermayman", "xohlamayman",
             "не звоните", "не беспокойте", "не хочу отвечать", "не буду отвечать", "отстаньте", "не интересно"),
    "human": ("hamshira bilan", "shifokor bilan", "doktor bilan", "odam bilan", "operator", "jonli",
              "с медсестрой", "с врачом", "с человеком", "оператор", "живой"),
}
ORDER = ("stop", "later", "human", "repeat", "who", "how_long", "why")    # «не звоните, зачем это» — главное «не звоните»

REPLY = {
    "repeat": {"uz": "Albatta, takrorlayman.", "ru": "Конечно, повторю."},
    "who": {"uz": "Men oilaviy poliklinikangizning ovozli yordamchisiman. Shifokoringiz topshirigʻi bilan skrining savollarini beryapman.",
            "ru": "Я голосовой помощник вашей семейной поликлиники. Задаю вопросы скрининга по поручению вашего врача."},
    "why": {"uz": "Bu savollar kasalliklarni erta aniqlash uchun. Javoblaringizni faqat oilaviy shifokoringiz va hamshirangiz koʻradi.",
            "ru": "Эти вопросы — чтобы рано заметить болезни. Ваши ответы увидят только ваш семейный врач и медсестра."},
    "how_long": {"uz": "Savollar qisqa, bir necha daqiqa oladi.", "ru": "Вопросы короткие, это займёт несколько минут."},
    "question": {"uz": "Bu savolingizni yozib qoʻydim, hamshira sizga javob beradi.", "ru": "Я записал ваш вопрос, медсестра вам ответит."},
    "human": {"uz": "Yaxshi, hamshira sizga oʻzi qoʻngʻiroq qiladi. Salomat boʻling!", "ru": "Хорошо, медсестра сама вам перезвонит. Будьте здоровы!"},
    "continue": {"uz": "Davom etamiz.", "ru": "Продолжим."},
}


def detect(text: str) -> str | None:
    """Намерение по ключевым словам (узбекский латиницей и кириллицей, русский) или None."""
    raw = re.sub(r"[’'`ʼ‘ʻ]", "", (text or "").lower())
    lat = norm(text).replace("ʻ", "")
    hay = f" {raw} | {lat} "
    for intent in ORDER:
        if any(w.replace("ʻ", "") in hay for w in WORDS[intent]):
            return intent
    return None


def reply(intent: str, lang: str) -> str:
    return REPLY[intent][lang]


def phrases(lang: str) -> list[str]:
    """Для записи живым голосом и подготовки нейроголосом."""
    return [REPLY[k][lang] for k in REPLY]
