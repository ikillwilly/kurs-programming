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
    size = 0
    try:
        for entry in path.iterdir():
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
    value = float(num)
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if value < 1024 or unit == "ТБ":
            if unit == "Б":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{num} Б"

def dir_show(path: Path) -> None:
    try:
        entries = list(path.iterdir())
    except OSError as exc:
        logging.error("Ошибка чтения каталога %s: %s", path, exc)
        print(f"Не удалось прочитать каталог: {exc}")
        return
    entries = [
        entry
        for entry in entries
        if not entry.name.startswith(".") and entry.name not in IGNORED
    ]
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

def main() -> None:
    logging.info("START fm")
    print("fm")

if __name__ == "__main__":
    main()