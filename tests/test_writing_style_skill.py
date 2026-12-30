from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / 'skills' / 'nekoruri-writing-style'
TOOL_SCRIPT = SKILL_DIR / 'scripts' / 'style_tool.py'
RULES_FILE = SKILL_DIR / 'scripts' / 'rules.json'


def _load_tool():
    spec = importlib.util.spec_from_file_location('style_tool', TOOL_SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules['style_tool'] = mod
    spec.loader.exec_module(mod)
    return mod


class WritingStyleSkillTest(unittest.TestCase):
    def setUp(self) -> None:
        self.mod = _load_tool()
        self.config = self.mod.load_config(RULES_FILE, None)

    def test_skill_frontmatter_and_relative_links_resolve(self) -> None:
        skill_md = SKILL_DIR / 'SKILL.md'
        text = skill_md.read_text(encoding='utf-8')
        self.assertTrue(text.startswith('---\nname: nekoruri-writing-style\ndescription:'))

        md_files = [
            skill_md,
            *sorted((SKILL_DIR / 'references').glob('*.md')),
        ]
        self.assertEqual(len(md_files), 5)
        for md_path in md_files:
            content = md_path.read_text(encoding='utf-8')
            for link in re.findall(r'\]\(([^)]+)\)', content):
                if link.startswith(('http://', 'https://', '#')):
                    continue
                target = (md_path.parent / link.split('#')[0]).resolve()
                with self.subTest(source=md_path.name, link=link):
                    self.assertTrue(
                        target.is_relative_to(SKILL_DIR) and target.exists(),
                        f'Broken or out-of-skill link: {md_path} -> {link}',
                    )

    def test_all_bundled_rules_pass_self_test(self) -> None:
        tested, failures = self.mod.run_self_test(self.config)
        self.assertGreaterEqual(tested, 28)
        self.assertEqual(failures, [])

    def test_media_profile_switches_bold_label_and_heading_colon(self) -> None:
        doc = (
            '## 1.2 設定項目：タイムアウトと再試行\n\n'
            '- **timeout**: リクエストの最大待機秒数です。\n'
            '- **retries**: 失敗時の最大再試行回数です。\n'
        )
        res_book = self.mod.analyze_text(doc, self.config, profile='book')
        book_rules = {f['rule_id'] for f in res_book['findings']}
        self.assertIn('media-book-heading-colon', book_rules)
        self.assertIn('l2-bold-label-list', book_rules)

        res_article = self.mod.analyze_text(doc, self.config, profile='article')
        article_rules = {f['rule_id'] for f in res_article['findings']}
        self.assertNotIn('media-book-heading-colon', article_rules)
        self.assertIn('l2-bold-label-list', article_rules)

        res_ref = self.mod.analyze_text(doc, self.config, profile='reference')
        ref_rules = {f['rule_id'] for f in res_ref['findings']}
        self.assertNotIn('media-book-heading-colon', ref_rules)
        self.assertNotIn('l2-bold-label-list', ref_rules)

    def test_frontmatter_fences_inline_code_and_urls_are_masked_preserving_lines(self) -> None:
        doc = '\n'.join([
            '---',
            'title: "MEMOOKIBA: 3つのテスト"',
            '---',
            '',
            '```python',
            '# コード内の 1つ や MEMOOKIBA や でしょう。 は無視する',
            '```',
            '',
            'インラインコードの `1つ` や `MEMOOKIBA` と [公式](https://example.com/MEMOOKIBA:1つ) は無視します。',
            'しかし10行目でこれが効くでしょう。',
        ])
        res = self.mod.analyze_text(doc, self.config, profile='book')
        rule_ids = [f['rule_id'] for f in res['findings']]
        self.assertIn('l2-colloq-kiku', rule_ids)
        self.assertIn('l3-forbidden-ending', rule_ids)
        self.assertNotIn('notation-tsu-count', rule_ids)
        self.assertNotIn('notation-memookiba-romaji', rule_ids)
        for finding in res['findings']:
            self.assertEqual(finding['line'], 10)

    def test_quote_zenn_containers_standalone_urls_and_parallel_interrogatives(self) -> None:
        doc = '\n'.join([
            ':::message',
            '補足メッセージです。',
            ':::',
            '',
            'https://nekoruri.dev/publications/agent-serverless/',
            '',
            '> ■ 最初の一手',
            '>',
            '> あなたのエージェントのAPIキーを確認してください。',
            '',
            '「誰が、何を、誰に代理させたか」を記録から確かめます。',
        ])
        res = self.mod.analyze_text(doc, self.config, profile='article')
        self.assertEqual(res['findings'], [])
        self.assertEqual(res['observations']['plain_ending_count'], 0)

    def test_diff_detects_added_facts_semantic_shifts_and_only_new_candidates(self) -> None:
        before = (
            '既存の文ではキャッシュが効く場合があります。\n\n'
            '待機時間が10秒以上のリクエストは失敗する可能性があります。\n'
        )
        after = (
            '既存の文ではキャッシュが効く場合があります。\n\n'
            '待機時間が10秒を超えるリクエストはFirecracker上で99%失敗するでしょう。\n'
        )
        diff_res = self.mod.compare_texts(before, after, self.config, profile='article')

        # 1行目の「効く」は推敲前から同じ文にあるため new_findings に出ず、2段落目の「でしょう。」だけが出る
        new_rule_ids = [f['rule_id'] for f in diff_res['new_findings']]
        self.assertEqual(new_rule_ids, ['l3-forbidden-ending'])

        added_toks = {item['token'] for item in diff_res['added_tokens']}
        self.assertIn('Firecracker', added_toks)
        self.assertIn('99%', added_toks)

        shifts = {s['label']: (s['before'], s['after']) for s in diff_res['semantic_shifts']}
        self.assertEqual(shifts.get('以上'), (1, 0))
        self.assertEqual(shifts.get('超える'), (0, 1))
        self.assertEqual(shifts.get('可能性'), (1, 0))

    def test_add_rule_validates_hit_ok_before_saving(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            user_rules = Path(tmp) / 'user_rules.json'

            # 壊れたルール（ok例にも当たってしまう）は保存を拒否して終了コード1を返す
            bad_code = self.mod.main([
                'add-rule',
                '--user-rules', str(user_rules),
                '--id', 'user-bad-rule',
                '--title', '誤爆するテストルール',
                '--pattern', 'テスト',
                '--question', '問い',
                '--hit', 'これはテストです。',
                '--ok', 'これもテストなので誤爆します。',
            ])
            self.assertEqual(bad_code, 1)
            self.assertFalse(user_rules.exists())

            # 正しいルールは保存され、check と self-test で機能する
            good_code = self.mod.main([
                'add-rule',
                '--user-rules', str(user_rules),
                '--id', 'user-funi-ochiru',
                '--title', '気取った言い回し「腑に落ちる」',
                '--layer', 'layer2',
                '--pattern', '腑に落ち',
                '--question', '「納得した」「理由が分かった」で書けますか。',
                '--hit', 'ようやく理由が腑に落ちました。',
                '--ok', 'ようやく理由が分かりました。',
            ])
            self.assertEqual(good_code, 0)
            self.assertTrue(user_rules.is_file())

            st_code = self.mod.main(['self-test', '--user-rules', str(user_rules)])
            self.assertEqual(st_code, 0)

            merged = self.mod.load_config(RULES_FILE, user_rules)
            res = self.mod.analyze_text('ようやく理由が腑に落ちました。', merged, profile='article')
            self.assertEqual([f['rule_id'] for f in res['findings']], ['user-funi-ochiru'])

    def test_standalone_copied_skill_runs_in_isolated_python(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            copied_skill = Path(tmp) / 'nekoruri-writing-style'
            shutil.copytree(SKILL_DIR, copied_skill)
            copied_tool = copied_skill / 'scripts' / 'style_tool.py'

            proc_st = subprocess.run(
                [sys.executable, '-I', str(copied_tool), 'self-test'],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_st.returncode, 0, msg=proc_st.stderr)
            self.assertIn('OK:', proc_st.stdout)

            proc_chk = subprocess.run(
                [sys.executable, '-I', str(copied_tool), 'check', '-', '--profile', 'article', '--format', 'json'],
                input='本節ではキャッシュの仕組みについて見ていきます。\n',
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_chk.returncode, 0, msg=proc_chk.stderr)
            payload = json.loads(proc_chk.stdout)
            self.assertEqual(payload['findings'][0]['rule_id'], 'l2-doc-narration')


if __name__ == '__main__':
    unittest.main()
