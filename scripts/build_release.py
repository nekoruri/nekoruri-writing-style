"""Build a standalone skill ZIP and release notes using Python 3.12+."""

import argparse
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
NAME = 'nekoruri-writing-style'
SKILL = ROOT / 'skills' / NAME
VERSION = r'v(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}'
FILES = (
    'SKILL.md',
    'references/layer1-correctness.md',
    'references/layer2-readability.md',
    'references/layer3-nekoruri-voice.md',
    'references/media-profiles.md',
    'scripts/style_tool.py',
    'scripts/rules.json',
)


def release_notes(tag: str, changelog: str) -> str:
    if not re.fullmatch(VERSION, tag):
        raise ValueError(f'タグは vMAJOR.MINOR.PATCH で指定してください: {tag!r}')
    sections = re.split(r'^## +(.+)$', changelog, flags=re.MULTILINE)
    matches = [body.strip() for heading, body in zip(sections[1::2], sections[2::2])
               if heading.strip() == tag]
    if len(matches) != 1 or not matches[0]:
        raise ValueError(f'CHANGELOG.md に本文のある「## {tag}」が1件必要です')
    return matches[0] + '\n'


def build_zip(output: Path) -> None:
    # 配布対象を明示し、キャッシュや手元の個人ルールを混入させない。
    # 再実行時も同じバイト列にする。ZipInfo の既定時刻と無圧縮形式を使い、
    # チェックアウト時刻、umask、圧縮ライブラリの違いを持ち込まない。
    with ZipFile(output, 'w') as archive:
        for path in ('LICENSE', *FILES):
            source = ROOT / path if path == 'LICENSE' else SKILL / path
            entry = ZipInfo(f'{NAME}/{path}')
            entry.create_system = 3  # Unix
            entry.external_attr = (0o100755 if path == 'scripts/style_tool.py' else 0o100644) << 16
            archive.writestr(entry, source.read_bytes())

    with tempfile.TemporaryDirectory() as tmp:
        with ZipFile(output) as archive:
            archive.extractall(tmp)
        tool = Path(tmp) / NAME / 'scripts/style_tool.py'
        subprocess.run(
            [sys.executable, '-I', str(tool), 'self-test',
             '--user-rules', str(Path(tmp) / 'no-user-rules.json')],
            cwd=tmp, check=True,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tag')
    parser.add_argument('--output', type=Path, default=ROOT / 'dist')
    args = parser.parse_args()
    notes = release_notes(args.tag, (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8'))
    args.output.mkdir(parents=True, exist_ok=True)
    build_zip(args.output / f'{NAME}-{args.tag}.zip')
    (args.output / 'release-notes.md').write_text(notes, encoding='utf-8')


if __name__ == '__main__':
    main()
