#!/usr/bin/env python3
"""Deterministic style candidate, notation, and semantic-diff helper for nekoruri-writing-style.

This CLI intentionally does not grade or fail manuscripts on candidate counts.
It surfaces reading locations, guiding questions, and before/after semantic or
factual shifts using Python 3.12+ standard library modules only.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import sys
from typing import Any
import unicodedata

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_RULES_PATH = SCRIPT_DIR / 'rules.json'
USER_RULES_ENV = 'NEKORURI_WRITING_STYLE_USER_RULES'
DEFAULT_USER_RULES_PATH = Path.home() / '.config' / 'nekoruri-writing-style' / 'user_rules.json'

FENCE_RE = re.compile(r'^ {0,3}(`{3,}|~{3,})(.*)$')
LIST_ITEM_RE = re.compile(r'^\s*(?:[-*+]|[0-9]+\.)\s+')
TABLE_SEP_RE = re.compile(r'^\|\s*[:\-| ]+\|\s*$')
FOOTNOTE_RE = re.compile(r'^\[\^[^\]]+\]:')
INLINE_CODE_RE = re.compile(r'`[^`\n]+`')
MD_LINK_URL_RE = re.compile(r'(\]\()([^)\n]+)(\))')
BARE_URL_RE = re.compile(r'https?://[^\s)）>\]」』]+')
HTML_COMMENT_RE = re.compile(r'<!--.*?-->')

WRAPPED_SENTENCE_RE = re.compile(r'[^。!?！？]+[。!?！？]*')
LINE_SENTENCE_RE = re.compile(r'[^。!?！？\n]+[。!?！？]*')

# 「置き換える」「置き場」「取り置く」「据え置く」等の複合語を除外して「置く」を拾う
OKU_RE = re.compile(r'(?<![一-龥])(?<!取り)(?<!据え)置(?:か|き|く|け|こ|い)(?!き?換|場|去|忘|方|直)')
OKU_OBJECT_RE = re.compile(
    r'([一-龥ァ-ヶーA-Za-z0-9`]+(?:(?:(?![にへでがはをも])[ぁ-ん]){1,2}[一-龥ァ-ヶー]+)*[ぁ-ん]{0,2}?)'
    r'(?:だけ|のみ|まで)?を(?:[、\s]*(?:ここに|そこに|先に|まず|ひとつ|一つ|一度|あえて))?$'
)
OKU_LOCATED_RE = re.compile(r'[一-龥ァ-ヶーA-Za-z0-9`〕)](?:に|へ)(?!の)(?:は|も)?[^。]{0,40}を$')
OKU_MODIFIED_RE = re.compile(r'(?:た|ている|てある)?([一-龥ァ-ヶー]{1,6})')

# 短い文頭主題「〜は、」と短い目的語「〜を、」
SHORT_TOPIC_COMMA_RE = re.compile(
    r'(?:^|[。！？!?]\s*|(?:^\s*(?:[-*+]|[0-9]+\.)\s+))'
    r'([一-龥ァ-ヶーA-Za-z0-9]{1,5}|[ぁ-ん]{2,5})(は|も)、'
)
TOPIC_CLAUSE_SUFFIXES = ('場合', 'とき', '時', 'あと', '後', 'まえ', '前', 'ため', 'うち', 'あいだ', '間', '点', '方')
SHORT_OBJECT_COMMA_RE = re.compile(
    r'(?:^|[。、！？!?\s])([一-龥ァ-ヶーA-Za-z0-9]{1,8}(?:の[一-龥ァ-ヶーA-Za-z0-9]{1,6})?)を、(?!「|『)'
)

BOLD_LABEL_LIST_RE = re.compile(r'^(\s*(?:[-*+]|[0-9]+\.)\s+)(\*\*[^*\n]+\*\*\s*(?:[:：]|[-—–―]+\s+))')

# 反復密度・文末観測用
NEG_CONTRAST_RE = re.compile(r'(?:の)?では(?:なく|ありません)|でも(?:なく|ありません)')
NEG_DENSE_MARKER_RE = re.compile(
    r'では(?:なく|ありません|ない)|でも(?:なく|ありません)|にとどまらず|だけでは|限りません|だけでなく'
)
POLITE_END_RE = re.compile(
    r'(?:です|ます|ません|でした|ました|ください|でしょう|ましょう|ですね|ますね|ですか|ますか|ませんか|でしょうか|ですよ|ますよ|ませんでした)$'
)
STANDALONE_SLOGAN_RE = re.compile(r'^\*\*[^*\n]+\*\*[。!]?$')

# diff 用の数値・英字トークン・意味標識
LIST_NUM_PREFIX_RE = re.compile(r'[①-⑳]|^\s*(?:>\s*)?[0-9]+\.\s', re.M)
NUMBER_TOKEN_RE = re.compile(r'(?<![A-Za-z0-9_.\-/])[0-9]+(?:[.,][0-9]+)*(?:%|[A-Za-z]{1,6}|[一-龥]{1,3})?')
ENGLISH_TOKEN_RE = re.compile(r'[A-Za-z][A-Za-z0-9_.\-]{2,}')
ENGLISH_STOPWORDS = {'and', 'the', 'for', 'with', 'from', 'that', 'this', 'http', 'https'}

SEMANTIC_MARKERS: dict[str, list[tuple[str, re.Pattern[str]]]] = {
    '否定・限定': [
        ('ない/ません', re.compile(r'ません|(?<![少危])ない(?=[。、）)\s]|$)')),
        ('除く/以外', re.compile(r'除く|以外')),
        ('限り/のみ/だけ', re.compile(r'に限り|のみ|だけ')),
    ],
    '境界・範囲': [
        ('以上', re.compile(r'以上')),
        ('以下', re.compile(r'以下')),
        ('未満', re.compile(r'未満')),
        ('超える', re.compile(r'超え(?:る|た|て|ます)')),
        ('最大/最小/上限', re.compile(r'最大|最小|上限|下限')),
    ],
    '義務・強さ': [
        ('必須/必ず', re.compile(r'必須|必ず')),
        ('必要がある/べき', re.compile(r'必要があ(?:る|り)|すべき')),
        ('推奨', re.compile(r'推奨')),
        ('任意/不要', re.compile(r'任意|不要')),
    ],
    '確度・推量': [
        ('かもしれない', re.compile(r'かもしれ(?:ない|ません)')),
        ('可能性', re.compile(r'可能性')),
        ('推定/見込み', re.compile(r'推定|見込み')),
        ('仮定/未確定', re.compile(r'仮定|未確定|未確認')),
    ],
}


class ToolInputError(ValueError):
    """Raised when CLI inputs or rule definitions are invalid."""


@dataclass(frozen=True)
class Block:
    """Represents a parsed Markdown block outside fenced code and frontmatter."""

    kind: str
    line: int
    text: str
    masked_text: str


def mask_inline(text: str) -> str:
    """Replace inline code, URLs, and HTML comments with same-length spaces."""
    masked = HTML_COMMENT_RE.sub(lambda m: ' ' * len(m.group(0)), text)
    masked = INLINE_CODE_RE.sub(lambda m: ' ' * len(m.group(0)), masked)
    masked = MD_LINK_URL_RE.sub(
        lambda m: m.group(1) + (' ' * len(m.group(2))) + m.group(3),
        masked,
    )
    masked = BARE_URL_RE.sub(lambda m: ' ' * len(m.group(0)), masked)
    return masked


def strip_frontmatter_and_fences(lines: list[str]) -> list[tuple[int, str]]:
    """Return 1-indexed (line_number, line) outside YAML frontmatter and code fences."""
    out: list[tuple[int, str]] = []
    idx = 0
    total = len(lines)

    if total > 0 and lines[0].strip() == '---':
        end_fm = None
        for j in range(1, total):
            if lines[j].strip() in ('---', '...'):
                end_fm = j
                break
        if end_fm is not None:
            idx = end_fm + 1

    fence: tuple[str, int] | None = None
    for i in range(idx, total):
        line = lines[i]
        lineno = i + 1
        m = FENCE_RE.match(line)
        if m:
            delim, rest = m.group(1), m.group(2)
            if fence is None:
                fence = (delim[0], len(delim))
            elif delim[0] == fence[0] and len(delim) >= fence[1] and not rest.strip():
                fence = None
            continue
        if fence is None:
            out.append((lineno, line))
    return out


def parse_blocks(text: str) -> list[Block]:
    """Parse Markdown text into typed blocks while preserving line numbers."""
    raw_blocks: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    last_lineno = 0

    for lineno, line in strip_frontmatter_and_fences(text.splitlines()):
        if lineno != last_lineno + 1 or not line.strip():
            current = None
        last_lineno = lineno
        if not line.strip():
            continue
        if HTML_COMMENT_RE.sub('', line).strip() == '':
            current = None
            continue

        stripped = line.strip()
        if stripped.startswith(':::'):
            current = None
            continue
        if BARE_URL_RE.fullmatch(stripped):
            current = None
            continue

        if line.startswith('|'):
            if TABLE_SEP_RE.match(stripped):
                current = None
                continue
            kind = 'table'
        elif line.startswith('>'):
            kind = 'quote'
        elif FOOTNOTE_RE.match(line):
            kind = 'footnote'
        elif line.startswith('#'):
            kind = 'heading'
        elif line.lstrip().startswith(('【図', '![')):
            kind = 'figure'
        elif LIST_ITEM_RE.match(line):
            kind = 'list'
        else:
            kind = 'prose'

        # 見出し・脚注・表の各行・箇条書き各項目は独立ブロックにする
        if kind in ('heading', 'footnote', 'table', 'list', 'figure'):
            current = {'kind': kind, 'line': lineno, 'text': line}
            raw_blocks.append(current)
        else:
            if current is not None and current['kind'] == kind:
                current['text'] += '\n' + line
            else:
                current = {'kind': kind, 'line': lineno, 'text': line}
                raw_blocks.append(current)

    return [
        Block(
            kind=b['kind'],
            line=b['line'],
            text=b['text'],
            masked_text=mask_inline(b['text']),
        )
        for b in raw_blocks
    ]


def normalize_ws(text: str) -> str:
    """Remove all whitespace for stable sentence identity comparison."""
    return re.sub(r'\s+', '', text)


def iter_sentences(block: Block) -> list[re.Match[str]]:
    """Return sentence regex matches for a block."""
    pattern = WRAPPED_SENTENCE_RE if block.kind == 'prose' else LINE_SENTENCE_RE
    return list(pattern.finditer(block.text))


def sentence_at(block: Block, pos: int) -> str:
    """Extract the full sentence containing character offset `pos`."""
    for match in iter_sentences(block):
        if match.start() <= pos < match.end():
            return match.group(0).strip()
    return block.text.strip()


def is_allowed_phrase(allow_phrases: list[str], text: str, start: int, end: int) -> bool:
    """Check whether `[start, end)` lies inside any explicitly allowed phrase."""
    for phrase in allow_phrases:
        at = text.find(phrase)
        while at != -1:
            if at <= start and end <= at + len(phrase):
                return True
            at = text.find(phrase, at + 1)
    return False


def make_finding(
    rule: dict[str, Any],
    block: Block,
    start: int,
    end: int,
    note: str = '',
) -> dict[str, Any]:
    """Build a structured finding dictionary with line number and context excerpt."""
    text = block.text
    left = text[max(0, start - 24):start].replace('\n', ' ')
    right = text[end:end + 20].replace('\n', ' ')
    lineno = block.line + text.count('\n', 0, start)
    return {
        'rule_id': rule['id'],
        'title': rule['title'],
        'layer': rule['layer'],
        'question': rule['question'],
        'line': lineno,
        'kind': block.kind,
        'matched': text[start:end],
        'span': [start, end],
        'excerpt': f'…{left}【{text[start:end]}】{right}…',
        'sentence': sentence_at(block, start),
        'note': note,
    }


def detect_okuu(block: Block, rule: dict[str, Any]) -> list[dict[str, Any]]:
    """Detect abstract/declarative uses of '置く' while skipping physical placement."""
    findings: list[dict[str, Any]] = []
    places = '|'.join(sorted((re.escape(p) for p in rule.get('places', [])), key=len, reverse=True))
    place_re = re.compile(rf'(?:{places})(?:の[^、。にへ]{{0,8}})?(?:に|へ)(?:は|も)?') if places else None
    flag_objects = tuple(rule.get('flag_objects', []))
    allow_objects = tuple(rule.get('allow_objects', []))

    text = block.masked_text
    for match in OKU_RE.finditer(text):
        seg_start = max(text.rfind('。', 0, match.start()), text.rfind('\n', 0, match.start())) + 1
        left = text[seg_start:match.start()].rstrip()
        target = OKU_OBJECT_RE.search(left)
        word = target.group(1) if target else ''
        modified = OKU_MODIFIED_RE.match(text[match.end():])

        if word and any(word.endswith(fl) for fl in flag_objects):
            note = f'目的語「{word}」'
        elif place_re is not None and place_re.search(left[-36:]):
            note = '置く先が文書・紙面'
        elif left.endswith('と'):
            note = '仮定・定義の「〜と置く」'
        elif modified and any(modified.group(1).startswith(fl) for fl in flag_objects):
            note = f'被修飾語「{modified.group(1)}」'
        elif not word or OKU_LOCATED_RE.search(left) or any(word.endswith(al) for al in allow_objects):
            continue
        else:
            continue
        findings.append(make_finding(rule, block, match.start(), match.end(), note))
    return findings


def detect_pause_comma(block: Block, rule: dict[str, Any]) -> list[dict[str, Any]]:
    """Detect unnecessary commas right after short sentence-initial topics or short objects."""
    findings: list[dict[str, Any]] = []
    allow_topics = set(rule.get('allow_topics', []))
    text = block.masked_text

    for match in SHORT_TOPIC_COMMA_RE.finditer(text):
        noun = match.group(1)
        particle = match.group(2)
        topic = noun + particle
        if topic in allow_topics or noun in allow_topics:
            continue
        if noun.endswith(TOPIC_CLAUSE_SUFFIXES):
            continue
        # ひらがなのみで「では」「には」等の接続表現になる語は除外
        if re.fullmatch(r'[ぁ-ん]+', noun) and noun.endswith(('で', 'に', 'と', 'から', 'まで', 'より', 'て')):
            continue
        comma_pos = match.end() - 1
        span_start = match.start(1)
        findings.append(make_finding(rule, block, span_start, comma_pos + 1, '短い主題直後の読点'))

    for match in SHORT_OBJECT_COMMA_RE.finditer(text):
        if match.group(1) in ('何', '誰', 'どれ', 'どこ'):
            continue
        span_start = match.start(1)
        comma_pos = match.end() - 1
        findings.append(make_finding(rule, block, span_start, comma_pos + 1, '短い目的語「〜を、」の読点'))

    return findings


def detect_bold_label_list(block: Block, rule: dict[str, Any]) -> list[dict[str, Any]]:
    """Detect `- **Label**: description` list items in reading-oriented profiles."""
    match = BOLD_LABEL_LIST_RE.match(block.masked_text)
    if not match:
        return []
    start = match.start(2)
    end = match.end(2)
    return [make_finding(rule, block, start, end, '太字ラベル＋区切り記号の箇条書き')]


SPECIAL_DETECTORS = {
    'okuu': detect_okuu,
    'pause_comma': detect_pause_comma,
    'bold_label_list': detect_bold_label_list,
}


def resolve_user_rules_path(explicit_path: Path | None) -> Path:
    """Determine the user rules JSON path from CLI flag, env var, or XDG-like default."""
    if explicit_path is not None:
        return explicit_path
    env_val = os.environ.get(USER_RULES_ENV, '').strip()
    if env_val:
        return Path(env_val)
    return DEFAULT_USER_RULES_PATH


def load_config(rules_path: Path, user_rules_path: Path | None) -> dict[str, Any]:
    """Load base rules.json and merge optional user_rules.json."""
    if not rules_path.is_file():
        raise ToolInputError(f'ルール定義が見つかりません: {rules_path}')
    try:
        base = json.loads(rules_path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as exc:
        raise ToolInputError(f'ルール定義を読めません: {rules_path}: {exc}') from exc

    rules_by_id: dict[str, dict[str, Any]] = {r['id']: r for r in base.get('rules', [])}

    if user_rules_path is not None and user_rules_path.is_file():
        try:
            user_data = json.loads(user_rules_path.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError) as exc:
            raise ToolInputError(f'個人ルールを読めません: {user_rules_path}: {exc}') from exc
        for ur in user_data.get('rules', []):
            if not isinstance(ur, dict) or 'id' not in ur:
                raise ToolInputError(f'個人ルールの形式が不正です: {user_rules_path}')
            rules_by_id[ur['id']] = ur

    base['rules'] = list(rules_by_id.values())
    return base


def evaluate_rule_on_block(rule: dict[str, Any], block: Block) -> list[dict[str, Any]]:
    """Run a single rule against one block and apply allow_phrases filtering."""
    if block.kind not in rule.get('targets', ['prose']):
        return []
    detector_name = rule.get('detector', 'regex')
    raw_findings: list[dict[str, Any]] = []

    if detector_name == 'regex':
        try:
            pattern = re.compile(rule['pattern'])
        except re.error as exc:
            raise ToolInputError(f"ルール {rule['id']} の正規表現が不正です: {exc}") from exc
        for match in pattern.finditer(block.masked_text):
            raw_findings.append(make_finding(rule, block, match.start(), match.end()))
    elif detector_name in SPECIAL_DETECTORS:
        raw_findings.extend(SPECIAL_DETECTORS[detector_name](block, rule))
    else:
        raise ToolInputError(f"未知の detector です: {detector_name} (rule={rule['id']})")

    allow_phrases = rule.get('allow_phrases', [])
    if not allow_phrases:
        return raw_findings
    return [
        f
        for f in raw_findings
        if not is_allowed_phrase(
            allow_phrases,
            block.text,
            f['span'][0],
            f['span'][1],
        )
    ]


def strip_core_sentence(sentence: str) -> str:
    """Strip trailing punctuation, footnotes, and parentheticals to inspect sentence ending."""
    cleaned = re.sub(r'\[\^[^\]]+\]', '', sentence)
    cleaned = re.sub(r'〔[^〕]*〕', '', cleaned)
    cleaned = cleaned.replace('**', '').strip().rstrip('。！？!?')
    for _ in range(3):
        nxt = re.sub(r'[(（][^()（）]*[)）]$', '', cleaned).rstrip()
        if nxt == cleaned:
            break
        cleaned = nxt
    return cleaned.rstrip('」』')


def collect_observations(blocks: list[Block]) -> dict[str, Any]:
    """Measure structural density and style rhythm metrics without failing."""
    prose_blocks = [b for b in blocks if b.kind == 'prose']
    prose_text = '\n\n'.join(b.text for b in prose_blocks)
    chars = len(re.sub(r'\s+', '', prose_text))
    sentence_count = 0
    plain_end_lines: list[int] = []
    dense_neg_lines: list[tuple[int, int]] = []
    slash_run_lines: list[tuple[int, int]] = []

    for block in blocks:
        if block.kind in ('prose', 'list'):
            for offset, raw_line in enumerate(block.masked_text.splitlines()):
                slashes = raw_line.count(' / ')
                if slashes >= 3:
                    slash_run_lines.append((block.line + offset, slashes))

    for block in prose_blocks:
        neg_count = len(NEG_DENSE_MARKER_RE.findall(block.masked_text))
        if neg_count >= 3:
            dense_neg_lines.append((block.line, neg_count))
        for match in iter_sentences(block):
            sent = match.group(0).strip()
            if not sent:
                continue
            sentence_count += 1
            if STANDALONE_SLOGAN_RE.match(sent):
                continue
            core = strip_core_sentence(sent)
            if core and not POLITE_END_RE.search(core):
                lineno = block.line + block.text.count('\n', 0, match.start())
                plain_end_lines.append(lineno)

    bold_count = sum(
        len(re.findall(r'\*\*[^*\n]+?\*\*', b.masked_text))
        for b in blocks
        if b.kind in ('prose', 'list')
    )
    neg_contrast_count = sum(len(NEG_CONTRAST_RE.findall(b.masked_text)) for b in prose_blocks)
    plain_pct = (len(plain_end_lines) / sentence_count * 100.0) if sentence_count else 0.0

    return {
        'prose_chars': chars,
        'prose_paragraphs': len(prose_blocks),
        'prose_sentences': sentence_count,
        'neg_contrast_count': neg_contrast_count,
        'bold_spans': bold_count,
        'dense_negation_paragraphs': [{'line': ln, 'markers': cnt} for ln, cnt in dense_neg_lines],
        'slash_template_lines': [{'line': ln, 'slashes': cnt} for ln, cnt in slash_run_lines],
        'plain_ending_count': len(plain_end_lines),
        'plain_ending_pct': round(plain_pct, 1),
        'plain_ending_lines': plain_end_lines[:15],
    }


def analyze_text(
    text: str,
    config: dict[str, Any],
    profile: str,
    only_rules: set[str] | None = None,
) -> dict[str, Any]:
    """Analyze text under a given media profile and return findings + observations."""
    valid_profiles = set(config.get('profiles', ['book', 'article', 'announce', 'reference']))
    if profile not in valid_profiles:
        raise ToolInputError(f"未知のプロファイルです: {profile} (選択肢: {', '.join(sorted(valid_profiles))})")

    active_rules = [
        r for r in config['rules']
        if profile in r.get('profiles', list(valid_profiles))
        and (only_rules is None or r['id'] in only_rules)
    ]
    if only_rules is not None:
        known_ids = {r['id'] for r in config['rules']}
        unknown = only_rules - known_ids
        if unknown:
            raise ToolInputError(f"未知のルールIDです: {', '.join(sorted(unknown))}")

    blocks = parse_blocks(text)
    findings: list[dict[str, Any]] = []
    for block in blocks:
        for rule in active_rules:
            findings.extend(evaluate_rule_on_block(rule, block))

    findings.sort(key=lambda item: (item['line'], item['rule_id']))
    return {
        'profile': profile,
        'blocks': blocks,
        'findings': findings,
        'observations': collect_observations(blocks),
    }


def extract_fact_tokens(blocks: list[Block]) -> dict[str, int]:
    """Extract numbers and English identifiers/names with their first line number."""
    found: dict[str, int] = {}
    for block in blocks:
        # URL と HTML コメントだけ消し、インラインコード内の識別子は事実照合に残す
        cleaned = HTML_COMMENT_RE.sub(' ', block.text)
        cleaned = MD_LINK_URL_RE.sub(lambda m: m.group(1) + ' ' + m.group(3), cleaned)
        cleaned = BARE_URL_RE.sub(' ', cleaned)
        cleaned = unicodedata.normalize('NFKC', LIST_NUM_PREFIX_RE.sub(' ', cleaned))
        for pat in (NUMBER_TOKEN_RE, ENGLISH_TOKEN_RE):
            for match in pat.finditer(cleaned):
                tok = match.group(0)
                if tok.lower() in ENGLISH_STOPWORDS:
                    continue
                lineno = block.line + block.text.count('\n', 0, min(match.start(), len(block.text)))
                found.setdefault(tok, lineno)
    return found


def count_semantic_markers(blocks: list[Block]) -> dict[str, dict[str, int]]:
    """Count occurrences of negation, boundary, obligation, and certainty markers."""
    joined = '\n'.join(b.masked_text for b in blocks if b.kind != 'figure')
    summary: dict[str, dict[str, int]] = {}
    for category, items in SEMANTIC_MARKERS.items():
        cat_counts: dict[str, int] = {}
        for label, pattern in items:
            cat_counts[label] = len(pattern.findall(joined))
        summary[category] = cat_counts
    return summary


def compare_texts(
    before_text: str,
    after_text: str,
    config: dict[str, Any],
    profile: str,
) -> dict[str, Any]:
    """Compare before/after manuscripts for new facts, semantic shifts, and new candidates."""
    before_res = analyze_text(before_text, config, profile)
    after_res = analyze_text(after_text, config, profile)

    known_sentences: set[str] = set()
    for blk in before_res['blocks']:
        known_sentences.add(normalize_ws(blk.text))
        for m in iter_sentences(blk):
            known_sentences.add(normalize_ws(m.group(0)))

    new_findings = [
        f for f in after_res['findings']
        if normalize_ws(f['sentence']) not in known_sentences
    ]

    before_counts = Counter(f['rule_id'] for f in before_res['findings'])
    after_counts = Counter(f['rule_id'] for f in after_res['findings'])
    all_rule_ids = [r['id'] for r in config['rules'] if before_counts[r['id']] or after_counts[r['id']]]
    rule_titles = {r['id']: r['title'] for r in config['rules']}
    rule_deltas = [
        {
            'rule_id': rid,
            'title': rule_titles.get(rid, rid),
            'before': before_counts[rid],
            'after': after_counts[rid],
            'delta': after_counts[rid] - before_counts[rid],
        }
        for rid in all_rule_ids
    ]

    before_tokens = extract_fact_tokens(before_res['blocks'])
    after_tokens = extract_fact_tokens(after_res['blocks'])
    added_tokens = sorted(
        [{'token': tok, 'line': ln} for tok, ln in after_tokens.items() if tok not in before_tokens],
        key=lambda x: x['line'],
    )
    removed_tokens = sorted(
        [{'token': tok, 'line': ln} for tok, ln in before_tokens.items() if tok not in after_tokens],
        key=lambda x: x['line'],
    )

    before_sem = count_semantic_markers(before_res['blocks'])
    after_sem = count_semantic_markers(after_res['blocks'])
    semantic_shifts: list[dict[str, Any]] = []
    for category, cat_map in before_sem.items():
        for label, b_cnt in cat_map.items():
            a_cnt = after_sem[category][label]
            if b_cnt != a_cnt:
                semantic_shifts.append({
                    'category': category,
                    'label': label,
                    'before': b_cnt,
                    'after': a_cnt,
                    'delta': a_cnt - b_cnt,
                })

    return {
        'profile': profile,
        'before_total_findings': len(before_res['findings']),
        'after_total_findings': len(after_res['findings']),
        'new_findings': new_findings,
        'rule_deltas': rule_deltas,
        'added_tokens': added_tokens,
        'removed_tokens': removed_tokens,
        'semantic_shifts': semantic_shifts,
        'after_observations': after_res['observations'],
    }


def render_check_markdown(label: str, result: dict[str, Any], config: dict[str, Any]) -> str:
    """Format `check` output as a concise, actionable Markdown report."""
    obs = result['observations']
    findings = result['findings']
    layers_map = config.get('layers', {})
    counts = Counter(f['rule_id'] for f in findings)
    rules_by_id = {r['id']: r for r in config['rules']}

    lines = [
        f"# 表現調整の候補レポート（`{label}` / profile: `{result['profile']}`）",
        '',
        f"- 地の文: 約 {obs['prose_chars']} 字 / {obs['prose_paragraphs']} 段落 / {obs['prose_sentences']} 文",
        f"- 候補件数: {len(findings)} 件（件数は点数ではありません。前後を読んで直すか残すかを決めます）",
        '',
    ]

    if findings:
        lines += [
            '## 当たった規則と判断の問い',
            '',
            '| 層 | 規則 | 件数 | 判断の問い |',
            '|---|---|---:|---|',
        ]
        for rule in config['rules']:
            rid = rule['id']
            if counts[rid]:
                layer_label = layers_map.get(rule['layer'], rule['layer'])
                lines.append(f"| {layer_label} | {rule['title']} (`{rid}`) | {counts[rid]} | {rule['question']} |")
        lines += ['', '## 行ごとの候補', '']
        for item in findings:
            note = f" — {item['note']}" if item['note'] else ''
            lines.append(f"- L{item['line']} [`{item['rule_id']}`] {item['excerpt']}{note}")
        lines.append('')
    else:
        lines += ['パターン辞書に当たる候補はありませんでした。頭からの通読で係り受けとリズムを確認してください。', '']

    lines += [
        '## 構造と密度の観測（参考）',
        '',
        f"- 否定対比（「ではなく」等）: {obs['neg_contrast_count']} 回 / 太字スパン: {obs['bold_spans']} 個",
        f"- 丁寧体でない文末（独立太字標語を除く）: {obs['plain_ending_count']} 文 ({obs['plain_ending_pct']}%)"
        + (f" — 行: {', '.join('L' + str(x) for x in obs['plain_ending_lines'])}" if obs['plain_ending_lines'] else ''),
    ]
    if obs['dense_negation_paragraphs']:
        items_str = '、'.join(f"L{d['line']}({d['markers']}個)" for d in obs['dense_negation_paragraphs'])
        lines.append(f'- 否定標識が3つ以上重なる段落: {items_str}（肯定文へ開くか段落を分けられないか確認）')
    if obs['slash_template_lines']:
        items_str = '、'.join(f"L{d['line']}({d['slashes']}区切り)" for d in obs['slash_template_lines'])
        lines.append(f'- 地の文のスラッシュ連結: {items_str}（文章または表へ開けないか確認）')
    lines.append('')
    return '\n'.join(lines)


def render_diff_markdown(before_label: str, after_label: str, diff_res: dict[str, Any]) -> str:
    """Format `diff` output highlighting factual additions, semantic shifts, and new candidates."""
    lines = [
        f"# 推敲前後の差分検査（`{before_label}` → `{after_label}` / profile: `{diff_res['profile']}`）",
        '',
        f"- 候補総数の推移: {diff_res['before_total_findings']} 件 → {diff_res['after_total_findings']} 件"
        f"（うち推敲後の新しい文での候補: {len(diff_res['new_findings'])} 件）",
        '',
        '## 1. 事実・数値・識別子の増減チェック（捏造・欠落の確認）',
        '',
    ]
    if diff_res['added_tokens']:
        toks = '、'.join(f"`{x['token']}`(L{x['line']})" for x in diff_res['added_tokens'][:40])
        more = f" ほか{len(diff_res['added_tokens']) - 40}件" if len(diff_res['added_tokens']) > 40 else ''
        lines.append(f'- **新しく増えた数値・英字語**: {toks}{more} → 原文や資料に根拠があるか確認してください。')
    else:
        lines.append('- 新しく増えた数値・英字語: なし')

    if diff_res['removed_tokens']:
        toks = '、'.join(f"`{x['token']}`(元L{x['line']})" for x in diff_res['removed_tokens'][:40])
        more = f" ほか{len(diff_res['removed_tokens']) - 40}件" if len(diff_res['removed_tokens']) > 40 else ''
        lines.append(f'- **消えた数値・英字語**: {toks}{more} → 必要な仕様値や条件を落としていないか確認してください。')
    else:
        lines.append('- 消えた数値・英字語: なし')
    lines.append('')

    lines += ['## 2. 意味・境界・義務・確度語の増減（6点照合の補助）', '']
    if diff_res['semantic_shifts']:
        lines += [
            '| 分類 | 標識 | 推敲前 | 推敲後 | 増減 |',
            '|---|---|---:|---:|---:|',
        ]
        for s in diff_res['semantic_shifts']:
            lines.append(f"| {s['category']} | {s['label']} | {s['before']} | {s['after']} | {s['delta']:+d} |")
        lines += ['', '※ 否定・条件・義務の強さ・不確実性（可能性／かもしれない）の意味が変わっていないか照合してください。', '']
    else:
        lines += ['- 否定・境界・義務・確度語の件数変化はありません。', '']

    lines += ['## 3. 推敲で新しく生じた表現候補', '']
    if diff_res['new_findings']:
        for item in diff_res['new_findings']:
            note = f" — {item['note']}" if item['note'] else ''
            lines.append(f"- L{item['line']} [`{item['rule_id']}`] {item['excerpt']}{note} ({item['question']})")
        lines.append('')
    else:
        lines += ['- 推敲後の新しい文に混入した候補はありません。', '']

    if diff_res['rule_deltas']:
        lines += [
            '## 4. 規則ごとの件数推移',
            '',
            '| 規則 | 推敲前 | 推敲後 | 増減 |',
            '|---|---:|---:|---:|',
        ]
        for row in diff_res['rule_deltas']:
            lines.append(f"| {row['title']} (`{row['rule_id']}`) | {row['before']} | {row['after']} | {row['delta']:+d} |")
        lines.append('')

    return '\n'.join(lines)


def format_sample_for_target(sample: str, target: str) -> str:
    """Wrap a rule's hit/ok sample to match its expected Markdown block kind."""
    stripped = sample.lstrip()
    if target == 'heading' and not stripped.startswith('#'):
        return f'## {sample}'
    if target == 'list' and not LIST_ITEM_RE.match(sample):
        return f'- {sample}'
    if target == 'quote' and not stripped.startswith('>'):
        return f'> {sample}'
    if target == 'footnote' and not FOOTNOTE_RE.match(sample):
        return f'[^1]: {sample}'
    if target == 'table' and not stripped.startswith('|'):
        return f'| {sample} |'
    return sample


def run_self_test(config: dict[str, Any]) -> tuple[int, list[str]]:
    """Verify every rule's `hits` and `oks` examples against the analyzer."""
    failures: list[str] = []
    tested = 0
    for rule in config.get('rules', []):
        rid = rule.get('id', '<missing-id>')
        hits = rule.get('hits', [])
        oks = rule.get('oks', [])
        profiles = rule.get('profiles', ['article'])
        targets = rule.get('targets', ['prose'])
        if not hits or not oks:
            failures.append(f"ルール {rid}: hits と oks をそれぞれ1件以上定義してください。")
            continue
        profile = profiles[0]
        target = targets[0]
        tested += 1

        for sample in hits:
            wrapped = format_sample_for_target(sample, target)
            res = analyze_text(wrapped, config, profile=profile, only_rules={rid})
            if not res['findings']:
                failures.append(f"ルール {rid}: hit 例が検出されませんでした -> {sample!r}")

        for sample in oks:
            wrapped = format_sample_for_target(sample, target)
            res = analyze_text(wrapped, config, profile=profile, only_rules={rid})
            if res['findings']:
                matched = [f['matched'] for f in res['findings']]
                failures.append(f"ルール {rid}: ok 例が誤検出されました ({matched}) -> {sample!r}")

    return tested, failures


def read_input_text(target: str) -> tuple[str, str]:
    """Read text from a file path or `-` (stdin)."""
    if target == '-':
        return 'stdin', sys.stdin.read()
    path = Path(target)
    if not path.is_file():
        raise ToolInputError(f'ファイルが見つかりません: {path}')
    try:
        return path.name, path.read_text(encoding='utf-8')
    except (OSError, UnicodeError) as exc:
        raise ToolInputError(f'ファイルを読めません: {path}: {exc}') from exc


def cmd_check(args: argparse.Namespace) -> int:
    """Execute `check` subcommand."""
    user_path = resolve_user_rules_path(args.user_rules)
    config = load_config(args.rules_file, user_path)
    only_rules = set(args.only_rules.split(',')) if args.only_rules else None
    label, text = read_input_text(args.target)
    res = analyze_text(text, config, profile=args.profile, only_rules=only_rules)

    payload = {
        'label': label,
        'profile': res['profile'],
        'findings': res['findings'],
        'observations': res['observations'],
    }
    output = (
        json.dumps(payload, ensure_ascii=False, indent=2)
        if args.format == 'json'
        else render_check_markdown(label, res, config)
    )
    emit_output(output, args.out)
    return 0


def cmd_diff(args: argparse.Namespace) -> int:
    """Execute `diff` subcommand."""
    user_path = resolve_user_rules_path(args.user_rules)
    config = load_config(args.rules_file, user_path)
    before_label, before_text = read_input_text(args.before)
    after_label, after_text = read_input_text(args.after)
    if args.before == '-' and args.after == '-':
        raise ToolInputError('before と after の両方に標準入力 (-) は指定できません。')

    diff_res = compare_texts(before_text, after_text, config, profile=args.profile)
    output = (
        json.dumps(diff_res, ensure_ascii=False, indent=2)
        if args.format == 'json'
        else render_diff_markdown(before_label, after_label, diff_res)
    )
    emit_output(output, args.out)
    return 0


def cmd_self_test(args: argparse.Namespace) -> int:
    """Execute `self-test` subcommand."""
    user_path = resolve_user_rules_path(args.user_rules)
    config = load_config(args.rules_file, user_path)
    tested, failures = run_self_test(config)
    if failures:
        for msg in failures:
            print(f'[self-test] FAIL: {msg}', file=sys.stderr)
        return 1
    user_note = f' (user_rules: {user_path})' if user_path.is_file() else ''
    print(f'[self-test] OK: {tested} ルールの hit/ok 検証がすべて通過しました{user_note}。')
    return 0


def cmd_add_rule(args: argparse.Namespace) -> int:
    """Validate and save a personalized regex rule into user_rules.json."""
    user_path = resolve_user_rules_path(args.user_rules)
    base_config = load_config(args.rules_file, user_path if user_path.is_file() else None)
    valid_profiles = base_config.get('profiles', ['book', 'article', 'announce', 'reference'])
    valid_layers = set(base_config.get('layers', {}).keys())

    if args.layer not in valid_layers:
        raise ToolInputError(f"未知の layer です: {args.layer} (選択肢: {', '.join(sorted(valid_layers))})")

    chosen_profiles = args.profiles.split(',') if args.profiles else list(valid_profiles)
    for prof in chosen_profiles:
        if prof not in valid_profiles:
            raise ToolInputError(f'未知のプロファイルです: {prof}')

    chosen_targets = args.targets.split(',') if args.targets else ['prose', 'list', 'quote', 'footnote']

    new_rule: dict[str, Any] = {
        'id': args.id,
        'title': args.title,
        'layer': args.layer,
        'detector': 'regex',
        'profiles': chosen_profiles,
        'targets': chosen_targets,
        'pattern': args.pattern,
        'allow_phrases': args.allow_phrase or [],
        'question': args.question,
        'hits': args.hit,
        'oks': args.ok,
    }

    # 保存前にメモリ上でセルフテストを実行する
    temp_config = dict(base_config)
    temp_config['rules'] = [r for r in base_config['rules'] if r['id'] != args.id] + [new_rule]
    _, failures = run_self_test({'profiles': valid_profiles, 'rules': [new_rule]})
    if failures:
        for msg in failures:
            print(f'[add-rule] 検証エラー: {msg}', file=sys.stderr)
        return 1

    existing_user: dict[str, Any] = {'schema_version': 1, 'rules': []}
    if user_path.is_file():
        try:
            existing_user = json.loads(user_path.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError) as exc:
            raise ToolInputError(f'既存の個人ルールを読めません: {user_path}: {exc}') from exc

    updated_rules = [r for r in existing_user.get('rules', []) if r.get('id') != args.id]
    updated_rules.append(new_rule)
    existing_user['rules'] = updated_rules

    user_path.parent.mkdir(parents=True, exist_ok=True)
    user_path.write_text(json.dumps(existing_user, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f"[add-rule] OK: ルール '{args.id}' を検証して {user_path} へ保存しました。")
    return 0


def emit_output(text: str, out_path: Path | None) -> None:
    """Write output to file or stdout while tolerating BrokenPipeError."""
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text + '\n', encoding='utf-8')
        return
    try:
        print(text)
        sys.stdout.flush()
    except BrokenPipeError:
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())


def build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser."""
    parser = argparse.ArgumentParser(
        description='nekoruri-writing-style: 表現候補・表記・推敲前後差分の非強制検査ツール'
    )
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        '--rules-file',
        type=Path,
        default=DEFAULT_RULES_PATH,
        help='基本ルールJSONのパス',
    )
    common.add_argument(
        '--user-rules',
        type=Path,
        default=None,
        help=f'個人ルールJSONのパス（省略時は ${USER_RULES_ENV} または {DEFAULT_USER_RULES_PATH}）',
    )

    sub = parser.add_subparsers(dest='command', required=True)

    p_check = sub.add_parser('check', parents=[common], help='原稿の表現候補・判断の問い・表記・密度を確認する')
    p_check.add_argument('target', help='検査対象のMarkdown/テキストファイル（標準入力は -）')
    p_check.add_argument(
        '--profile',
        default='article',
        choices=('book', 'article', 'announce', 'reference'),
        help='媒体プロファイル（既定: article）',
    )
    p_check.add_argument('--only-rules', default='', help='特定ルールIDのみカンマ区切りで指定')
    p_check.add_argument('--format', choices=('md', 'json'), default='md')
    p_check.add_argument('--out', type=Path, default=None)

    p_diff = sub.add_parser('diff', parents=[common], help='推敲前後の新出事実・意味ズレ標識・新出候補を比較する')
    p_diff.add_argument('before', help='推敲前のファイル（または -）')
    p_diff.add_argument('after', help='推敲後のファイル（または -）')
    p_diff.add_argument(
        '--profile',
        default='article',
        choices=('book', 'article', 'announce', 'reference'),
        help='媒体プロファイル（既定: article）',
    )
    p_diff.add_argument('--format', choices=('md', 'json'), default='md')
    p_diff.add_argument('--out', type=Path, default=None)

    sub.add_parser('self-test', parents=[common], help='全ルールの hit/ok 例を自己検証する')

    p_add = sub.add_parser('add-rule', parents=[common], help='hit/ok テスト付きで個人ルールを追加・更新する')
    p_add.add_argument('--id', required=True, help='ルールの一意なID（例: user-avoid-foo）')
    p_add.add_argument('--title', required=True, help='ルールの短い題名')
    p_add.add_argument(
        '--layer',
        default='layer2',
        choices=('layer1', 'layer2', 'layer3', 'notation', 'media'),
        help='優先順位の層（既定: layer2）',
    )
    p_add.add_argument('--pattern', required=True, help='検出する正規表現')
    p_add.add_argument('--question', required=True, help='判断の問い')
    p_add.add_argument('--hit', action='append', required=True, help='検出されるべき例文（複数可）')
    p_add.add_argument('--ok', action='append', required=True, help='検出されてはいけない例文（複数可）')
    p_add.add_argument('--allow-phrase', action='append', default=None, help='除外する固定語句（複数可）')
    p_add.add_argument('--profiles', default='', help='適用プロファイル（カンマ区切り、省略時は全プロファイル）')
    p_add.add_argument('--targets', default='', help='対象ブロック種別（カンマ区切り）')

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == 'check':
            return cmd_check(args)
        if args.command == 'diff':
            return cmd_diff(args)
        if args.command == 'self-test':
            return cmd_self_test(args)
        if args.command == 'add-rule':
            return cmd_add_rule(args)
    except ToolInputError as exc:
        print(f'[style_tool] エラー: {exc}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
