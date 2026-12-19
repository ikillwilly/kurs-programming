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

def main() -> None:
    logging.info("START fm")
    print("fm")

if __name__ == "__main__":
    main()