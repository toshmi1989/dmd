/* Maket uchun sinov ma’lumotlari. Barcha shaxslar TO‘QIMA (TZ, Z.4, 8-qoida): haqiqiy bemor yoki xodim ma’lumoti yo‘q.
   Klinik mazmun Prototipdan olingan (manba har bir bo‘limda ko‘rsatilgan); maket uchun yangi tibbiy mazmun o‘ylab topilmagan. */
(function () {
  'use strict';
  const D = (window.DATA = {});

  // Navbat. wait — daqiqa. purpose — onlayn arizadan («bemor so‘zidan»).
  D.queue = [
    { id: 'p1', name: 'Karimova Dilnoza Rustamovna', age: 58, sex: 'f', allergy: 'Penitsillin', risk: 2, wait: 18, purpose: "2 haftadan beri boshning ensa sohasida og'riq, tez-tez bosh aylanishi; uyda AB 160/100 gacha" },
    { id: 'p2', name: 'Yusupov Bahodir Anvarovich', age: 34, sex: 'm', allergy: '', risk: 1, wait: 12, purpose: "Profilaktik ko'rik" },
    { id: 'p3', name: 'Nazarova Gulnora Saidovna', age: 45, sex: 'f', allergy: '', risk: 2, wait: 9, purpose: "Takroriy qabul: tahlil natijalari" },
    { id: 'p4', name: 'Tosheva Malika Olimovna', age: 7, sex: 'f', allergy: '', risk: 1, wait: 4, purpose: "Yillik antropometriya va ko'rik" }
  ];
  D.urgent = { id: 'p5', name: 'Rahimov Sardor Ilhomovich', age: 61, sex: 'm', allergy: '', risk: 3, wait: 0, urgent: true, purpose: "Ko'krak qafasida og'riq" };

  // Xavfli belgilar — Prototip, asosiy skript, TRI massivi (o‘zbekcha matn kirilldan lotinga o‘girilgan). only: 'f' — faqat ayollar.
  D.redFlags = [
    ['chest', "Ko'krak qafasida og'riq"], ['dysp', 'Kuchli hansirash'], ['faint', 'Hushdan ketish'], ['speech', "To'satdan nutq buzilishi"],
    ['palsy', "To'satdan kuchsizlik / falaj"], ['seiz', 'Talvasa'], ['bleed', 'Faol qon ketishi'], ['anaph', "Og'ir allergik reaksiya"],
    ['trauma', "Og'ir jarohat"], ['abd', "Qorinda o'tkir kuchli og'riq"], ['hypo', "Og'ir gipoglikemiya belgilari"], ['preg', 'Homiladorlikdagi xavfli belgilar', 'f']
  ];
  // Prototip, NGEN: umumiy ahvol va hush (birinchi variant — me’yor).
  D.general = {
    state: ["Qoniqarli", "O'rta og'ir", "Og'ir", "O'ta og'ir"],
    cons: ['Ravshan', 'Chalkashgan', 'Susaygan', 'Hushsiz']
  };
  // Prototip, GLUNO: glyukoza o‘lchanmaganining sabablari.
  D.gluNo = ["Ko'rsatilmagan", 'Rad etdi', "Asbob yo'q", "Sarf materiali yo'q"];
  // Prototip, URG: yo‘naltirish.
  D.routing = [['normal', 'Oddiy qabul'], ['urgent', "Kechiktirib bo'lmaydigan yordam", 'warn'], ['emergency', 'Shoshilinch yordam (103)', 'danger']];

  // Stenokardiya so‘rovnomasi — Prototip, 95-screening.js, k:'ang'. dep — bog‘liq savol: a1 = ha yoki a4 = ha bo‘lsa ko‘rinadi.
  D.angina = {
    code: 'scr.angina', title: 'Stenokardiya (YuIK) skriningi',
    qs: [
      { k: 'a1', q: "Ko'krakda chap qo'l, yelka, bo'yin yoki pastki jag'ga tarqaladigan og'riq, og'irlik yoki kuyish bo'ladimi (2 dan 20 daqiqagacha)?" },
      { k: 'a4', q: 'Hansirash yoki havo yetishmasligi bezovta qiladimi?' },
      { k: 'a2', dep: true, q: "Bu og'riq (yoki kuchli hansirash) jismoniy zo'riqishda (yurish, zinadan chiqish) yoki kuchli hayajonda paydo bo'ladimi?" },
      { k: 'a3', dep: true, q: "Bu og'riq (yoki hansirash) zo'riqish to'xtagandan, dam olgandan yoki nitroglitserin ichilgandan keyin 1–3 daqiqada o'tadimi?" }
    ]
  };

  // Shifokor ko‘rigi — Prototipdagi namoyish bemori (asosiy skript): AB 160/100, YuQS 86, t 36,6, SpO₂ 98, bo‘y 165, vazn 81, TVI 29,8.
  D.nurseData = { sys: 160, dia: 100, hr: 86, temp: '36,6', spo2: 98, height: 165, weight: 81, bmi: '29,8', anthDate: '2026-03-12', riskDate: '2026-02-10' };
  D.complaint = "2 haftadan beri boshning ensa sohasida og'riq, tez-tez bosh aylanishi, holsizlik; uyda o'lchaganda AB 160/100 mm sim. ust. gacha ko'tarilgan.";
  D.anamnesis = "Birinchi marta; antigipertenziv dori qabul qilmagan; qo'zg'atuvchi omillar — stress, tuzli ovqat.";
  // Ambulator kartalar tarixi (TZ 7.1 A). To‘qima bemor; yozuv matnlari Prototipdagi namoyish kartasidan (asosiy skript).
  D.history = [
    { id: 'h1', date: '2024-03-12', doctor: 'Oilaviy shifokor Aliyev B.', dx: 'I10 Essensial (birlamchi) gipertenziya', text: "Shikoyatlar: bosh og'rig'i, bosh aylanishi. Qabul natijasi: ambulator davolash." },
    { id: 'h2', date: '2024-03-29', doctor: 'Kardiolog Saidov O.', dx: 'I10 Essensial (birlamchi) gipertenziya', text: "Kunduzgi statsionardan chiqarildi (25–29-mart). Tavsiya: uyda qon bosimi kundaligi." },
    { id: 'h3', date: '2025-02-10', doctor: 'Oilaviy shifokor Aliyev B.', dx: 'I10 Essensial (birlamchi) gipertenziya', text: "D-kuzatuv ko'rigi. Maslahat va rejim: tuz kuniga 5 g gacha; har kuni 30 daqiqa piyoda yurish." },
    { id: 'h4', date: '2025-09-03', doctor: 'Oilaviy shifokor Aliyev B.', dx: "J06.9 Yuqori nafas yo'llari o'tkir infeksiyasi, aniqlanmagan", text: "Qabul natijasi: ambulator davolash. Xavfli belgilar tushuntirildi: ha." },
    { id: 'h5', date: '2026-02-10', doctor: 'Oilaviy shifokor Aliyev B.', dx: 'I10 Essensial (birlamchi) gipertenziya', text: "Qabul natijasi: ambulator davolash. Keyingi ko'rik: 1 oydan keyin, D-kuzatuvga olindi." }
  ];
  D.historyFull = 3;   // nechta oxirgi karta to‘liq ko‘rsatiladi — konstruktorda sozlanadi (TZ 7.1 A, 8-band)
  D.systems = [['heart', 'Yurak'], ['lungs', "O'pka"], ['abdomen', 'Qorin']];

  // Tashxislar: XKT-10 kodlari. sex — faqat shu jins uchun (mos kelmasa kulrang, izoh bilan).
  D.dx = [
    { code: 'I10', name: 'Essensial (birlamchi) gipertenziya', hint: true },
    { code: 'I11.9', name: 'Yurak gipertenziv kasalligi, yurak yetishmovchiligisiz' },
    { code: 'I20.8', name: 'Stenokardiyaning boshqa shakllari' },
    { code: 'E11.9', name: 'Qandli diabet 2-tur, asoratlarsiz' },
    { code: 'J06.9', name: "Yuqori nafas yo'llari o'tkir infeksiyasi, aniqlanmagan" },
    { code: 'N40', name: 'Prostata bezi giperplaziyasi', sex: 'm' }
  ];
  // Tekshiruvlar: nomlar — Prototip, app/notices.py, LABS_UZ. Tavsiya sababi turlari — TZ, B ilova, 29-qator.
  // DIQQAT: bu to‘plam maket uchun namuna; haqiqiy tavsiya qoidalari 2-bosqichda Prototipdan tavsif sifatida olinadi.
  D.orders = [
    { group: 'lab', k: 'oak', name: 'Umumiy qon tahlili' },
    { group: 'lab', k: 'glu', name: "Qonda glyukoza (och qoringa)", why: 'prognosis' },
    { group: 'lab', k: 'lip', name: 'Lipid profili', why: 'prognosis' },
    { group: 'lab', k: 'creat', name: 'Kreatinin va KFS' },
    { group: 'fd', k: 'ecg', name: 'EKG (12 ulanishda)', why: 'exam' },
    { group: 'fd', k: 'usabd', name: "Qorin bo'shlig'i UTT" },
    // Jins va yosh bo‘yicha skrining — SSV 175-son buyrug‘i, 6-ilova, 33-band: ayollar 45–65 yosh — mammografiya (TZ 6.4b dagi iqtibos).
    { group: 'fd', k: 'mammo', name: 'Mammografiya', why: 'screening' }
  ];
  D.prepUsabd = "Och qoringa: 6–8 soat ovqat yemang, bir kun oldin gazli ichimlik va karamni iste'mol qilmang."; // PREP_UZ.usabd
  D.slots = [
    { id: 's1', doctor: 'Kardiolog — Saidov Otabek', room: '3-qavat, 312-xona', time: 'Ertaga, 09:20' },
    { id: 's2', doctor: 'Kardiolog — Saidov Otabek', room: '3-qavat, 312-xona', time: 'Ertaga, 11:40' },
    { id: 's3', doctor: 'Kardiolog — Hamidova Zilola', room: '3-qavat, 314-xona', time: '2-dekabr, 10:00' }
  ];

  // Savollar banki. Ustunlar — lavozimlar; katak: 'ask' (so‘raydi), 'see' (javobni ko‘radi), '' (yo‘q).
  D.posts = [['nurse', "Shifokorgacha ko'rik hamshirasi"], ['fam', 'Oilaviy shifokor'], ['card', 'Kardiolog'], ['patr', 'Patronaj hamshira'], ['ped', 'Pediatr']];
  D.bank = [
    { k: 'a1', set: 'ang', v: 3, to: { nurse: 'ask', fam: 'see', card: 'see' } },
    { k: 'a4', set: 'ang', v: 3, to: { nurse: 'ask', fam: 'see', card: 'see' } },
    { k: 'a2', set: 'ang', v: 3, cond: true, to: { nurse: 'ask', fam: 'see', card: 'see' } },
    { k: 'a3', set: 'ang', v: 2, cond: true, to: {} },
    { k: 'fev', set: 'gen', v: 1, text: "Bemor so'zidan harorat ko'tarilganmi?", to: { nurse: 'ask', fam: 'see', patr: 'ask' } },
    { k: 'cont', set: 'gen', v: 1, text: 'Yuqumli bemor bilan muloqot bo\'lganmi?', to: { nurse: 'ask', fam: 'see', patr: 'ask', ped: 'see' } }
  ];

  // Tuzilma (to‘qima tuman). type: tuman / kasalxona / poliklinika 2-tur / 1-tur / filial / brigada.
  D.tree = [
    { id: 'd', name: 'Namuna tumani tibbiyot birlashmasi', type: 'district', kids: [
      { id: 'h', name: 'Markaziy shifoxona', type: 'hospital' },
      { id: 'c2', name: '1-son oilaviy poliklinika', type: 'clinic2', kids: [
        { id: 'b1', name: '1-brigada', type: 'team' }, { id: 'b2', name: '2-brigada', type: 'team' }
      ] },
      { id: 'c1', name: '3-son oilaviy poliklinika', type: 'clinic1' },
      { id: 'f', name: 'Qo\'rg\'on filiali', type: 'branch' }
    ] }
  ];
  // Shtat me’yorlari — TZ, E.1 ilova (SSV 186-son buyrug‘i): 2-tur oilaviy poliklinika. per — nechta aholiga 1 stavka; max — yuqori chegara; fixed — poliklinikaga.
  // Yaxlitlash (TZ 5.4): 0,33 dan kichik qoldiq tashlanadi, 0,33 dan boshlab — bitta stavka.
  D.staffNorms = [
    { k: 'head', fixed: 1 }, { k: 'headnurse', fixed: 1 },
    { k: 'famdoc', per: 3000 }, { k: 'pnurse', per: 3000 }, { k: 'fnurse', per: 1000 },
    { k: 'obgyn', per: 12000 }, { k: 'ped', per: 9000 },
    { k: 'regnurse', per: 24000, max: 3 }, { k: 'labtech', per: 24000, max: 2 }
  ];
  // Band stavkalar va nomzodlar (to‘qima).
  D.staffNow = { head: 1, headnurse: 1, famdoc: 6, pnurse: 8, fnurse: 21, obgyn: 2, ped: 2, regnurse: 1, labtech: 1 };
  D.request = { post: 'famdoc', person: 'Ergashev Jasur Nodirovich', spec: 'Oilaviy shifokor, 1-toifa', date: '2026-11-27', from: 'Kadrlar xizmati' };
})();
