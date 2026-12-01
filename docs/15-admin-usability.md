# Админ-панель для непрограммиста (01.12.2026)

Прошёл все 15 разделов администратора глазами обычного пользователя (скриншоты каждого экрана) и исправил то, что мешает понять, куда идти и что делать.

## Что было не так
- 15 разделов одним списком, без порядка; технические названия («Tavsiflar», «Bogʻlanishlar paneli», «Hujjatlar va qamrov», «Konstruktor», «Integratsiyalar»).
- Нет стартовой страницы: администратор попадал сразу в дерево структуры и не знал, с чего начать.
- Внутренние коды на экранах (`role.nurse`, `wp.nurse`, `form.doctor.complaints`, коды полей, списки прав).
- Жаргон: «tugun» (узел), «paket», «qoralama»; в банке вопросов — непонятные «S» и «·».
- Ошибки подписей: у кнопки «Bemor kabineti» была надпись «Rolni tanlab kirishni yoqish»; удаление раздела на карте ролей подписано «Paketdan olib tashlash».

## Что сделано
- **Главная «Bosh sahifa: nimadan boshlash»**: пошаговый список настройки с отметками «Bajarilgan / Qilish kerak», рассчитанными по данным (структура, население, руководители, тестовые режимы), плитки «Nima qilmoqchisiz?» (8 частых задач простыми словами) и «Eʼtibor talab qiladi» (неопубликованные изменения, заявления на прикрепление, недоставленные сообщения, конфликты настроек, включённый вход без пароля).
- **Меню по группам**: Boshlash · Tashkilot va xodimlar · Ish jarayoni va ekranlar · Kirish va xavfsizlik · Ishga tushirish · Mutaxassislar uchun (свёрнута). Названия разделов — человеческие («Viloyat, tuman va muassasalar», «Ekranlar, bosqichlar va savolnomalar», «Savolni kim soʻraydi, kim koʻradi», «Kim nima qildi (jurnal)», «Tashqi tizimlar bilan aloqa»…); заголовок экрана совпадает с пунктом меню.
- **Подсказка под заголовком каждого раздела**: одна фраза «зачем этот экран» (данные — поле `hint` раздела, правится в конструкторе как любой текст).
- **Технические коды скрыты** по умолчанию; переключатель «Texnik kodlarni koʻrsatish» внизу меню (для методиста и администратора).
- Карта ролей: роли сгруппированы («Bemor bilan ishlaydiganlar» / «Boshqaruv va xizmat») и отсортированы по названию; у раздела видно его название; вкладки «Lavozimlar boʻyicha» и «Oʻzgarishlar tarixi»; вместо «ishchi paket» — «Eʼlon qilinmagan oʻzgarishlar».
- Банк вопросов: «Soʻraydi / Koʻradi / —» вместо «S / K / ·», название вопросника вместо кода.
- «tugun» заменён на понятные слова («Ichiga qoʻshish (tuman, muassasa, boʻlim)», «joy», «boʻlim»).
- Те же названия и подсказки — у руководителя отдела, заведующего, методиста и администратора учреждения.
