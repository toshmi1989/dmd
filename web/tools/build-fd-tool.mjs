/* Diagnostika bayonnomalari vositasi (UTT, ExoKG, EKG, rentgen) — Platformaga ulash.
   Manba: web/fd-tool/source.html — buyurtmachi ishlab chiqqan tayyor fayl, oʻzgartirilmaydi.
   Natija: web/public/fd-tool/index.html — Platforma ichida (iframe) ochiladi. Faylni yangilash: source.html ni almashtirib, «npm run build».
   Qoʻshiladi:
     1) Platforma ranglari va shrifti (tashqi shriftlar yuklanmaydi);
     2) koʻprik: bemor va tanlangan tekshiruv Platformadan keladi, qoralama va imzo Platformaga yoziladi (localStorage ishlatilmaydi);
     3) oʻzbekcha matnlar kirill yozuvidan lotin yozuviga oʻgiriladi (Platforma interfeysi — lotincha);
     4) modul almashtirgich, «misol», «yangi tekshiruv», til tugmalari va imzodan keyingi «tuzatish» yashiriladi —
        imzolangan bayonnoma Platformada oʻzgarmaydi, qoʻshimcha alohida kiritiladi. */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const src = readFileSync(join(root, 'fd-tool', 'source.html'), 'utf8');

const SKIN = `
/* ── Platforma ranglari (design/tokens/tokens.css) ── */
:root{ --bg:#F6F8FB; --surface:#FFFFFF; --sheet:#FFFFFF; --ink:#121C24; --muted:#5B6871; --line:#DCE3E7;
  --accent:#1B55C0; --accent-ink:#FFFFFF; --accent-soft:#E3ECFB; --ok:#1A7340; --warn:#8A5700; --crit:#B3261E; --warn-soft:#FFF0C7; --crit-soft:#FCE7E5;
  --font-body:"Inter","Segoe UI","Noto Sans","Helvetica Neue",Arial,sans-serif; --font-num:ui-monospace,Menlo,Consolas,monospace; }
@media (prefers-color-scheme: dark){ :root:not([data-theme="light"]){ --bg:#0E151A; --surface:#161F26; --sheet:#161F26; --ink:#E8EEF2; --muted:#A3B1BB; --line:#2B3842;
  --accent:#8DB4FF; --accent-ink:#0A1C3D; --accent-soft:#15294D; --ok:#6AD096; --warn:#F1C453; --crit:#FF9087; --warn-soft:#3A2D0B; --crit-soft:#401714; } }
/* ── Platforma ichida keraksiz boshqaruvlar ── */
.modseg, #btnExample, #btnClear, .seg[aria-label="Язык / Тил"], #reason, #btnAmend, #labMod { display:none !important; }
section.card:has(> #tabs) { display:none !important; }
.top { display:none !important; }
`;

const BRIDGE = String.raw`
(function(){
  "use strict";
  /* ── Koʻprik: Platforma ↔ vosita (window.postMessage, faqat oʻz domeni) ── */
  var ORIGIN = location.origin, ready = false, timer = 0, locked = {}, preview = false;
  try { localStorage.removeItem(LS); } catch (e) {}
  function post(m){ m.src = "fd-tool"; parent.postMessage(m, ORIGIN); }

  /* Oʻzbek kirill → lotin (1995 yil alifbosi). */
  var M = {"а":"a","б":"b","в":"v","г":"g","д":"d","ё":"yo","ж":"j","з":"z","и":"i","й":"y","к":"k","л":"l","м":"m","н":"n","о":"o","п":"p","р":"r","с":"s","т":"t","у":"u","ф":"f","х":"x","ц":"s","ч":"ch","ш":"sh","щ":"sh","ъ":"ʼ","ь":"","ы":"i","э":"e","ю":"yu","я":"ya","ў":"oʻ","қ":"q","ғ":"gʻ","ҳ":"h"};
  var V = "аеёиоуэюяўАЕЁИОУЭЮЯЎ";
  function lat(s){
    if (typeof s !== "string" || !/[Ѐ-ӿ]/.test(s)) return s;
    var out = "";
    for (var i = 0; i < s.length; i++) {
      var c = s[i], lo = c.toLowerCase(), up = c !== lo, prev = i ? s[i-1] : " ";
      var r = lo === "е" ? ((i === 0 || /[\s(«"'–-]/.test(prev) || V.indexOf(prev) >= 0) ? "ye" : "e")
            : lo === "ц" ? ((i === 0 || /[\s(«"'–-]/.test(prev) || V.indexOf(prev) >= 0) ? "s" : "ts")
            : M.hasOwnProperty(lo) ? M[lo] : c;
      if (up && r) { var next = s[i+1] || ""; r = (next && next !== next.toLowerCase()) ? r.toUpperCase() : r.charAt(0).toUpperCase() + r.slice(1); }
      out += r;
    }
    return out;
  }
  /* Oʻlchov birliklari matnda bitta yozuvda (ruscha qisqartma) — oʻzbekcha rejimda lotinchaga. */
  function unitLat(u){ return typeof u !== "string" ? u : u === "мм рт. ст." ? "mm sim. ust." : lat(u); }
  var unitsDone = false;
  function latUnits(){
    if (unitsDone) return; unitsDone = true;
    Object.keys(PROTO).forEach(function(k){ (PROTO[k].blocks || []).forEach(function(b){
      (b.fields || []).forEach(function(f){ if (f.unit) f.unit = unitLat(f.unit); });
      (b.calcs || []).forEach(function(c){ if (c.unit) c.unit = unitLat(c.unit); });
    }); });
  }
  /* Konstruktordagi bayonnoma tavsifi (dict.fd.proto.*): boʻlim nomlari, maydonlar, variantlar va xulosa matnlari, birliklar, chegaralar,
     referenslar, koʻrsatish sharti, majburiylik, yangi va yashirilgan maydonlar. Hisob-kitob, xulosa yigʻish va tavsiyalar — vositaning oʻzida. */
  function arr(x){ return x && typeof x === "object" && !Array.isArray(x) ? [x.ru || x.uz || "", x.uz || x.ru || ""] : x; }
  function normFn(n){
    if (!n) return null;
    return function(c){ if (!c || c.age == null || c.age < 18) return null; if (n.m || n.f) return c.sex === "m" ? (n.m || null) : c.sex === "f" ? (n.f || null) : null; return n.adult || null; };
  }
  function applyDef(proto, def){
    var P = PROTO[proto]; if (!P || !def || !Array.isArray(def.blocks)) return;
    def.blocks.forEach(function(db, i){
      var b = P.blocks[i]; if (!b || !db) return;
      if (db.title) b.title = arr(db.title);
      if (Array.isArray(db.fields)) {
        var orig = {}; (b.fields || []).forEach(function(f){ orig[f.id] = f; });
        b.fields = db.fields.filter(function(df){ return !df.retired; }).map(function(df){
          var f = orig[df.id] ? Object.assign({}, orig[df.id]) : { id: df.id };
          f.type = df.type || f.type; f.label = arr(df.label);
          f.unit = df.unit ? arr(df.unit) : (f.type === "num" ? "" : undefined);
          f.req = !!df.req; f.neutral = !!df.neutral; f.manual = !!df.manual; f.lim = !!df.lim; f.wide = !!df.wide; f.adultOnly = !!df.adult_only;
          f.range = df.range || (f.type === "num" ? [0, 100000] : undefined);
          f.showIf = df.show_if || undefined;
          if (df.norm !== "builtin") f.norm = normFn(df.norm);
          if (f.type === "sel") f.opts = (df.opts || []).map(function(o){ return { v: o.v, label: arr(o.label), normal: !!o.normal, concl: o.concl ? arr(o.concl) : undefined }; });
          if (f.type === "chk") f.items = (df.items || []).map(function(it){ return [it.id, arr(it.label)]; });
          return f;
        });
      }
      if (Array.isArray(db.calcs) && b.calcs) db.calcs.forEach(function(dc){
        var k = b.calcs.filter(function(x){ return x.id === dc.id; })[0]; if (!k) return;
        if (dc.label) k.label = arr(dc.label); if (dc.unit != null) k.unit = dc.unit; if (dc.norm !== "builtin") k.norm = normFn(dc.norm) || undefined;
      });
    });
  }
  window.fdLat = lat; window.fdUnitLat = function(u){ return unitLat(u); }; window.fdApplyDef = applyDef; window.fdLatUnits = function(){ latUnits(); };
  var t0 = t;
  t = function(a){ var s = t0(a); return S.lang === "uz" ? lat(s) : s; };

  /* Saqlash — Platformaga (qoralama); localStorage ishlatilmaydi. */
  function snapshot(){
    var d = D(), p = {};
    ["org","repno","exdate","extime","medid","card","ref","dx","dev","doc","docid"].forEach(function(k){ var key = pkey(k); if (S.patient[key] != null) p[key] = S.patient[key]; });
    return { proto: S.proto, vals: S.vals[S.proto], les: S.les[S.proto], nodules: S.proto === "thyroid" ? S.nodules : [], patient: p, view: S.view, sub: S.sub[S.proto] || null,
             doc: { concl: d.concl, rec: d.rec, conclEdited: d.conclEdited, recEdited: d.recEdited, conclLang: d.conclLang } };
  }
  save = function(){ if (!ready || preview || D().signed) return; clearTimeout(timer); timer = setTimeout(function(){ post({ type: "draft", state: snapshot() }); }, 600); };
  load = function(){ return false; };

  /* Platformadan kelgan bemor maʼlumotlari (ism, tugʻilgan sana, jins) oʻzgartirilmaydi. */
  var rp = renderPatient;
  renderPatient = function(){ rp(); Object.keys(locked).forEach(function(k){ var el = document.querySelector('[data-p="' + k + '"]'); if (el) { if (el.tagName === "SELECT") el.disabled = true; else el.readOnly = true; } }); };
  var rc = renderChrome;
  renderChrome = function(){ rc(); document.getElementById("note").textContent = t(["Протокол сохраняется в Платформе автоматически. Подпись — в Платформе; подписанный протокол изменить нельзя, дополнение вносится отдельно. Числовые ориентиры — рабочие, до экспертной верификации.", "Баённома Платформада автоматик сақланади. Имзо — Платформада; имзоланган баённомани ўзгартириб бўлмайди, қўшимча алоҳида киритилади. Сон ориентирлари — ишчи, эксперт верификациясигача."]); };

  window.addEventListener("message", function(e){
    if (e.origin !== ORIGIN || !e.data || e.data.src !== "platform") return;
    var m = e.data;
    if (m.type === "init") {
      ready = false;
      var lang = m.lang === "ru" ? "ru" : "uz";
      if (lang === "uz") latUnits();
      if (m.def) applyDef(m.proto, m.def);
      preview = !!m.preview;
      S = blank(); S.lang = lang; S.mod = m.mod; S.proto = m.proto; S.pm[m.mod] = m.proto;
      S.patient = Object.assign({ exdate: todayISO(), extime: nowHM() }, m.patient || {});
      locked = {}; ["name","dob","sex"].forEach(function(k){ if (m.patient && m.patient[k]) locked[k] = true; });
      var st = m.state;
      if (st && st.proto === m.proto) {
        S.vals[m.proto] = st.vals || {}; S.les[m.proto] = st.les || []; if (m.proto === "thyroid") S.nodules = st.nodules || [];
        Object.assign(S.patient, st.patient || {}); S.view = st.view || "text"; if (st.sub) S.sub[m.proto] = st.sub;
        Object.assign(S.docs[m.proto], st.doc || {});
      }
      if (m.signed) S.docs[m.proto].signed = m.signed;
      document.documentElement.setAttribute("data-platform", "1");
      renderAll(); ready = true;
      post({ type: "ready" });
    }
    if (m.type === "signed") { D().signed = m.stamp; renderTabs(); refresh(); toast(t(["Протокол подписан", "Баённома имзоланди"])); }
    if (m.type === "error") toast(m.message || "");
  });

  /* Imzo — Platformada: vositaning oʻz «imzosi» oʻrniga Platformaga yuboriladi. */
  document.addEventListener("click", function(e){
    var el = e.target.closest && e.target.closest("button"); if (!el) return;
    if (el.id === "btnSign") {
      e.stopImmediatePropagation(); e.preventDefault();
      var d = D(), v = S.vals[S.proto];
      post({ type: "sign", state: snapshot(), conclusion: d.concl, rec: d.rec, urgent: v.urgent === "yes", text: plainText() });
    }
    if (el.id === "btnAmend" || el.id === "btnExample" || el.id === "btnClear" || el.hasAttribute("data-mod") || el.hasAttribute("data-lang") || el.hasAttribute("data-proto")) { e.stopImmediatePropagation(); e.preventDefault(); }
  }, true);

  post({ type: "loaded" });
})();
`;

let out = src
  .replace(/<link rel="preconnect" href="https:\/\/fonts\.googleapis\.com">\s*/, '')
  .replace(/<link href="https:\/\/fonts\.googleapis\.com[^>]*>\s*/, '')
  .replace('</style>', SKIN + '</style>')
  .replace(/<title>[^<]*<\/title>/, '<title>Diagnostika bayonnomasi</title>');
const end = out.lastIndexOf('</script>');
// Qoʻshimcha rentgenolog bayonnomalari (flyuorografiya, mammografiya BI-RADS, burun yon boʻshliqlari, qorin boʻshligʻi) — vosita kodidan keyin, koʻprikdan oldin.
const EXTRA = readFileSync(join(root, 'fd-tool', 'extra-protocols.js'), 'utf8');
out = out.slice(0, end + '</script>'.length) + '\n<script>' + EXTRA + '</script>\n<script>' + BRIDGE + '</script>' + out.slice(end + '</script>'.length);
if (out.includes('fonts.googleapis.com/css')) throw new Error('tashqi shrift havolasi qoldi');
mkdirSync(join(root, 'public', 'fd-tool'), { recursive: true });
writeFileSync(join(root, 'public', 'fd-tool', 'index.html'), out);
console.log('fd-tool: public/fd-tool/index.html yozildi');
