/* Qoʻshimcha rentgenolog bayonnomalari — buyurtmachi vositasining formatida (web/fd-tool/source.html yordamchilari: N, O, T, ON, REQ, LIM, W, SI,
   XCOND, cmpBlock, NOYES, adultMax). Manba fayl oʻzgartirilmaydi: bu fayl yigʻishda undan keyin ulanadi (tools/build-fd-tool.mjs).
   Matn: [ruscha, oʻzbekcha (lotin)]. Barcha sonlar va matnlar — ishchi variant, mutaxassis tekshiruvigacha.
   Asoslar:
   - Flyuorografiya: SSV № 175 buyrugʻi (20.06.2025) — xavf guruhlari roʻyxati, flyuorografiya rejasi, oʻzgarishda ftiziatr;
     tavsif tartibi koʻkrak qafasi rentgenogrammasi kabi (vositadagi PROTO.chest).
   - Mammografiya: ACR BI-RADS Atlas, 5-nashr (2013): koʻkrak toʻqimasi tarkibi a–d, topilmalar leksikoni, yakuniy baho 0–6, baho va tavsiya ajratilgan;
     45–64 yosh ayollar skriningi — SSV № 175.
   - Burun yon boʻshliqlari va qorin boʻshligʻi umumiy rentgenogrammasi: odatiy tavsif tartibi (pnevmatizatsiya, suyuqlik sathi;
     erkin gaz, Kloyber kosachalari, ichak qovuzloqlari kengligi «3-6-9» qoidasi), milliy shablon topilmadi. */
(function(){
  "use strict";
  var B = function(id, label, nm){ return REQ(O(id, label, [["n", ["пневматизация сохранена", "pnevmatizatsiya saqlangan"], 1],
    ["thick", ["пристеночное утолщение слизистой", "devor yonida shilliq qavat qalinlashgan"], 0, ["пристеночное утолщение слизистой " + nm[0], nm[1] + " shilliq qavati devor yonida qalinlashgan"]],
    ["lvl", ["горизонтальный уровень жидкости", "gorizontal suyuqlik sathi"], 0, ["горизонтальный уровень жидкости в " + nm[2], nm[1] + "da gorizontal suyuqlik sathi"]],
    ["tot", ["тотальное снижение пневматизации", "pnevmatizatsiya butunlay pasaygan"], 0, ["тотальное снижение пневматизации " + nm[0], nm[1] + " pnevmatizatsiyasi butunlay pasaygan"]],
    ["cyst", ["полуовальная тень (киста?)", "yarim oval soya (kista?)"], 0, ["полуовальная тень в " + nm[2] + " (киста?)", nm[1] + "da yarim oval soya (kista?)"]]])); };

  /* ── Flyuorografiya (profilaktik) ── */
  PROTO.fluoro = { name: ["Флюорография органов грудной клетки (профилактическая)", "Koʻkrak qafasi flyuorografiyasi (profilaktik)"], blocks: [
    { title: ["Условия исследования", "Tekshiruv sharoiti"], fields: [
      REQ(ON("purpose", ["Цель исследования", "Tekshiruv maqsadi"], [["prof", ["профилактическая (плановая)", "profilaktik (rejali)"]], ["risk", ["группа риска по туберкулёзу", "sil boʻyicha xavf guruhi"]], ["cont", ["контакт с больным туберкулёзом", "sil bemori bilan aloqa"]], ["dx", ["диагностическая", "diagnostik"]]])),
      REQ(SI(ON("tbrisk", ["Группа риска", "Xavf guruhi"], [["hiv", ["ВИЧ-инфекция", "OIV infeksiyasi"]], ["dm", ["сахарный диабет", "qandli diabet"]], ["imm", ["иммуносупрессивная терапия", "immunosupressiv davolash"]], ["prev", ["перенесённый туберкулёз", "oʻtkazilgan sil"]], ["soc", ["социальный риск", "ijtimoiy xavf"]], ["oth", ["другое", "boshqa"]]]), { id: "purpose", v: ["risk", "cont"] })),
      N("dose", ["Эффективная доза", "Samarali doza"], "мЗв", null, [0, 5], true),
      REQ(LIM(O("vis", ["Техническое качество снимка", "Rasmning texnik sifati"], [["ok", ["удовлетворительное", "qoniqarli"], 1], ["part", ["ограниченное", "cheklangan"], 0, ["техническое качество снимка ограничено", "rasmning texnik sifati cheklangan"]]]))),
      REQ(W(T("vis_t", ["Что ограничивает оценку", "Baholashni nima cheklaydi"], { id: "vis", v: "part" })))
    ] },
    { title: ["Лёгкие", "Oʻpkalar"], fields: [
      REQ(O("opac", ["Очаговые и инфильтративные изменения", "Oʻchoqli va infiltrativ oʻzgarishlar"], [["no", ["не выявлены", "aniqlanmadi"], 1],
        ["foc", ["очаговые тени", "oʻchoqli soyalar"], 0, ["очаговые тени в лёгких", "oʻpkada oʻchoqli soyalar"]],
        ["inf", ["инфильтрация", "infiltratsiya"], 0, ["инфильтративные изменения в лёгком", "oʻpkada infiltrativ oʻzgarishlar"]],
        ["cav", ["полость распада", "parchalanish boʻshligʻi"], 0, ["полостное образование в лёгком", "oʻpkada boʻshliqli hosila"]],
        ["diss", ["диссеминация", "disseminatsiya"], 0, ["диссеминированные изменения в лёгких", "oʻpkada disseminatsiyalangan oʻzgarishlar"]],
        ["mass", ["округлое образование", "yumaloq hosila"], 0, ["округлое образование в лёгком", "oʻpkada yumaloq hosila"]]])),
      REQ(ON("opac_side", ["Сторона", "Tomoni"], [["r", ["справа", "oʻngda"]], ["l", ["слева", "chapda"]], ["b", ["с обеих сторон", "ikki tomonlama"]]], { id: "opac", v: ["foc", "inf", "cav", "diss", "mass"] })),
      REQ(ON("opac_zone", ["Лёгочное поле", "Oʻpka maydoni"], [["up", ["верхнее", "yuqori"]], ["mid", ["среднее", "oʻrta"]], ["low", ["нижнее", "pastki"]], ["multi", ["несколько полей", "bir nechta maydon"]], ["all", ["на всём протяжении", "butun uzunligi boʻylab"]]], { id: "opac", v: ["foc", "inf", "cav", "diss", "mass"] })),
      W(T("opac_t", ["Сегмент, размер, контуры (для заключения)", "Segment, oʻlchami, konturlari (xulosaga qoʻshiladi)"], { id: "opac", v: ["foc", "inf", "cav", "diss", "mass"] })),
      REQ(O("resid", ["Остаточные изменения (кальцинаты, фиброз)", "Qoldiq oʻzgarishlar (kalsinatlar, fibroz)"], [["no", ["нет", "yoʻq"], 1], ["yes", ["есть", "bor"], 0, ["остаточные изменения (кальцинаты, фиброз)", "qoldiq oʻzgarishlar (kalsinatlar, fibroz)"]]])),
      REQ(O("pat", ["Лёгочный рисунок", "Oʻpka rasmi"], [["n", ["не изменён", "oʻzgarmagan"], 1], ["inc", ["усилен", "kuchaygan"], 0, ["усиление лёгочного рисунка", "oʻpka rasmi kuchaygan"]], ["def", ["деформирован", "deformatsiyalangan"], 0, ["деформация лёгочного рисунка", "oʻpka rasmi deformatsiyasi"]]])),
      REQ(O("roots", ["Корни лёгких", "Oʻpka ildizlari"], [["n", ["структурны", "tuzilmali"], 1], ["ab", ["расширены, малоструктурны", "kengaygan, kam tuzilmali"], 0, ["расширение корней лёгких", "oʻpka ildizlari kengaygan"]], ["calc", ["кальцинаты в корнях", "ildizlarda kalsinatlar"], 0, ["кальцинаты в корнях лёгких", "oʻpka ildizlarida kalsinatlar"]]]))
    ] },
    { title: ["Плевра, диафрагма, сердце", "Plevra, diafragma, yurak"], fields: [
      REQ(O("sin", ["Плевральные синусы", "Plevra sinuslari"], [["n", ["свободны", "erkin"], 1], ["eff", ["жидкость", "suyuqlik"], 0, ["плевральный выпот", "plevrada suyuqlik"]], ["adh", ["облитерированы", "obliteratsiyalangan"], 0, ["облитерация плевральных синусов", "plevra sinuslari obliteratsiyasi"]]])),
      REQ(O("dia", ["Купола диафрагмы", "Diafragma gumbazlari"], [["n", ["обычные", "odatiy"], 1], ["ab", ["изменены (высокое стояние, деформация)", "oʻzgargan (yuqori joylashgan, deformatsiya)"], 0, ["изменение куполов диафрагмы", "diafragma gumbazlari oʻzgargan"]]])),
      REQ(O("heart", ["Сердце и аорта", "Yurak va aorta"], [["n", ["без особенностей", "xususiyatsiz"], 1], ["big", ["тень сердца расширена", "yurak soyasi kengaygan"], 0, ["расширение тени сердца", "yurak soyasi kengaygan"]], ["ao", ["аорта уплотнена, развёрнута", "aorta zichlashgan, yoyilgan"], 0, ["уплотнение и развёрнутость аорты", "aorta zichlashgan va yoyilgan"]]]))
    ] },
    { title: ["Флюорографическое заключение", "Flyuorografik xulosa"], fields: [
      REQ(O("res", ["Результат", "Natija"], [["n", ["без патологических изменений", "patologik oʻzgarishsiz"], 1],
        ["resid", ["остаточные изменения, дообследование не требуется", "qoldiq oʻzgarishlar, qoʻshimcha tekshiruv shart emas"], 0, ["остаточные изменения, дообследование не требуется", "qoldiq oʻzgarishlar, qoʻshimcha tekshiruv shart emas"]],
        ["dx", ["требуется дообследование", "qoʻshimcha tekshiruv kerak"], 0, ["выявлены изменения, требующие дообследования", "qoʻshimcha tekshiruv talab qiladigan oʻzgarishlar aniqlandi"]]]))
    ] },
    cmpBlock()
  ],
    /* Xulosa rentgenolog yozganidek: joylashuvi bilan topilma → qoldiq oʻzgarishlar → plevra, yurak → yakuniy jumla.
       «Oʻpkalar: oʻpkada …» kabi takror va «belgilar:» roʻyxati oʻrniga — toʻliq gaplar. Qaytaradi: [ruscha qatorlar, oʻzbekcha qatorlar]. */
    concl: function(v){
      var ru = [], uz = [], act = ["foc", "inf", "cav", "diss", "mass"].indexOf(v.opac) >= 0;
      var add = function(r, u){ ru.push(r); uz.push(u); };
      if (act) {
        var F = { foc: ["очаговые тени", "oʻchoqli soyalar"], inf: ["инфильтративные изменения", "infiltrativ oʻzgarishlar"],
          cav: ["полостное образование (полость распада)", "boʻshliqli hosila (parchalanish boʻshligʻi)"],
          diss: ["диссеминированные очаговые изменения", "disseminatsiyalangan oʻchoqli oʻzgarishlar"], mass: ["округлое образование", "yumaloq hosila"] }[v.opac];
        var sideR = { r: "правого лёгкого", l: "левого лёгкого", b: "обоих лёгких" }[v.opac_side] || "лёгких";
        var sideU = { r: "Oʻng oʻpkaning", l: "Chap oʻpkaning", b: "Ikkala oʻpkaning" }[v.opac_side] || "Oʻpkaning";
        var zR = { up: "В верхнем поле ", mid: "В среднем поле ", low: "В нижнем поле ", multi: "В нескольких полях ", all: "На всём протяжении " }[v.opac_zone] || "В ";
        var zU = { up: " yuqori maydonida", mid: " oʻrta maydonida", low: " pastki maydonida", multi: " bir nechta maydonida", all: " butun uzunligi boʻylab" }[v.opac_zone] || "da";
        var det = v.opac_t ? " (" + String(v.opac_t).trim().replace(/[.;,]+$/, "") + ")" : "";
        add(zR + sideR + (v.opac === "cav" || v.opac === "mass" ? " определяется " : " определяются ") + F[0] + det + ".", sideU + zU + " " + F[1] + " aniqlanadi" + det + ".");
      }
      var other = v.resid === "yes" || ["pat", "roots", "sin", "dia", "heart"].some(function(k){ return v[k] && v[k] !== "n"; });
      if (!act && v.opac === "no" && other) add("Очаговых и инфильтративных изменений в лёгких не выявлено.", "Oʻpkada oʻchoqli va infiltrativ oʻzgarishlar aniqlanmadi.");
      var rr = [], ru2 = [];
      if (v.resid === "yes") { rr.push("кальцинаты и фиброзные изменения в лёгких"); ru2.push("oʻpkada kalsinatlar va fibroz oʻzgarishlar"); }
      if (v.roots === "calc") { rr.push("кальцинаты в корнях лёгких"); ru2.push("oʻpka ildizlarida kalsinatlar"); }
      if (rr.length) add("Остаточные изменения после перенесённого процесса: " + rr.join(", ") + ".", "Oʻtkazilgan jarayondan qoldiq oʻzgarishlar: " + ru2.join(", ") + ".");
      if (v.pat === "inc") add("Лёгочный рисунок усилен.", "Oʻpka rasmi kuchaygan.");
      if (v.pat === "def") add("Лёгочный рисунок деформирован.", "Oʻpka rasmi deformatsiyalangan.");
      if (v.roots === "ab") add("Корни лёгких расширены, малоструктурны.", "Oʻpka ildizlari kengaygan, kam tuzilmali.");
      if (v.sin === "eff") add("Жидкость в плевральной полости.", "Plevra boʻshligʻida suyuqlik.");
      if (v.sin === "adh") add("Плевральные синусы облитерированы (плевральные сращения).", "Plevra sinuslari obliteratsiyalangan (plevra bitishmalari).");
      if (v.dia === "ab") add("Купола диафрагмы изменены.", "Diafragma gumbazlari oʻzgargan.");
      if (v.heart === "big") add("Тень сердца расширена.", "Yurak soyasi kengaygan.");
      if (v.heart === "ao") add("Аорта уплотнена, развёрнута.", "Aorta zichlashgan va yoyilgan.");
      if (!ru.length) add("Патологических изменений органов грудной клетки не выявлено.", "Koʻkrak qafasi aʼzolarida patologik oʻzgarishlar aniqlanmadi.");
      if (v.res === "resid") add("Заключение: остаточные изменения без признаков активного процесса; дообследование не требуется.", "Xulosa: faol jarayon belgilarisiz qoldiq oʻzgarishlar; qoʻshimcha tekshiruv talab qilinmaydi.");
      if (v.res === "dx") {
        var why = v.opac === "cav" || v.opac === "diss" ? ["подозрение на активный туберкулёз", "faol sil jarayoniga shubha"]
          : v.opac === "mass" ? ["необходимо исключить новообразование", "oʻsmani istisno qilish kerak"]
          : act ? ["дифференциальная диагностика туберкулёза и пневмонии", "sil va pnevmoniya bilan qiyosiy tashxis"] : null;
        add("Заключение: выявлены изменения, требующие дообследования" + (why ? " (" + why[0] + ")" : "") + ".",
            "Xulosa: qoʻshimcha tekshiruv talab qiladigan oʻzgarishlar aniqlandi" + (why ? " (" + why[1] + ")" : "") + ".");
      }
      return [ru, uz];
    },
    recs: function(v){ var r = []; var act = ["foc", "inf", "cav", "diss", "mass"].indexOf(v.opac) >= 0;
      if (v.res === "dx" || act) r.push(["Рентгенография органов грудной клетки в двух проекциях и консультация фтизиатра в течение 3 дней (приказ МЗ № 175).", "Koʻkrak qafasi rentgenografiyasi ikki proyeksiyada va 3 kun ichida ftiziatr maslahati (SSV № 175 buyrugʻi)."]);
      if (v.opac === "cav" || v.opac === "diss") r.push(["Подозрение на активный туберкулёз: срочно сообщить лечащему врачу и фтизиатру, противоэпидемические меры.", "Faol sil gumoni: davolovchi shifokor va ftiziatrga shoshilinch xabar, epidemiyaga qarshi choralar."]);
      if (v.sin === "eff") r.push(["Плевральный выпот: рентгенография в двух проекциях, УЗИ плевральных полостей.", "Plevrada suyuqlik: ikki proyeksiyada rentgenografiya, plevra boʻshliqlari UTT."]);
      return r; },
    conf: function(v){ var r = []; var any = ["opac", "pat", "roots", "sin", "dia", "heart"].some(function(k){ return v[k] && v[k] !== "n" && v[k] !== "no"; });
      if (v.res === "n" && any) r.push(["Отмечены изменения, а результат «без патологии» — проверьте заключение", "Oʻzgarishlar belgilangan, natija esa «patologiyasiz» — xulosani tekshiring"]);
      if (v.res === "n" && v.resid === "yes") r.push(["Есть остаточные изменения, а результат «без патологии»", "Qoldiq oʻzgarishlar bor, natija esa «patologiyasiz»"]);
      if (v.res === "dx" && !any && v.resid !== "yes") r.push(["Требуется дообследование, но изменения не описаны", "Qoʻshimcha tekshiruv kerak, lekin oʻzgarishlar tavsiflanmagan"]);
      return r; }
  };

  /* ── Mammografiya (ACR BI-RADS, 5-nashr) ── */
  var SIDE = function(p, nm){ return [
    REQ(O(p + "mass", ["Образование", "Hosila"], NOYES(["образование", "hosila"]))),
    REQ(W(T(p + "mass_t", ["Квадрант / часы, глубина, размер, форма, край, плотность", "Kvadrant / soat, chuqurlik, oʻlchami, shakli, cheti, zichligi"], { id: p + "mass", v: "yes" }))),
    REQ(O(p + "calc", ["Кальцинаты", "Kalsinatlar"], [["no", ["нет", "yoʻq"], 1], ["ben", ["типично доброкачественные", "odatiy xavfsiz"], 0, ["доброкачественные кальцинаты", "xavfsiz kalsinatlar"]],
      ["susp", ["подозрительной морфологии (аморфные, мелкие плеоморфные, линейные)", "shubhali morfologiyali (amorf, mayda pleomorf, chiziqli)"], 0, ["кальцинаты подозрительной морфологии", "shubhali morfologiyali kalsinatlar"]]])),
    REQ(W(T(p + "calc_t", ["Распределение и локализация кальцинатов", "Kalsinatlarning taqsimoti va joylashuvi"], { id: p + "calc", v: "susp" }))),
    REQ(O(p + "dist", ["Нарушение архитектоники", "Arxitektonika buzilishi"], NOYES(["нарушение архитектоники", "arxitektonika buzilishi"]))),
    REQ(O(p + "asym", ["Асимметрия", "Asimmetriya"], [["no", ["нет", "yoʻq"], 1], ["a", ["асимметрия", "asimmetriya"], 0, ["асимметрия", "asimmetriya"]], ["foc", ["фокальная", "fokal"], 0, ["фокальная асимметрия", "fokal asimmetriya"]], ["dev", ["развивающаяся", "rivojlanayotgan"], 0, ["развивающаяся асимметрия", "rivojlanayotgan asimmetriya"]]])),
    REQ(O(p + "skin", ["Кожа, сосок", "Teri, soʻrgʻich"], [["n", ["без особенностей", "xususiyatsiz"], 1], ["ab", ["утолщение кожи, втяжение соска", "teri qalinlashgan, soʻrgʻich ichkariga tortilgan"], 0, ["утолщение кожи / втяжение соска", "teri qalinlashuvi / soʻrgʻich tortilishi"]]])),
    REQ(O(p + "ax", ["Подмышечные лимфоузлы", "Qoʻltiq osti limfa tugunlari"], [["n", ["не изменены", "oʻzgarmagan"], 1], ["ab", ["увеличены, без жировых ворот", "kattalashgan, yogʻ darvozasisiz"], 0, ["изменённые подмышечные лимфоузлы", "qoʻltiq osti limfa tugunlari oʻzgargan"]]]))
  ]; };
  PROTO.mammo = { name: ["Маммография (ACR BI-RADS)", "Mammografiya (ACR BI-RADS)"], blocks: [
    { title: ["Условия исследования", "Tekshiruv sharoiti"], fields: [
      REQ(ON("purpose", ["Цель исследования", "Tekshiruv maqsadi"], [["scr", ["скрининг (45–64 лет, приказ № 175)", "skrining (45–64 yosh, № 175 buyruq)"]], ["dx", ["диагностическая (жалобы, находка)", "diagnostik (shikoyat, topilma)"]], ["fu", ["контроль", "nazorat"]]])),
      REQ(ON("proj", ["Проекции", "Proyeksiyalar"], [["std", ["CC и MLO обеих желёз", "ikkala bez CC va MLO"]], ["add", ["стандартные и дополнительные (прицельные, увеличение)", "standart va qoʻshimcha (nishonli, kattalashtirish)"]], ["one", ["одной железы", "bitta bez"]]])),
      N("dose", ["Эффективная доза", "Samarali doza"], "мЗв", null, [0, 5], true),
      REQ(LIM(O("vis", ["Техническое качество", "Texnik sifati"], [["ok", ["удовлетворительное", "qoniqarli"], 1], ["part", ["ограниченное (укладка, компрессия)", "cheklangan (joylashtirish, kompressiya)"], 0, ["техническое качество ограничено", "texnik sifati cheklangan"]]]))),
      REQ(W(T("vis_t", ["Что ограничивает оценку", "Baholashni nima cheklaydi"], { id: "vis", v: "part" }))),
      REQ(ON("comp", ["Тип строения ткани (ACR)", "Toʻqima tarkibi turi (ACR)"], [["a", ["a — почти полностью жировая", "a — deyarli butunlay yogʻli"]], ["b", ["b — рассеянные участки фиброгландулярной плотности", "b — tarqoq fibroglandulyar zichlik"]], ["c", ["c — неоднородно плотная (может скрывать образования)", "c — notekis zich (hosilalarni yashirishi mumkin)"]], ["d", ["d — крайне плотная (чувствительность снижена)", "d — oʻta zich (sezuvchanlik pasaygan)"]]]))
    ] },
    { title: ["Правая молочная железа", "Oʻng sut bezi"], fields: SIDE("r_", ["в правой молочной железе", "Oʻng sut bezida"]) },
    { title: ["Левая молочная железа", "Chap sut bezi"], fields: SIDE("l_", ["в левой молочной железе", "Chap sut bezida"]) },
    { title: ["Итоговая оценка BI-RADS", "BI-RADS yakuniy bahosi"], fields: [
      REQ(O("birads", ["Категория BI-RADS", "BI-RADS toifasi"], [
        ["0", ["0 — неполная оценка, нужна дополнительная визуализация", "0 — toʻliq emas, qoʻshimcha tasvirlash kerak"], 0, ["оценка неполная, требуется дополнительная визуализация", "baho toʻliq emas, qoʻshimcha tasvirlash kerak"]],
        ["1", ["1 — норма", "1 — meʼyor"], 1],
        ["2", ["2 — доброкачественные изменения", "2 — xavfsiz oʻzgarishlar"], 0, ["доброкачественные изменения", "xavfsiz oʻzgarishlar"]],
        ["3", ["3 — вероятно доброкачественные", "3 — ehtimol xavfsiz"], 0, ["вероятно доброкачественные изменения", "ehtimol xavfsiz oʻzgarishlar"]],
        ["4", ["4 — подозрение на злокачественность", "4 — xavfli oʻsma gumoni"], 0, ["изменения, подозрительные на злокачественные", "xavfli oʻsmaga shubhali oʻzgarishlar"]],
        ["5", ["5 — высокая вероятность злокачественности", "5 — xavfli oʻsma ehtimoli yuqori"], 0, ["высокая вероятность злокачественности", "xavfli oʻsma ehtimoli yuqori"]],
        ["6", ["6 — подтверждённая злокачественность", "6 — tasdiqlangan xavfli oʻsma"], 0, ["верифицированный рак молочной железы", "tasdiqlangan sut bezi saratoni"]]]))
    ] },
    cmpBlock()
  ],
    lead: function(v){ var a = []; if (v.comp) a.push(t(["Тип строения ткани по ACR: ", "ACR boʻyicha toʻqima tarkibi: "]) + v.comp); if (v.birads) a.push("BI-RADS " + v.birads); return a.length ? a.join(". ") + "." : ""; },
    recs: function(v){ var r = [];
      if (v.birads === "0") r.push(["Дополнительная визуализация: прицельные снимки и/или УЗИ молочных желёз, сравнение с прежними маммограммами.", "Qoʻshimcha tasvirlash: nishonli rasmlar va/yoki sut bezlari UTT, oldingi mammogrammalar bilan solishtirish."]);
      if (v.birads === "1" || v.birads === "2") r.push(["Плановый скрининг по графику (приказ МЗ № 175).", "Jadval boʻyicha rejali skrining (SSV № 175 buyrugʻi)."]);
      if (v.birads === "3") r.push(["Контрольная маммография через 6 месяцев.", "6 oydan keyin nazorat mammografiyasi."]);
      if (v.birads === "4" || v.birads === "5") r.push(["Консультация маммолога / онколога, биопсия под визуальным контролем.", "Mammolog / onkolog maslahati, tasvir nazorati ostida biopsiya."]);
      if (v.birads === "6") r.push(["Лечение у онколога по утверждённому плану.", "Onkolog tasdiqlangan reja boʻyicha davolaydi."]);
      if (v.comp === "c" || v.comp === "d") r.push(["Плотная ткань снижает чувствительность маммографии: по решению врача — УЗИ молочных желёз.", "Zich toʻqima mammografiya sezuvchanligini pasaytiradi: shifokor qaroriga koʻra — sut bezlari UTT."]);
      return r; },
    conf: function(v){ var r = [], f = ["r_", "l_"].some(function(p){ return v[p + "mass"] === "yes" || (v[p + "calc"] && v[p + "calc"] !== "no") || v[p + "dist"] === "yes" || (v[p + "asym"] && v[p + "asym"] !== "no") || v[p + "skin"] === "ab" || v[p + "ax"] === "ab"; });
      var susp = ["r_", "l_"].some(function(p){ return v[p + "calc"] === "susp" || v[p + "dist"] === "yes"; });
      if (v.birads === "1" && f) r.push(["BI-RADS 1 (норма), но отмечены находки — проверьте категорию", "BI-RADS 1 (meʼyor), lekin topilmalar belgilangan — toifani tekshiring"]);
      if ((v.birads === "4" || v.birads === "5") && !f) r.push(["BI-RADS 4–5 без описанных находок", "Tavsiflangan topilmasiz BI-RADS 4–5"]);
      if (susp && (v.birads === "1" || v.birads === "2")) r.push(["Подозрительные кальцинаты / нарушение архитектоники при категории 1–2", "1–2 toifada shubhali kalsinatlar / arxitektonika buzilishi"]);
      return r; }
  };

  /* ── Burun yon boʻshliqlari ── */
  PROTO.sinus = { name: ["Рентгенография придаточных пазух носа", "Burun yon boʻshliqlari rentgenografiyasi"], blocks: [
    { title: ["Условия исследования", "Tekshiruv sharoiti"], fields: XCOND([["w", ["носоподбородочная (по Уотерсу)", "burun-iyak (Uoters boʻyicha)"]], ["wf", ["носоподбородочная и носолобная", "burun-iyak va burun-peshona"]], ["oth", ["другая", "boshqa"]]]) },
    { title: ["Верхнечелюстные пазухи", "Yuqori jagʻ boʻshliqlari"], fields: [
      B("mx_r", ["Правая", "Oʻng"], ["правой верхнечелюстной пазухи", "oʻng yuqori jagʻ boʻshligʻi", "правой верхнечелюстной пазухе"]),
      SI(N("mx_r_mm", ["Правая: толщина слизистой", "Oʻng: shilliq qavat qalinligi"], "мм", null, [1, 40]), { id: "mx_r", v: "thick" }),
      B("mx_l", ["Левая", "Chap"], ["левой верхнечелюстной пазухи", "chap yuqori jagʻ boʻshligʻi", "левой верхнечелюстной пазухе"]),
      SI(N("mx_l_mm", ["Левая: толщина слизистой", "Chap: shilliq qavat qalinligi"], "мм", null, [1, 40]), { id: "mx_l", v: "thick" })
    ] },
    { title: ["Лобные, решётчатые, клиновидная пазухи", "Peshona, gʻalvirsimon, ponasimon boʻshliqlar"], fields: [
      B("fr_r", ["Лобная правая", "Oʻng peshona"], ["правой лобной пазухи", "oʻng peshona boʻshligʻi", "правой лобной пазухе"]),
      B("fr_l", ["Лобная левая", "Chap peshona"], ["левой лобной пазухи", "chap peshona boʻshligʻi", "левой лобной пазухе"]),
      REQ(O("eth", ["Клетки решётчатого лабиринта", "Gʻalvirsimon labirint hujayralari"], [["n", ["пневматизация сохранена", "pnevmatizatsiya saqlangan"], 1], ["lo", ["пневматизация снижена", "pnevmatizatsiya pasaygan"], 0, ["снижение пневматизации клеток решётчатого лабиринта", "gʻalvirsimon labirint hujayralari pnevmatizatsiyasi pasaygan"]]])),
      REQ(O("sph", ["Клиновидная пазуха", "Ponasimon boʻshliq"], [["n", ["пневматизация сохранена", "pnevmatizatsiya saqlangan"], 1], ["lo", ["пневматизация снижена", "pnevmatizatsiya pasaygan"], 0, ["снижение пневматизации клиновидной пазухи", "ponasimon boʻshliq pnevmatizatsiyasi pasaygan"]], ["na", ["в проекции не оценивается", "bu proyeksiyada baholanmaydi"], 1]]))
    ] },
    { title: ["Перегородка и кости", "Toʻsiq va suyaklar"], fields: [
      REQ(O("sept", ["Носовая перегородка", "Burun toʻsigʻi"], [["n", ["по средней линии", "oʻrta chiziqda"], 1], ["dev", ["искривлена", "qiyshaygan"], 0, ["искривление носовой перегородки", "burun toʻsigʻi qiyshaygan"]]])),
      REQ(O("bone", ["Костные стенки пазух", "Boʻshliqlarning suyak devorlari"], [["n", ["целы", "butun"], 1], ["fx", ["перелом", "sinish"], 0, ["перелом стенки пазухи", "boʻshliq devori sinishi"]], ["des", ["деструкция", "destruksiya"], 0, ["деструкция костной стенки пазухи", "boʻshliq suyak devori destruksiyasi"]]]))
    ] },
    cmpBlock()
  ],
    recs: function(v){ var r = [], ks = ["mx_r", "mx_l", "fr_r", "fr_l"];
      if (ks.some(function(k){ return v[k] === "lvl" || v[k] === "tot"; })) r.push(["Признаки острого синусита: консультация оториноларинголога.", "Oʻtkir sinusit belgilari: otorinolaringolog maslahati."]);
      if (ks.some(function(k){ return v[k] === "cyst"; })) r.push(["Полуовальная тень: плановая консультация оториноларинголога, при необходимости КТ.", "Yarim oval soya: rejali otorinolaringolog maslahati, kerak boʻlsa KT."]);
      if (v.bone === "des") r.push(["Деструкция стенки: срочная КТ и консультация оториноларинголога (исключить опухоль).", "Devor destruksiyasi: shoshilinch KT va otorinolaringolog maslahati (oʻsmani istisno qilish)."]);
      if (v.bone === "fx") r.push(["Перелом стенки пазухи: консультация челюстно-лицевого хирурга / оториноларинголога.", "Boʻshliq devori sinishi: yuz-jagʻ jarrohi / otorinolaringolog maslahati."]);
      return r; },
    conf: function(v){ var r = []; ["mx_r", "mx_l"].forEach(function(k){ if (v[k] === "thick" && v[k + "_mm"] > 0 && v[k + "_mm"] < 3) r.push(["Утолщение слизистой отмечено, но толщина менее 3 мм", "Shilliq qavat qalinlashgan deb belgilangan, lekin qalinligi 3 mm dan kam"]); }); return r; }
  };

  /* ── Qorin boʻshligʻi umumiy rentgenogrammasi ── */
  PROTO.abdx = { name: ["Обзорная рентгенография брюшной полости", "Qorin boʻshligʻining umumiy rentgenografiyasi"], blocks: [
    { title: ["Условия исследования", "Tekshiruv sharoiti"], fields: XCOND([["st", ["стоя, прямая", "tik turib, toʻgʻri"]], ["lat", ["латеропозиция (лёжа на левом боку)", "lateropozitsiya (chap yonboshda yotib)"]], ["sup", ["лёжа на спине", "chalqancha yotib"]]]) },
    { title: ["Свободный газ, жидкость, кишечник", "Erkin gaz, suyuqlik, ichak"], fields: [
      REQ(O("fgas", ["Свободный газ в брюшной полости", "Qorin boʻshligʻida erkin gaz"], [["no", ["не выявлен", "aniqlanmadi"], 1], ["yes", ["есть (под диафрагмой / в латеропозиции)", "bor (diafragma ostida / lateropozitsiyada)"], 0, ["свободный газ в брюшной полости", "qorin boʻshligʻida erkin gaz"]], ["na", ["оценить нельзя (снимок лёжа)", "baholab boʻlmaydi (yotgan holatda rasm)"], 0, ["свободный газ оценить нельзя (снимок лёжа)", "erkin gazni baholab boʻlmaydi (yotgan holatda rasm)"]]])),
      REQ(O("lvl", ["Горизонтальные уровни жидкости (чаши Клойбера)", "Gorizontal suyuqlik sathlari (Kloyber kosachalari)"], [["no", ["нет", "yoʻq"], 1], ["sb", ["в тонкой кишке", "ingichka ichakda"], 0, ["горизонтальные уровни жидкости в тонкой кишке (чаши Клойбера)", "ingichka ichakda gorizontal suyuqlik sathlari (Kloyber kosachalari)"]], ["lb", ["в толстой кишке", "yoʻgʻon ichakda"], 0, ["горизонтальные уровни жидкости в толстой кишке", "yoʻgʻon ichakda gorizontal suyuqlik sathlari"]]])),
      REQ(O("gasd", ["Распределение газа в кишечнике", "Ichakda gaz taqsimoti"], [["n", ["обычное", "odatiy"], 1], ["ab", ["неравномерное, вздутие петель", "notekis, qovuzloqlar shishgan"], 0, ["неравномерное распределение газа, вздутие петель кишечника", "ichakda gaz notekis taqsimlangan, qovuzloqlar shishgan"]], ["none", ["газа в толстой кишке нет", "yoʻgʻon ichakda gaz yoʻq"], 0, ["отсутствие газа в толстой кишке", "yoʻgʻon ichakda gaz yoʻq"]]])),
      N("sb_d", ["Тонкая кишка: наибольший диаметр петли", "Ingichka ichak: qovuzloqning eng katta diametri"], "мм", adultMax(30), [5, 100]),
      N("co_d", ["Толстая кишка: наибольший диаметр", "Yoʻgʻon ichak: eng katta diametri"], "мм", adultMax(60), [10, 200]),
      N("ce_d", ["Слепая кишка: диаметр", "Koʻr ichak: diametri"], "мм", adultMax(90), [10, 200])
    ] },
    { title: ["Тени, конкременты, инородные тела", "Soyalar, toshlar, yot jismlar"], fields: [
      REQ(O("calc", ["Рентгеноконтрастные конкременты", "Rentgenokontrast toshlar"], [["no", ["нет", "yoʻq"], 1], ["kid", ["в проекции почек / мочеточников", "buyrak / siydik yoʻli proyeksiyasida"], 0, ["тени конкрементов в проекции почек (мочеточников)", "buyrak (siydik yoʻli) proyeksiyasida tosh soyalari"]], ["gb", ["в проекции желчного пузыря", "oʻt pufagi proyeksiyasida"], 0, ["тени конкрементов в проекции желчного пузыря", "oʻt pufagi proyeksiyasida tosh soyalari"]], ["oth", ["другие обызвествления", "boshqa ohaklanishlar"], 0, ["обызвествления в брюшной полости", "qorin boʻshligʻida ohaklanishlar"]]])),
      REQ(W(T("calc_t", ["Сторона, размер, уровень", "Tomoni, oʻlchami, sathi"], { id: "calc", v: ["kid", "gb", "oth"] }))),
      REQ(O("fb", ["Инородные тела", "Yot jismlar"], NOYES(["рентгеноконтрастное инородное тело", "rentgenokontrast yot jism"]))),
      REQ(W(T("fb_t", ["Что и где", "Nima va qayerda"], { id: "fb", v: "yes" }))),
      REQ(O("bone", ["Кости (позвоночник, таз)", "Suyaklar (umurtqa, chanoq)"], [["n", ["без видимых изменений", "koʻrinadigan oʻzgarishsiz"], 1], ["ab", ["изменения", "oʻzgarishlar"], 0, ["изменения костей в зоне исследования", "tekshiruv sohasidagi suyaklarda oʻzgarishlar"]]]))
    ] },
    cmpBlock()
  ],
    findings: function(v, c){ var a = []; if (!isAdult(c)) return a;
      if (v.sb_d > 30) a.push(["расширение петель тонкой кишки более 30 мм", "ingichka ichak qovuzloqlari 30 mm dan ortiq kengaygan"]);
      if (v.co_d > 60 || v.ce_d > 90) a.push(["расширение толстой кишки (правило 3-6-9)", "yoʻgʻon ichak kengaygan («3-6-9» qoidasi)"]);
      return a; },
    recs: function(v){ var r = [];
      if (v.fgas === "yes") r.push(["Свободный газ — признак перфорации полого органа: немедленно сообщить лечащему врачу, срочная консультация хирурга.", "Erkin gaz — kovak aʼzo teshilishi belgisi: davolovchi shifokorga darhol xabar, jarrohning shoshilinch maslahati."]);
      if (v.lvl && v.lvl !== "no" || v.gasd === "none" || v.sb_d > 30) r.push(["Признаки кишечной непроходимости: срочная консультация хирурга.", "Ichak tutilishi belgilari: jarrohning shoshilinch maslahati."]);
      if (v.fgas === "na") r.push(["Для оценки свободного газа — снимок стоя или в латеропозиции.", "Erkin gazni baholash uchun — tik turib yoki lateropozitsiyada rasm."]);
      if (v.calc === "kid") r.push(["Конкременты в проекции мочевых путей: УЗИ почек, консультация уролога.", "Siydik yoʻllari proyeksiyasida toshlar: buyrak UTT, urolog maslahati."]);
      return r; },
    conf: function(v){ var r = [];
      if ((v.fgas === "yes" || (v.lvl && v.lvl !== "no")) && v.urgent !== "yes") r.push(["Срочная находка (свободный газ / уровни жидкости): отметьте сообщение лечащему врачу", "Shoshilinch topilma (erkin gaz / suyuqlik sathlari): davolovchi shifokorga xabarni belgilang"]);
      if (v.proj === "sup" && v.fgas === "no") r.push(["На снимке лёжа свободный газ надёжно не исключается", "Yotgan holatdagi rasmda erkin gaz ishonchli istisno qilinmaydi"]);
      return r; }
  };

  ["fluoro", "mammo", "sinus", "abdx"].forEach(function(k){ if (ORDER.indexOf(k) < 0) ORDER.push(k); if (MODS.xray.order.indexOf(k) < 0) MODS.xray.order.push(k); });

  /* Bayonnomada oʻz xulosa yigʻuvchisi (concl) boʻlsa, «… belgilar:» roʻyxati oʻrniga u yozadi; qolgan qatorlar
     (toʻliq emasligi, cheklovlar, dinamika, shoshilinch xabar) vositaniki kabi saqlanadi. */
  var ac0 = autoConcl;
  autoConcl = function(m){
    var P = PROTO[S.proto];
    if (!P || typeof P.concl !== "function" || !m.secs.length) return ac0(m);
    var b = P.concl(m.v, m), L = [];
    if (m.missing || m.bad) L.push(t(["Протокол заполнен не полностью: заключение предварительное.", "Bayonnoma toʻliq toʻldirilmagan: xulosa dastlabki."]));
    if (m.lims.length) L.push(t(["Ограничения: ", "Cheklovlar: "]) + m.lims.join("; ") + (m.v.vis_t ? " (" + m.v.vis_t + ")" : "") + ".");
    L.push((S.lang === "ru" ? b[0] : b[1]).join("\n"));
    if (m.outs.length) L.push(t(["Показатели вне референсных значений:", "Referens qiymatlardan tashqari koʻrsatkichlar:"]) + "\n" + m.outs.map(function(a){ return "– " + a; }).join("\n"));
    if (m.v.prior) L.push(t(["Динамика: ", "Dinamika: "]) + m.v.prior);
    if (m.v.urgent === "yes") L.push(t(["О срочной находке сообщено: ", "Shoshilinch topilma haqida xabar berildi: "]) + (m.v.urgent_t || ""));
    return L.join("\n");
  };

  /* Vositaning «misol» tugmasi va moslik testi uchun namuna qiymatlar. */
  var le = loadExample;
  loadExample = function(){
    le();
    ["fluoro", "mammo", "sinus", "abdx"].forEach(function(k){ S.vals[k] = S.vals[k] || {}; S.docs[k] = S.docs[k] || newDoc(); S.les[k] = S.les[k] || []; });
    S.vals.fluoro = { purpose: "prof", dose: 0.03, vis: "ok", opac: "inf", opac_side: "r", opac_zone: "up", opac_t: "S1–S2, 25×18 mm, konturlari noaniq", resid: "yes", pat: "n", roots: "calc", sin: "n", dia: "n", heart: "n", res: "dx", urgent: "no" };
    S.vals.mammo = { purpose: "scr", proj: "std", dose: 0.4, vis: "ok", comp: "b", r_mass: "no", r_calc: "ben", r_dist: "no", r_asym: "no", r_skin: "n", r_ax: "n", l_mass: "no", l_calc: "no", l_dist: "no", l_asym: "no", l_skin: "n", l_ax: "n", birads: "2", urgent: "no" };
    S.vals.sinus = { purpose: "dx", proj: "w", ppos: "sit", dose: 0.02, vis: "ok", mx_r: "lvl", mx_l: "thick", mx_l_mm: 5, fr_r: "n", fr_l: "n", eth: "n", sph: "na", sept: "dev", bone: "n", urgent: "no" };
    S.vals.abdx = { purpose: "urg", proj: "st", ppos: "st", dose: 0.7, vis: "ok", fgas: "no", lvl: "no", gasd: "n", sb_d: 22, co_d: 45, ce_d: 70, calc: "kid", calc_t: "справа, 6 мм, уровень L3", fb: "no", bone: "n", urgent: "no" };
  };
})();
