import os
from pathlib import Path
from shutil import copytree
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts.build_release import NAME, ROOT, SKILL, build_zip, release_notes


class ReleaseTest(unittest.TestCase):
    def test_zip_contains_only_the_standalone_skill_and_license(self) -> None:
        expected = {'LICENSE': ROOT / 'LICENSE', 'SKILL.md': SKILL / 'SKILL.md'}
        for pattern in ('references/*.md', 'scripts/*.py', 'scripts/*.json'):
            for path in SKILL.glob(pattern):
                expected[path.relative_to(SKILL).as_posix()] = path
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'skill.zip'
            build_zip(output)
            with ZipFile(output) as archive:
                self.assertCountEqual(archive.namelist(), [f'{NAME}/{p}' for p in expected])
                for name, source in expected.items():
                    self.assertEqual(archive.read(f'{NAME}/{name}'), source.read_bytes())

    def test_zip_is_reproducible_after_another_checkout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            first, second = Path(tmp) / 'a.zip', Path(tmp) / 'b.zip'
            build_zip(first)
            other = copytree(SKILL, Path(tmp) / NAME)
            for path in other.rglob('*'):
                if path.is_file():
                    os.utime(path, (1700000000, 1700000000))
                    path.chmod(0o600)
            with patch('scripts.build_release.SKILL', other):
                build_zip(second)
            self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_notes_include_only_the_matching_section(self) -> None:
        text = '# 更新履歴\n## 未公開\nA\n## v0.1.0\nB\n### 詳細\nC\n## v0.0.1\nD'
        self.assertEqual(release_notes('v0.1.0', text), 'B\n### 詳細\nC\n')

    def test_invalid_versions_and_missing_empty_or_duplicate_notes_fail(self) -> None:
        for tag in ('v01.0.0', 'v0.1', '0.1.0', 'v0.1.0-beta', 'v1.0.0/x'):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                release_notes(tag, f'## {tag}\n本文')
        for text in ('## v0.1.1\nA', '## v0.1.0\n\n## v0.0.1\nB',
                     '## v0.1.0\nA\n## v0.1.0\nB'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                release_notes('v0.1.0', text)
