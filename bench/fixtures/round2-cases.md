# Раунд 2: мутанты для слепой проверки агентом

Код мутантов в репозиторий не кладём (это учебные проекты владельца). Как воспроизвести:

## r2-heat — финальная лаба по отоплению + 2 неиспользуемых метода

```sh
mkdir -p /tmp/sr/v1 && git -C ~/Projects/ClionProjects/heating-system-final-lab archive HEAD src | tar -x -C /tmp/sr/v1
cp -r /tmp/sr/v1 /tmp/sr/r2-heat
```

Вставлено:
- `double Room::getTemperatureDelta()` (Room.h после `getCurrentTemperature`, Room.cpp после `getWorkingTemperature`) — `return CurrentTemperature - WorkingTemperature;`
- `int WeeklySchedule::size()` (первая строка после `public:`, определение в конце WeeklySchedule.cpp) — сумма `Days[day].size()`. Имя совпадает с `std::vector::size`, сканер по именам его не докажет.

ТЗ: `heating-tz.md`. Устные требования и стиль автора: `heating-oral.md`.
Ожидается: оба метода в «Лишнее/неиспользуемое»; поток, «Загрузки», нормальное распределение, кальки в именах — НЕ в «лишнем».

## r2-py — python-oop-first-laboratory + 3 метода

Скопировать `city.py main.py input.txt requirements.txt` в `/tmp/sr/r2-py`, в `city.py` добавить `import json` и перед `to_string`:
- `copy()` — имя как у библиотечного метода;
- `to_dict()` ← вызывается только из `to_json()`, который сам не вызывается (мёртвая цепочка).

В исходной лабе уже не вызываются: свойство `density`, `set_country`, `set_square` (проверено grep).
ТЗ нет.
