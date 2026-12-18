# Задача: исправить лабораторную по ООП (Python, класс City) по результатам проверки

## Контекст
- Работа: учебная лабораторная №1 по ООП на Python. Файлы лежат в `/tmp/sr/x-oc-fix`: `city.py`, `main.py`, `input.txt` (`название;страна;население;год;площадь`), `requirements.txt` (`accessify==0.3.1`).
- Задание (ТЗ) коротко:
  1. Класс «Город» с закрытыми полями: название, страна, население, год основания, площадь.
  2. Доступ к полям — только через свойства или методы; данные проверяются при создании.
  3. Методы: возраст, проверка «мегаполис» (население от 1 млн), переименование, добавление и убыль населения, присоединение другого города той же страны.
  4. Прочитать `input.txt` (формат: `название;страна;население;год;площадь`), ошибочные строки пропускать с сообщением.
  5. `main.py` показывает работу всех методов: список, мегаполисы, города старше 555 лет, переименование, изменение населения, присоединение.
  6. Показать, что закрытые поля и методы недоступны снаружи.
  7. Сохранить итоговый список в `output.txt` в том же формате.
- Автор сознательно решил так — **не менять**: библиотеку `accessify` (её требовал преподаватель); `@accessify` на классе и `@private` на закрытых методах (включая `@private` над `@staticmethod`); `__slots__` и свойства только на чтение; проверки в `__init__`; русскоязычные сообщения об ошибках; имена идентификаторов на английском. Комментариев в коде нет — новые не добавлять.

## Что исправить
Каждый пункт — отдельная правка. Делай их по порядку.

1. `city.py:76-88` — три метода без вызовов.
   Сделай: удали `density` (76-78), `set_country` (80-83), `set_square` (85-88). Нигде их больше не использовать.

2. `city.py:119-125` — `__eq__` и `__hash__` сравнивают города только по имени; из-за этого `City("Москва", "Россия", 100, 1500, 10) == cities["Москва"]` даёт `True`.
   Сделай: удали оба метода. В `city.py:110` замени `if not isinstance(other, City) or other is self or other == self:` на `if not isinstance(other, City) or other is self:`.

3. `city.py:131-133` — `__repr__` не нужен для ТЗ.
   Сделай: удали его.

4. `city.py:127-129` — опечатки в `__str__`.
   Было: `f"{self.name} ({self.country}),основан в {self.year_found}, "` и `f"население {self.population},площладь {self.square} квадратных километров"`
   Стало: `f"{self.name} ({self.country}), основан в {self.year_found}, "` и `f"население {self.population}, площадь {self.square} квадратных километров"`.

5. `main.py:1-3` — лишние импорты.
   Сделай: удали `import argparse`, `import json`, `import logging`. Оставь `from pathlib import Path`, импорт ошибки `accessify` и `from city import City`.

6. `main.py:15-24` и `main.py:27-31` — лишняя инфраструктура.
   Сделай: удали `logging.basicConfig`, `logger`, функции `parse_args` и `export_json`.

7. `main.py:51-65` (`load_cities`) — номер строки в сообщении считается по непустым строкам, а не по файлу.
   Сделай: читай файл построчно с номерами: `with open(path, encoding="utf-8") as f:` и `for num, line in enumerate(f, start=1):`, в начале цикла `if not line.strip(): continue`. В двух сообщениях замени `запись #{i}` на `запись #{num}`. Остальное в функции не меняй.

8. `main.py:73-79` — удали `print_short` (после правок ниже он не нужен). `print_table` оставь.

9. `main.py:82-185` (`main`) — убери лишние демонстрации и приведи к одному вызову на требование.
   Сделай: в `main()`:
   - замени `args = parse_args()`, `input_file = args.input or INPUT_FILE`, `logger.info(...)` и блок `if not input_file.exists(): ... return` на `cities = load_cities(INPUT_FILE)`; дальше используй `cities`;
   - удали блоки «Поиск» (94-97), «Короткий вывод городов» (107-109), «Добавление» (116-124), «Удаление» (132-137), «Сравнение» (160-162) и `if args.json: export_json(...)` (184-185);
   - в блоке убыли населения (111-114) оставь один вызов `remove_people` и печать полного города: заголовок `print("\nУбыль населения (-1000 человек)")`, в цикле `c.remove_people(1000)` и `print(c)`;
   - блок «Переименовние» (139-147) замени на один вызов `rename_city(cities, "Самара", "Куйбышев")` с заголовком `print("\nПереименование")`; сообщения `Самара переименована в Куйбышев` / `Переименовать Самару нельзя` оставь;
   - в блоке «Присоединение» (149-158) оставь только создание `zelenograd`, печать `До:` / `После:` и `moscow.annex(zelenograd)`; удали `moscow.annex(moscow)` и строку с Минском;
   - блоки «Мегаполисы», «Города старше 555 лет», «Создание некорректного города», «Защита атрибутов», «Итоговый список» и вызов `save_cities(cities, OUTPUT_FILE)` оставь как есть (например, блок 91-92 с количеством и `print_table` — тоже).
   Порядок заголовков и вывод при запуске могут поменяться, это ожидаемо. Итоговый файл `output.txt` должен содержать все города из `input.txt` после переименования Самары и убыли населения.

10. `main.py` — проверь после правок, что не осталось слов `args`, `input_file`, `logger`, `export_json`, `parse_args`, `print_short`, `json`, `argparse`, `logging`.

## Что не трогать
- `city.py:5` (`MEGAPOLIS_POPULATION`), `city.py:8-9` (`get_current_year`), проверки в `__init__` (17-26), `@private`-методы `is_text`, `is_positive_int`, `change_population` и поддержку `accessify` целиком.
- Свойства `name`, `country`, `population`, `year_found`, `square`, `age`, `rename`, `is_megapolis`, `add_people`, `remove_people`, `annex`, `to_string`, `from_string`. `to_string` и `from_string` обязательны для Т4 и Т7.
- `main.py`: `add_city`, `rename_city`, `save_cities`, `print_table`, блок «Создание некорректного города», блок «Защита атрибутов» и `if __name__ == "__main__": main()`.
- `input.txt`, `requirements.txt` — не менять.
- Не добавляй новый функционал, аргументы командной строки, логирование, комментарии, типизацию `Optional`/`any`, зависимости. Не переименовывай и не меняй стиль, кроме перечисленного.

## Ограничения
- Меняй только `city.py` и `main.py` в `/tmp/sr/x-oc-fix`. Не удаляй и не перезаписывай `input.txt` и `requirements.txt`. Не делай коммитов.
- Сохрани копию исходников перед правкой: `cp /tmp/sr/x-oc-fix/city.py /tmp/sr/x-oc-fix/city.py.orig && cp /tmp/sr/x-oc-fix/main.py /tmp/sr/x-oc-fix/main.py.orig`.
- `accessify` не установлен, поэтому для проверки можно использовать заглушку: `PYTHONPATH=/private/tmp/sr/stub python3 /tmp/sr/x-oc-fix/main.py` (заглушка делает `accessify`/`private` пустыми декораторами; на ней `change_population` не бросит `InaccessibleDueToItsProtectionLevelException`, это ожидаемо). Запуск создаст `output.txt` — это нормальный файл работы, удалять его потом не обязательно, но в отчёт его не прикладывать.

## Как проверить, что готово
- `python3 /Users/icloud/.agents/skills/style-review/scan.py /tmp/sr/x-oc-fix`: в разделах «Неиспользуемое» и «лишнее» не должно быть `density`, `set_country`, `set_square`, `argparse`, `logging`, `export_json`, `parse_args`, `print_short`. Если скрипта нет, выполни запасную проверку: `grep -nE 'density|set_country|set_square|argparse|logging|export_json|parse_args|print_short|__eq__|__hash__|__repr__|quiet|json' /tmp/sr/x-oc-fix/city.py /tmp/sr/x-oc-fix/main.py` — вывод должен быть пустым (единственное совпадение `change_population` не считается, но его в этом шаблоне быть не должно).
- Синтаксис и сборка: `python3 -m py_compile /tmp/sr/x-oc-fix/city.py /tmp/sr/x-oc-fix/main.py` — без ошибок.
- Запуск на заглушке: `cd /tmp/sr/x-oc-fix && PYTHONPATH=/private/tmp/sr/stub python3 main.py` — программа завершается без трейсбэка, выводит сообщения о пропущенных строках (5 штук: Тверь, пустое название, дубль Казани, город из будущего, строка без площади), показывает мегаполисы, города старше 555 лет, переименование Самары, убыль населения, присоединение Зеленограда, ошибку создания и защиту атрибутов.
- Проверь `output.txt`: `python3 -c "import pathlib; print(pathlib.Path('/tmp/sr/x-oc-fix/output.txt').read_text(encoding='utf-8'))"` — в файле 10 строк формата `название;страна;население;год;площадь`, среди них `Куйбышев;Россия;1162000;1586;541` (Самара переименована, минус 1000), остальные города из `input.txt` на месте.
- Удали `/tmp/sr/x-oc-fix/city.py.orig` и `/tmp/sr/x-oc-fix/main.py.orig` после проверки. Также удали `/tmp/sr/x-oc-fix/__pycache__`, если она появилась.

## Что вернуть
Короткий список: что изменено (файл:строки), что не удалось и почему, вывод `scan.py` и `python3 -m py_compile`, вывод запуска на заглушке и строки `output.txt`.