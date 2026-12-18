# ЛР №02. Raspberry Pi — слежение за человеком (вариант 1)

Камера → распознавание человека (HOG+SVM или **MobileNet-SSD**) → светодиод + поворот серво так, чтобы человек был в центре кадра.
Кнопка: короткое нажатие — пауза/возобновление слежения, удержание 1.5 с — возврат серво в центр.
Видеопоток и статус доступны по локальной сети (проверка с ПК: `src/client_pc.py`).

## 1. Оборудование
Raspberry Pi 3/4/5, USB-камера, серво SG90 (или MG90S), светодиод, NPN-транзистор BC547 (2N2222), резисторы 1 кОм и 330 Ом, кнопка, **внешний блок питания 5 В / ≥1 А** для серво и светодиода, макетная плата, провода.

## 2. Схема подключения (нумерация BCM)
| Элемент | Подключение |
|---|---|
| Серво, оранжевый (сигнал) | GPIO18 (физ. 12) через 1 кОм |
| Серво, красный (питание) | **+5 В внешнего БП** (не с пинов Pi!) |
| Серво, коричневый (GND) | GND внешнего БП, **объединён с GND Pi** (физ. 6) |
| Светодиод | +5 В внешнего БП → 330 Ом → анод; катод → коллектор BC547 |
| BC547 | эмиттер → GND; база → 1 кОм → GPIO23 (физ. 16) |
| Кнопка | один контакт GPIO24 (физ. 18), другой — GND (физ. 14); подтяжка внутренняя (к 3.3 В) |
| Камера | USB-порт Pi (питается от USB) |

Почему так (требования раздела «ВАЖНО» методички):
- все сигналы на GPIO — 3.3 В; датчиков с уровнем 5 В нет, обратной линии от серво нет;
- GPIO-выводы **не** используются для питания: серво и светодиод питаются от внешнего БП, GPIO лишь подаёт управляющие сигналы (≈1–3 мА);
- общий GND обязателен, иначе серво работать не будет.

**Включайте Raspberry Pi с подключённой периферией только после проверки схемы преподавателем.**

## 3. Установка (Raspberry Pi OS)
```bash
sudo apt update && sudo apt install -y git
git clone <ССЫЛКА_НА_ВАШ_РЕПОЗИТОРИЙ> && cd <папка репозитория>
bash tools/install.sh        # OpenCV, gpiozero, pigpio, psutil + загрузка модели MobileNet-SSD (~23 МБ)
```
Проверка камеры: `v4l2-ctl --list-devices`, `ls /dev/video*`, затем `python3 -c "import cv2;print(cv2.VideoCapture(0).isOpened())"`.

## 4. Запуск
```bash
python3 src/test_gpio.py                         # 1) проверка светодиода, серво и кнопки по отдельности
python3 src/main.py                              # 2) слежение, детектор HOG
python3 src/main.py --detector mobilenet         # 3) слежение, детектор MobileNet-SSD (часть 2)
python3 src/main.py --show                       # с окном на мониторе Pi
python3 src/main.py --sim --video test.mp4       # без GPIO, на ПК, по видеофайлу
```
Остановка — Ctrl+C (светодиод гаснет, серво возвращается в центр).

Настройки (пины, углы, чувствительность, направление поворота `SERVO_INVERT`) — в `src/config.py`.
Если камера поворачивается от человека, а не к нему — установите `SERVO_INVERT = True`.

## 5. Работа по локальной сети (Pi ↔ ПК)
IP Raspberry Pi: `hostname -I`. Затем:
- браузер на любом устройстве сети: `http://<IP>:8000/` (видео + JSON-статус);
- Python-клиент на ПК: `pip install -r requirements-pc.txt`, `python src/client_pc.py <IP>`;
- удалённые команды: `python src/client_pc.py <IP> --cmd tracking=0` (пауза), `--cmd tracking=1`, `--cmd center=1`;
- статус: `curl http://<IP>:8000/status`.

## 6. Замер нагрузки (для отчёта)
```bash
python3 src/benchmark.py --detector hog --seconds 60
python3 src/benchmark.py --detector mobilenet --seconds 60
```
Результат — `bench_*.csv` (CPU %, RAM %, температура, FPS по секундам) и итоговая строка. Параллельно можно снять скриншоты `htop` и `vcgencmd measure_temp`.

## 7. Структура
```
src/config.py      настройки           src/detectors.py  HOG и MobileNet-SSD
src/hardware.py    LED/серво/кнопка    src/webserver.py  MJPEG + JSON по сети
src/main.py        основная программа  src/client_pc.py  клиент на ПК
src/test_gpio.py   тест периферии      src/benchmark.py  замер нагрузки
tools/             install.sh, download_models.sh
```

## 8. Частые проблемы
- Серво дрожит: включён `pigpiod` (`sudo systemctl enable --now pigpiod`), питание от внешнего БП, общий GND.
- `Камера не открылась`: другой индекс — `--camera 1`.
- Низкий FPS: уменьшите `PROC_W/PROC_H` в `config.py`.
- Pi 5: pigpio не поддерживается, используется lgpio (серво может слегка дрожать).
