"""Модульные тесты (unittest) для консольного файлового менеджера fm.py.

Набор воспроизводит 18 проверок из таблицы 6 пояснительной записки
(раздел 4.2) и запускается без сторонних зависимостей:
    python3 test_fm.py -v
"""

import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fm


class TestFileManager(unittest.TestCase):
    """Проверки основных функций модуля fm.py и краевых сценариев."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()
        self._old_cwd = Path.cwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, self._old_cwd)

        # Базовая структура каталога для тестов.
        (self.root / "sub").mkdir()
        (self.root / "empty").mkdir()
        (self.root / ".hidden_dir").mkdir()

        (self.root / "a.txt").write_bytes(b"A" * 100)
        (self.root / "b.py").write_text("print('hi')\n", encoding="utf-8")
        (self.root / "Report.MD").write_text("# Report\n", encoding="utf-8")
        (self.root / ".DS_Store").write_bytes(b"\x00" * 500)
        (self.root / ".hidden_dir" / "secret.txt").write_text("secret", encoding="utf-8")
        (self.root / "sub" / "report.txt").write_bytes(b"R" * 256)
        (self.root / "sub" / "notes.md").write_text("notes", encoding="utf-8")

        self._symlink_allowed = True
        try:
            os.symlink(self.root / "a.txt", self.root / "sym_a.txt")
            os.symlink(self.root, self.root / "loop_dir", target_is_directory=True)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                raise
            self._symlink_allowed = False
            (self.root / "sym_a.txt").unlink(missing_ok=True)

    def _capture(self, func, *args, **kwargs):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            result = func(*args, **kwargs)
        return result, buf.getvalue()

    def test_01_format_size_units(self) -> None:
        """Перевод 0, 512, 1024, 1536, 1024^2, 1024^3, 2*1024^4 в Б..ТБ."""
        cases = [
            (0, "0 Б"),
            (512, "512 Б"),
            (1024, "1.0 КБ"),
            (1536, "1.5 КБ"),
            (1024**2, "1.0 МБ"),
            (1024**3, "1.0 ГБ"),
            (2 * 1024**4, "2.0 ТБ"),
        ]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(fm.format_size(value), expected)

    def test_02_dir_size_ignores_ds_store_and_symlinks(self) -> None:
        """Пропуск .DS_Store (500 Б), файловой и циклической ссылок."""
        expected = (
            (self.root / "a.txt").stat().st_size
            + (self.root / "b.py").stat().st_size
            + (self.root / "Report.MD").stat().st_size
            + (self.root / ".hidden_dir" / "secret.txt").stat().st_size
            + (self.root / "sub" / "report.txt").stat().st_size
            + (self.root / "sub" / "notes.md").stat().st_size
        )
        self.assertEqual(fm.dir_size(self.root), expected)

    def test_03_dir_size_empty_and_missing(self) -> None:
        """Пустой и отсутствующий каталоги дают 0."""
        self.assertEqual(fm.dir_size(self.root / "empty"), 0)
        self.assertEqual(fm.dir_size(self.root / "does_not_exist"), 0)

    def test_04_dir_show_sorting_and_hidden_filter(self) -> None:
        """Каталоги выше файлов, .hidden_dir скрыт, [SYM ] показан."""
        _, out = self._capture(fm.dir_show, self.root)
        lines = [line for line in out.splitlines() if line.strip().startswith("[")]

        self.assertNotIn(".hidden_dir", out)
        self.assertNotIn(".DS_Store", out)

        # Извлекаем имена и типы в порядке вывода.
        items = [line.strip() for line in lines]
        if self._symlink_allowed:
            self.assertTrue(any("[SYM ]" in item and "sym_a.txt" in item for item in items))
        # Проверяем, что каталог sub идёт выше файлов.
        dir_indices = [i for i, item in enumerate(items) if item.startswith("[DIR ]")]
        file_indices = [i for i, item in enumerate(items) if item.startswith("[FILE]")]
        self.assertTrue(dir_indices)
        self.assertTrue(file_indices)
        self.assertLess(max(dir_indices), min(file_indices))
        # Проверка сортировки файлов без учёта регистра.
        file_names = [items[i].split()[1] for i in file_indices]
        self.assertEqual(file_names, sorted(file_names, key=str.lower))

    def test_05_dir_show_empty_dir(self) -> None:
        """Пустой каталог выводит (пусто)."""
        _, out = self._capture(fm.dir_show, self.root / "empty")
        self.assertIn("(пусто)", out)

    def test_06_dir_cd_valid_and_invalid(self) -> None:
        """Успешный переход, отказ на несуществующем пути и файле."""
        new_dir = fm.dir_cd(self.root, "sub")
        self.assertEqual(new_dir, (self.root / "sub").resolve())

        same_missing, out_missing = self._capture(fm.dir_cd, self.root, "no_such_dir")
        self.assertEqual(same_missing, self.root)
        self.assertIn("Каталог не найден", out_missing)

        same_file, out_file = self._capture(fm.dir_cd, self.root, "a.txt")
        self.assertEqual(same_file, self.root)
        self.assertIn("Это не каталог", out_file)

    def test_07_copy_file_and_dir(self) -> None:
        """Копирование файла в каталог и рекурсивное копирование папки."""
        fm.copy_move(self.root / "a.txt", self.root / "empty", move=False)
        copied_file = self.root / "empty" / "a.txt"
        self.assertTrue(copied_file.is_file())
        self.assertEqual(copied_file.read_bytes(), b"A" * 100)

        dst_dir = self.root / "sub_copy"
        fm.copy_move(self.root / "sub", dst_dir, move=False)
        self.assertTrue((dst_dir / "report.txt").is_file())
        self.assertTrue((dst_dir / "notes.md").is_file())

    def test_08_copy_dir_into_existing_dir(self) -> None:
        """Копирование каталога sub внутрь существующего empty."""
        fm.copy_move(self.root / "sub", self.root / "empty", move=False)
        nested = self.root / "empty" / "sub"
        self.assertTrue(nested.is_dir())
        self.assertTrue((nested / "report.txt").is_file())
        self.assertTrue((nested / "notes.md").is_file())

    def test_09_copy_symlink_preserves_link(self) -> None:
        """Копия sym_a.txt остаётся ссылкой с тем же адресом."""
        if not self._symlink_allowed:
            self.skipTest("Windows: no permission to create symbolic links")
        dst = self.root / "sym_copy.txt"
        fm.copy_move(self.root / "sym_a.txt", dst, move=False)
        self.assertTrue(dst.is_symlink())
        self.assertEqual(os.readlink(dst), os.readlink(self.root / "sym_a.txt"))

    def test_10_move_file_into_dir(self) -> None:
        """Перенос b.py в empty: источник удалён, копия создана."""
        src = self.root / "b.py"
        original_text = src.read_text(encoding="utf-8")
        fm.copy_move(src, self.root / "empty", move=True)
        self.assertFalse(src.exists())
        moved = self.root / "empty" / "b.py"
        self.assertTrue(moved.is_file())
        self.assertEqual(moved.read_text(encoding="utf-8"), original_text)

    def test_11_copy_move_missing_source(self) -> None:
        """Сообщение «Источник не найден» без исключения."""
        missing = self.root / "ghost.txt"
        _, out_copy = self._capture(fm.copy_move, missing, self.root / "empty", False)
        _, out_move = self._capture(fm.copy_move, missing, self.root / "empty", True)
        self.assertIn("Источник не найден", out_copy)
        self.assertIn("Источник не найден", out_move)

    def test_12_item_delete_file_dir_symlink(self) -> None:
        """Удаление ссылки (оригинал цел), файла и непустого каталога."""
        if self._symlink_allowed:
            fm.item_delete(self.root / "sym_a.txt")
            self.assertFalse((self.root / "sym_a.txt").is_symlink())
            self.assertTrue((self.root / "a.txt").is_file())

        fm.item_delete(self.root / "a.txt")
        self.assertFalse((self.root / "a.txt").exists())

        fm.item_delete(self.root / "sub")
        self.assertFalse((self.root / "sub").exists())

    def test_13_item_delete_protects_root_and_cwd(self) -> None:
        """Два отказа при попытке удалить / и Path.cwd()."""
        with patch.object(fm.shutil, "rmtree") as remove_tree:
            _, out_root = self._capture(fm.item_delete, Path(self.root.anchor))
            _, out_cwd = self._capture(fm.item_delete, Path.cwd())
            remove_tree.assert_not_called()
        self.assertIn("Операция запрещена", out_root)
        self.assertIn("Операция запрещена", out_cwd)
        self.assertTrue(self.root.exists())

    def test_14_item_search_by_name_and_ext(self) -> None:
        """Поиск без регистра REP, фильтр {"txt", ".md"}, пропуск скрытых."""
        by_name = fm.item_search(self.root, query="REP")
        names = {p.name for p in by_name}
        self.assertEqual(names, {"Report.MD", "report.txt"})

        by_ext = fm.item_search(self.root, ext={"txt", ".md"})
        ext_names = {p.name for p in by_ext}
        # os.walk включает файловые симлинки в filenames, is_dir() == False,
        # поэтому sym_a.txt попадает в выборку по расширению .txt.
        expected = {"a.txt", "Report.MD", "notes.md", "report.txt"}
        if self._symlink_allowed:
            expected.add("sym_a.txt")
        self.assertEqual(ext_names, expected)
        self.assertFalse(any(".hidden_dir" in str(p) for p in by_ext))
        self.assertNotIn(".DS_Store", ext_names)

    def test_15_item_search_empty_filter_and_bad_root(self) -> None:
        """Пустой фильтр скрывает .hidden_dir; неверный корень даёт []."""
        all_visible = fm.item_search(self.root)
        self.assertTrue(all_visible)
        self.assertFalse(any(".hidden_dir" in p.parts for p in all_visible))
        self.assertFalse(any(p.name == ".DS_Store" for p in all_visible))

        missing_res, out_missing = self._capture(
            fm.item_search, self.root / "missing_root"
        )
        self.assertEqual(missing_res, [])
        self.assertIn("Каталог не найден", out_missing)

    def test_16_file_open_dispatch_platforms(self) -> None:
        """Проверка вызовов xdg-open, open, os.startfile через mock."""
        target = self.root / "a.txt"
        resolved = str(target.resolve())

        with patch.object(sys, "platform", "linux"), patch.object(
            fm.subprocess, "run"
        ) as mock_run:
            fm.file_open(target)
            mock_run.assert_called_once_with(["xdg-open", resolved], check=True)

        with patch.object(sys, "platform", "darwin"), patch.object(
            fm.subprocess, "run"
        ) as mock_run:
            fm.file_open(target)
            mock_run.assert_called_once_with(["open", resolved], check=True)

        with patch.object(sys, "platform", "win32"), patch.object(
            fm.os, "startfile", create=True
        ) as mock_start:
            fm.file_open(target)
            mock_start.assert_called_once_with(resolved)

    def test_17_file_open_rejects_dir_and_missing(self) -> None:
        """Отказ открывать каталог и несуществующий файл."""
        _, out_dir = self._capture(fm.file_open, self.root / "sub")
        _, out_missing = self._capture(fm.file_open, self.root / "missing.txt")
        self.assertIn("Это каталог, а не файл", out_dir)
        self.assertIn("Файл не найден", out_missing)

    def test_18_resolve_target_relative_abs_tilde(self) -> None:
        """Нормализация относительного пути, /tmp и ~."""
        self.assertEqual(
            fm._resolve_target(self.root, "sub/report.txt"),
            self.root / "sub" / "report.txt",
        )
        absolute = Path(self.root.anchor) / "tmp"
        self.assertEqual(fm._resolve_target(self.root, str(absolute)), absolute)
        self.assertEqual(
            fm._resolve_target(self.root, "~/notes.txt"),
            Path("~/notes.txt").expanduser(),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
