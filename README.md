<div align="center">
  <img src="icon.png" alt="LaunchPad Logo" width="96" height="96">
  
  # 🚀 LaunchPad
  
  <h3>Автоматический запуск набора программ одним двойным кликом</h3>
  
  <p>
    <img src="https://img.shields.io/github/stars/DiscoD3979/LaunchSPad?style=for-the-badge&logo=github&color=3390ec" alt="Stars">
    <img src="https://img.shields.io/github/downloads/DiscoD3979/LaunchSPad/total?style=for-the-badge&logo=github&color=22c55e" alt="Downloads">
    <img src="https://img.shields.io/github/v/release/DiscoD3979/LaunchSPad?style=for-the-badge&logo=github&color=ef4444" alt="Version">
    <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python">
    <img src="https://img.shields.io/badge/Windows-10%2F11-00A4EF?style=for-the-badge&logo=windows&logoColor=white" alt="Windows">
  </p>
  
  <br>
  
  <img src="https://github.com/DiscoD3979/LaunchSPad/raw/main/docs/preview-dark.png" alt="LaunchPad Preview" width="800">
  
  <br><br>
</div>

---

## ✨ Возможности

| Функция | Описание |
|---------|----------|
| 🚀 **Быстрый запуск** | Один клик — запускаются все выбранные программы |
| 📂 **Профили** | Группы программ: «Игры», «Работа», «Стрим» и т.д. |
| 🖱️ **Drag & Drop** | Перетащите .exe или .lnk из проводника прямо в окно |
| 🔷 **Иконки из .exe** | Автоматическое извлечение HD-иконок из файлов |
| 🔗 **Поддержка .lnk** | Ярлыки запускаются как обычные программы |
| 👑 **Админ-режим** | Для каждой программы можно включить запуск от администратора |
| 🎨 **Темы оформления** | Тёмная, светлая, авто (подстраивается под Windows) |
| ⏱️ **Автозакрытие** | Настраиваемое время до автоматического завершения |
| 🔔 **Уведомления** | Всплывающие подсказки после запуска всех программ |
| 🔒 **Single Instance** | Повторный запуск показывает сообщение «Уже запущен» |
| 🪟 **Системный трей** | Сворачивается в трей, работает в фоне |
| ⚡ **Автозапуск** | Опция запуска вместе с Windows |

## 🎬 Как это работает

```
Запуск → запуск всех программ → трей (X сек) → автозавершение
                                        ↕
                               Настройки → изменить → Сохранить
```

1. Запускаете `LaunchPad.exe` или `python main.py`
2. LaunchPad запускает все программы из списка (по очереди, с задержкой 1 сек)
3. Сворачивается в системный трей
4. Через заданное время (по умолч. 120 сек) автоматически завершается
5. Чтобы изменить список — откройте «Настройки» из контекстного меню иконки в трее

## 📸 Скриншоты

<table>
  <tr>
    <td><img src="https://github.com/DiscoD3979/LaunchSPad/raw/main/docs/preview-dark.png" alt="Dark Theme" width="400"></td>
    <td><img src="https://github.com/DiscoD3979/LaunchSPad/raw/main/docs/preview-light.png" alt="Light Theme" width="400"></td>
  </tr>
  <tr>
    <td align="center"><b>Тёмная тема</b></td>
    <td align="center"><b>Светлая тема</b></td>
  </tr>
</table>

## 🛠️ Установка

### Вариант 1: Готовый .exe

Скачайте последний релиз со [страницы релизов](https://github.com/DiscoD3979/LaunchSPad/releases).

### Вариант 2: Из исходников

```bash
# Клонируем репозиторий
git clone https://github.com/DiscoD3979/LaunchSPad.git
cd LaunchSPad

# Устанавливаем зависимости
pip install -r requirements.txt

# Запускаем
python main.py

# Сборка в .exe
python build_exe.py
# Результат: dist/LaunchPad.exe
```

## ⚙️ Настройка

Конфигурация хранится в `%APPDATA%\LaunchPad\launchpad.ini`.

```ini
[Settings]
AutoExitSeconds = 120
FirstRun = false
Appearance = auto
Autostart = false
ActiveProfile = Default

[Profile_Default]
count = 2
program_0 = C:\Program Files\Opera\opera.exe
admin_0 = false
program_1 = D:\Telegram\Telegram.exe
admin_1 = false
```

Можно редактировать вручную или через окно настроек.

## 🔧 Требования

- **OS:** Windows 10 / 11
- **Python:** 3.10+ (только для запуска из исходников)
- **Зависимости:** `pystray`, `Pillow`, `customtkinter`, `pywin32`, `tkinterDnD2`

## 📦 Структура проекта

```
LaunchPad/
├── main.py              # Основной код
├── ctk_theme.py         # Тема оформления (из tg-ws-proxy)
├── win32_theme.py       # Определение системной темы
├── requirements.txt     # Зависимости
├── build_exe.py         # Сборка .exe
├── icon.png             # Иконка
├── .gitignore           # Игнорируемые файлы
├── TODO.md              # План развития
└── README.md            # Этот файл
```

## 📜 Лицензия

MIT License. Подробнее — в файле [LICENSE](LICENSE).

---

<div align="center">
  <b>By <a href="https://github.com/DiscoD3979">DiscoD3979</a></b>
  <br><br>
  <a href="https://github.com/DiscoD3979/LaunchSPad">
    <img src="https://img.shields.io/badge/GitHub-100000?style=for-the-badge&logo=github&logoColor=white" alt="GitHub">
  </a>
  <a href="https://github.com/DiscoD3979/LaunchSPad/releases">
    <img src="https://img.shields.io/badge/Download-22C55E?style=for-the-badge&logo=download&logoColor=white" alt="Download">
  </a>
</div>