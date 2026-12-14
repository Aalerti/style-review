## 5. Правила стиля кода (Максим требует, не предлагай менять)

- Нет `noexcept`, `[[nodiscard]]`, псевдонимов типов. Время — `long long` (не `long`: в Windows он 32-битный), индексы и количества — `int` (не `size_t`), зерно — `unsigned long long`.
- **Поля с большой буквы**: `ProshloMinut`, `ModelHouse`, `CurrentVisit`.
- **Всё, что возвращает значение, называется `get…`**: `getRoom`, `getM`, `getBlockAt`, `getTargetTemperatureDecision`, `getFormattedClock`, `getDefaultHouse`. Вопросы «да/нет» — `is…/has…/contains/covers…`. Команды — `set…/add…/remove…/finish…`.
- **Клапан везде `Klapan`**: `KlapanPosition`, `getKlapan`, `setKlapan`, `getKlapanFor`, `getKlapanName`. Порог называется **`N`**, а не `threshold`. Защёлка прогрева — **`ProgrevLatch`**.
- Около трети составных имён — **русские кальки**: `addRashod`, `ProshloMinut`, `regulateKomnata`, `getTemperaturaOzhidaniya`, `getSkorostNagrevaAt`, `getSkorostOhlazhdeniyaAt`, `processPrisutstvie`, `prepareVizit`, `onRaspisanieChanged`, `getNextBlockRaspisania`, `endsAtPolnoch`, `hasNachalo`. При объяснении переводи их.
- **Комментариев в коде нет.** Все строки — на русском.
- **Минимум кода**: всё, что не используется, удалено. В модели не проверяются данные, зашитые в код. Проверяется только ввод пользователя.
- Функции — строго по ТЗ, ничего сверх.


## Решения автора (приняты сознательно)

- Расчёт модели идёт в отдельном рабочем потоке, рисование в главном.
- Результаты опыта сохраняются в файл в папке «Загрузки».
- Сдвиги прихода и ухода — нормальное распределение, обрезанное до ±10 минут.
- Сборка работает и под macOS.
- Регулятор, M, N и рабочая температура меняются только до начала опыта.
- Подписи M и N в интерфейсе — выбраны автором.
