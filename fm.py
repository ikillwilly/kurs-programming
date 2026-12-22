"""Консольный файловый менеджер на стандартной библиотеке Python.

Поддерживает навигацию по каталогам, расчёт размеров, копирование, перемещение,
удаление, рекурсивный поиск, открытие файлов штатными средствами ОС и запись
журнала операций в fm.log.
"""

import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

LOG_FILE = Path("fm.log")
IGNORED = (".DS_Store",)

logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    encoding="utf-8",
    format="%(asctime)s [%(levelname)s] %(message)s",
)


def dir_size(path: Path) -> int:
    """Возвращает суммарный размер каталога в байтах без учёта симлинков."""
    size = 0
    try:
        for entry in path.iterdir():
            # Пропускаем служебные файлы и символические ссылки во избежание циклов.
            if entry.name in IGNORED or entry.is_symlink():
                continue
            try:
                if entry.is_file():
                    size += entry.stat().st_size
                elif entry.is_dir():
                    size += dir_size(entry)
            except OSError:
                continue
    except OSError:
        return 0
    return size


def format_size(num: int) -> str:
    """Переводит размер в байтах в читаемую строку (Б, КБ, МБ, ГБ, ТБ)."""
    value = float(num)
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if value < 1024 or unit == "ТБ":
            if unit == "Б":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{num} Б"


def dir_show(path: Path) -> None:
    """Выводит отсортированный список видимых элементов указанного каталога."""
    try:
        entries = list(path.iterdir())
    except OSError as exc:
        logging.error("Ошибка чтения каталога %s: %s", path, exc)
        print(f"Не удалось прочитать каталог: {exc}")
        return

    # Скрытые объекты и системные файлы не отображаем в основном списке.
    entries = [
        entry
        for entry in entries
        if not entry.name.startswith(".") and entry.name not in IGNORED
    ]
    # Сначала каталоги, затем файлы, оба блока — по алфавиту без учёта регистра.
    entries.sort(key=lambda entry: (not entry.is_dir(), entry.name.lower()))

    print(f"\nКаталог: {path.resolve()}")
    if not entries:
        print("  (пусто)")
        return

    for entry in entries:
        try:
            if entry.is_symlink():
                kind = "SYM"
                size_str = "-"
            elif entry.is_dir():
                kind = "DIR"
                size_str = format_size(dir_size(entry))
            else:
                kind = "FILE"
                size_str = format_size(entry.stat().st_size)
        except OSError:
            kind = "ERR"
            size_str = "-"
        print(f"  [{kind:<4}] {entry.name:<32} {size_str:>10}")


def dir_cd(current: Path, target: str) -> Path:
    """Переходит в каталог target относительно current и возвращает новый путь."""
    expanded = Path(target).expanduser()
    candidate = expanded if expanded.is_absolute() else current / expanded
    try:
        resolved = candidate.resolve()
    except OSError as exc:
        logging.error("Ошибка разрешения пути %s: %s", candidate, exc)
        print(f"Некорректный путь: {exc}")
        return current

    if not resolved.exists():
        print(f"Каталог не найден: {resolved}")
        return current
    if not resolved.is_dir():
        print(f"Это не каталог: {resolved}")
        return current

    logging.info("CD %s -> %s", current, resolved)
    return resolved


def copy_move(src: Path, dst: Path, move: bool = False) -> None:
    """Копирует или перемещает объект, создавая новое имя при совпадении."""
    if not src.exists() and not src.is_symlink():
        print(f"Источник не найден: {src}")
        return
    # Если назначение — существующий каталог, помещаем объект внутрь него.
    target = dst / src.name if dst.exists() and dst.is_dir() else dst
    # Проверяем, существует ли объект с таким именем.
    if target.exists() or target.is_symlink():
        if src.is_dir():
            stem = target.name
            suffix = ""
        else:
            stem = target.stem
            suffix = target.suffix
        counter = 1
        while True:
            new_name = f"{stem} ({counter}){suffix}"
            new_target = target.with_name(new_name)
            if not new_target.exists() and not new_target.is_symlink():
                target = new_target
                break
            counter += 1
    try:
        if move:
            shutil.move(str(src), str(target))
            logging.info("MOVE %s -> %s", src, target)
        else:
            if src.is_symlink():
                os.symlink(os.readlink(src), target)
            elif src.is_dir():
                shutil.copytree(src, target, symlinks=True)
            else:
                shutil.copy2(src, target)
            logging.info("COPY %s -> %s", src, target)
        print(f"Операция успешно выполнена: {target.name}")
    except (OSError, shutil.Error) as exc:
        logging.error("Ошибка операции %s -> %s: %s", src, target, exc)
        print(f"Не удалось выполнить операцию: {exc}")


def item_delete(target: Path) -> None:
    """Удаляет файл, символическую ссылку или каталог с защитой от критичных путей."""
    try:
        resolved = target.resolve()
    except OSError:
        resolved = target

    if resolved.parent == resolved or resolved == Path.cwd().resolve():
        print("Операция запрещена: нельзя удалить корневой или текущий каталог.")
        return

    if not target.exists() and not target.is_symlink():
        print(f"Объект не найден: {target}")
        return

    try:
        if target.is_symlink() or target.is_file():
            target.unlink()
        elif target.is_dir():
            shutil.rmtree(target)
        logging.info("DELETE %s", target)
    except OSError as exc:
        logging.error("Ошибка удаления %s: %s", target, exc)
        print(f"Не удалось удалить объект: {exc}")


def file_open(target: Path) -> None:
    """Открывает файл стандартным приложением операционной системы."""
    if not target.exists():
        print(f"Файл не найден: {target}")
        return
    if target.is_dir():
        print(f"Это каталог, а не файл: {target}")
        return

    resolved = target.resolve()
    try:
        if sys.platform == "darwin":
            subprocess.run(["open", str(resolved)], check=True)
        elif sys.platform.startswith("win"):
            os.startfile(str(resolved))
        else:
            subprocess.run(["xdg-open", str(resolved)], check=True)
        logging.info("OPEN_SYSTEM %s", resolved)
    except (OSError, subprocess.SubprocessError) as exc:
        logging.error("Ошибка открытия файла %s: %s", resolved, exc)
        print(f"Не удалось открыть файл: {exc}")


def item_search(
    current: Path,
    query: str = "",
    ext: set[str] | None = None,
) -> list[Path]:
    """Выполняет рекурсивный поиск объектов по подстроке имени и расширениям."""
    root = current.resolve()
    if not root.exists():
        print(f"Каталог не найден: {root}")
        return []
    if not root.is_dir():
        print(f"Это не каталог: {root}")
        return []

    needle = query.strip().lower()
    normalized_ext = {
        e.lower() if e.startswith(".") else f".{e.lower()}"
        for e in (ext or set())
        if e.strip()
    }
    matches: list[Path] = []

    def on_walk_error(exc: OSError) -> None:
        """Логирует ошибки доступа при обходе подкаталогов."""
        logging.error("Ошибка обхода при поиске %s: %s", exc.filename, exc)

    try:
        for dirpath, dirnames, filenames in os.walk(root, onerror=on_walk_error):
            # Изменяем dirnames на месте, чтобы os.walk не заходил в скрытые папки.
            dirnames[:] = [
                d for d in dirnames if not d.startswith(".") and d not in IGNORED
            ]
            dirnames.sort(key=str.lower)
            current_dir = Path(dirpath)
            visible_files = sorted(
                (f for f in filenames if not f.startswith(".") and f not in IGNORED),
                key=str.lower,
            )
            for name in [*dirnames, *visible_files]:
                item_path = current_dir / name
                name_matches = not needle or needle in name.lower()
                if normalized_ext:
                    # Фильтр по расширению применяется только к файлам.
                    if item_path.is_dir():
                        continue
                    ext_matches = item_path.suffix.lower() in normalized_ext
                else:
                    ext_matches = True
                if name_matches and ext_matches:
                    matches.append(item_path)
    except OSError as exc:
        logging.error("Ошибка поиска в %s: %s", root, exc)
        print(f"Не удалось выполнить поиск: {exc}")

    logging.info(
        "SEARCH root=%s query=%r ext=%s found=%d",
        root,
        query,
        sorted(normalized_ext),
        len(matches),
    )
    return matches


def _resolve_target(current: Path, raw_path: str) -> Path:
    """Раскрывает ~ и приводит относительный путь к виду относительно current."""
    expanded = Path(raw_path).expanduser()
    return expanded if expanded.is_absolute() else current / expanded


def main() -> None:
    """Запускает интерактивный цикл CLI и диспетчер команд."""
    logging.info("START fm")
    # Словарь позволяет локальным обработчикам обновлять каталог без global.
    state: dict[str, Path] = {"current": Path.cwd().resolve()}

    def cmd_list() -> None:
        dir_show(state["current"])

    def cmd_cd() -> None:
        target = input("Каталог назначения: ").strip()
        if not target:
            print("Путь не задан.")
            return
        state["current"] = dir_cd(state["current"], target)

    def cmd_copy() -> None:
        src_raw = input("Выберите объект для копирования: ").strip()
        dst_raw = input("Выберите каталог назначения: ").strip()
        if not src_raw or not dst_raw:
            print("Укажите объект для копирования и назначение.")
            return
        copy_move(
            _resolve_target(state["current"], src_raw),
            _resolve_target(state["current"], dst_raw),
            move=False,
        )

    def cmd_move() -> None:
        src_raw = input("Выберите объект для перемещения: ").strip()
        dst_raw = input("Выберите каталог назначения: ").strip()
        if not src_raw or not dst_raw:
            print("Укажите объект для перемещения и назначение.")
            return
        copy_move(
            _resolve_target(state["current"], src_raw),
            _resolve_target(state["current"], dst_raw),
            move=True,
        )

    def cmd_delete() -> None:
        target_raw = input("Выберите объект для удаления: ").strip()
        if not target_raw:
            print("Объект для удаления не задан.")
            return
        target = _resolve_target(state["current"], target_raw)
        confirm = input(f"Удалить {target}? [y/N]: ").strip().lower()
        if confirm not in {"y", "yes", "д", "да"}:
            print("Удаление отменено.")
            return
        item_delete(target)

    def cmd_search() -> None:
        query = input("Введите имя объекта для поиска (или оставьте пустым): ").strip()
        ext_raw = input("Введите расширение (или оставьте пустым): ").strip()
        ext = {part.strip() for part in ext_raw.split(",") if part.strip()} or None
        results = item_search(state["current"], query, ext)
        if not results:
            print("Совпадений не найдено.")
            return
        print(f"\nНайдено объектов: {len(results)}")
        for item in results:
            print(f"  {item}")

    def cmd_open() -> None:
        target_raw = input("Выберите файл для открытия: ").strip()
        if not target_raw:
            print("Файл для открытия не задан.")
            return
        file_open(_resolve_target(state["current"], target_raw))

    actions = {
        "1": cmd_list,
        "2": cmd_cd,
        "3": cmd_copy,
        "4": cmd_move,
        "5": cmd_delete,
        "6": cmd_search,
        "7": cmd_open,
    }

    menu = (
        "\nКоманды:\n"
        "  1 - список каталога\n"
        "  2 - перейти в каталог\n"
        "  3 - копировать\n"
        "  4 - переместить\n"
        "  5 - удалить\n"
        "  6 - поиск\n"
        "  7 - открыть файл\n"
        "  0 - выход"
    )

    while True:
        print(menu)
        print(f"Текущий каталог: {state['current']}")
        try:
            choice = input("Выберите команду: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nВыход.")
            logging.info("EXIT by interrupt")
            break
        if choice == "0":
            logging.info("EXIT")
            break
        handler = actions.get(choice)
        if handler is None:
            print("Неизвестная команда.")
            continue
        try:
            handler()
        except Exception as exc:
            logging.exception("Необработанная ошибка команды %s: %s", choice, exc)
            print(f"Ошибка выполнения команды: {exc}")


if __name__ == "__main__":
    main()
