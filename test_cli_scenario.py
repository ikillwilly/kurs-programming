"""Интерактивный тестовый прогон fm.py (раздел 4.3 пояснительной записки).

Создаёт временное дерево каталогов, отправляет последовательность команд в stdin,
проверяет код возврата, вывод stdout/stderr и содержимое журнала fm.log.

Запуск рядом с fm.py:
    python3 test_cli_scenario.py
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path


def run_scenario() -> None:
    fm_path = Path(__file__).resolve().parent / "fm.py"
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "workspace"
        work.mkdir()
        (work / "docs").mkdir()
        (work / "docs" / "report.txt").write_bytes(b"A" * 2048)
        (work / "docs" / "notes.md").write_text(
            "# Заметки\nПроверка поиска\n", encoding="utf-8"
        )
        (work / "docs" / "notes.py").write_text("print('hello')\n", encoding="utf-8")
        (work / "docs" / ".hidden.txt").write_text("secret", encoding="utf-8")
        (work / "docs" / ".DS_Store").write_bytes(b"\x00" * 16)
        (work / "archive").mkdir()
        (work / "empty_dir").mkdir()
        (work / "readme.txt").write_bytes(b"B" * 512)
        (work / "data.csv").write_bytes(b"x,y\n1,2\n" * 200)
        (work / "temp.tmp").write_bytes(b"tmp")
        (work / ".git").mkdir()
        (work / ".git" / "config").write_text("[core]\n", encoding="utf-8")
        os.symlink(work / "readme.txt", work / "link_readme.txt")
        os.symlink(work, work / "loop_link")

        commands = "\n".join(
            [
                "1",                        # просмотр workspace
                "2", "docs",                # переход в docs
                "1",                        # просмотр docs
                "2", "..",                  # возврат в workspace
                "6", "note", "",            # поиск по подстроке note
                "6", "", "txt,py",          # поиск по расширениям txt,py
                "3", "readme.txt", "archive",  # копирование readme.txt в archive
                "4", "temp.tmp", "archive",    # перенос temp.tmp в archive
                "5", "archive/temp.tmp", "n",  # отмена удаления
                "5", "archive/temp.tmp", "y",  # подтверждение удаления
                "9",                        # неизвестная команда
                "0",                        # выход
            ]
        ) + "\n"

        proc = subprocess.run(
            [sys.executable, str(fm_path)],
            input=commands,
            text=True,
            capture_output=True,
            cwd=work,
            encoding="utf-8",
            check=False,
        )

        log_text = (work / "fm.log").read_text(encoding="utf-8")
        assert proc.returncode == 0, f"Неожиданный код возврата: {proc.returncode}"
        assert proc.stderr == "", f"stderr не пуст: {proc.stderr}"
        assert "Найдено объектов: 2" in proc.stdout
        assert "Найдено объектов: 4" in proc.stdout
        assert "Удаление отменено." in proc.stdout
        assert "Неизвестная команда." in proc.stdout
        assert (work / "archive" / "readme.txt").is_file()
        assert (work / "readme.txt").is_file()
        assert not (work / "temp.tmp").exists()
        assert not (work / "archive" / "temp.tmp").exists()
        assert log_text.count("[INFO] DELETE ") == 1

        print("Интерактивный сценарий пройден (rc=0, stderr пуст).")
        print("--- STDOUT ---")
        print(proc.stdout)
        print("--- fm.log ---")
        print(log_text.strip())


if __name__ == "__main__":
    run_scenario()
