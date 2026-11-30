"""Auditable, word-based exact passage detection.

Coverage is measured over UNIQUE positions of the target's Unicode word tokens.
The same target token contributes at most once, regardless of the number of sources.
This is not a semantic/AI plagiarism detector.
"""
from __future__ import annotations

import unicodedata
import re
from dataclasses import dataclass
from collections import defaultdict, OrderedDict
from collections.abc import Iterable
from threading import Lock

import regex

WORD_RE = regex.compile(r"[\p{L}\p{N}][\p{L}\p{N}\p{M}]*")
ASCII_WORD_RE = re.compile(r"[a-zA-Z0-9]+")
MAX_MATCHES = 15_000
MAX_PAIRS_PER_SOURCE = 160_000
MAX_EXTENSION_STEPS = 5_000_000
MAX_EXCERPT_CHARS = 8_000_000
TOKEN_CACHE_CHARS = 500_000
TOKEN_CACHE_ITEMS = 64
_token_cache = OrderedDict()
_token_cache_chars = 0
_token_cache_lock = Lock()


class ComparisonError(ValueError):
    pass


class ComparisonCancelled(ComparisonError):
    pass


@dataclass(frozen=True, slots=True)
class Token:
    value: str
    start: int
    end: int


def tokenize(text: str) -> list[Token]:
    # Include combining marks in each raw token before NFC normalization.
    # Offsets continue to address the original text, including decomposed accents.
    global _token_cache_chars
    with _token_cache_lock:
        cached = _token_cache.get(text)
        if cached is not None:
            _token_cache.move_to_end(text)
            return list(cached)
    pattern = ASCII_WORD_RE if text.isascii() else WORD_RE
    tokens = tuple(Token(unicodedata.normalize('NFC', m.group()).casefold(), m.start(), m.end()) for m in pattern.finditer(text))
    if len(text) <= TOKEN_CACHE_CHARS:
        with _token_cache_lock:
            if text not in _token_cache:
                while _token_cache and (_token_cache_chars + len(text) > TOKEN_CACHE_CHARS
                                        or len(_token_cache) >= TOKEN_CACHE_ITEMS):
                    removed, _ = _token_cache.popitem(last=False)
                    _token_cache_chars -= len(removed)
                _token_cache[text] = tokens
                _token_cache_chars += len(text)
    return list(tokens)


def merge_ranges(ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Union of half-open integer ranges; overlapping AND touching ranges merge."""
    result = []
    for start, end in sorted(ranges):
        if not result or start > result[-1][1]:
            result.append([start, end])
        else:
            result[-1][1] = max(result[-1][1], end)
    return [(s, e) for s, e in result]


def compare(target_text: str, sources: Iterable[dict], min_words: int = 8, *, on_progress=None, is_cancelled=None) -> dict:
    def checkpoint():
        if is_cancelled is not None and is_cancelled():
            raise ComparisonCancelled('Đã hủy kiểm tra.')

    checkpoint()
    if type(min_words) is not int or not (4 <= min_words <= 24):
        raise ComparisonError('Ngưỡng từ phải nằm trong khoảng 4–24.')
    target = tokenize(target_text)
    if not target:
        raise ComparisonError('Tài liệu kiểm tra không có từ hợp lệ.')
    n = min_words
    target_keys = [t.value for t in target]
    index = defaultdict(lambda: defaultdict(list))
    for i in range(len(target) - n + 1):
        if i % 1024 == 0:
            checkpoint()
        previous = target_keys[i-1] if i else None
        index[tuple(target_keys[i:i+n])][previous].append(i)

    all_matches = []
    all_ranges = []
    per_source = []
    extension_steps = 0
    excerpt_chars = 0
    processed_sources = 0
    for src in sources:
        checkpoint()
        if on_progress is not None:
            on_progress(processed_sources, src['filename'])
        source = tokenize(src['content'])
        src_keys = [t.value for t in source]
        src_ranges = []
        pair_count = 0
        for j in range(len(source) - n + 1):
            if j % 256 == 0:
                checkpoint()
            positions = index.get(tuple(src_keys[j:j+n]), {})
            # Exclude whole groups of interior seeds without enumerating every
            # repeated pair. Each remaining pair starts a maximal exact passage.
            previous = src_keys[j-1] if j else None
            candidates = (i for token, group in positions.items()
                          if j == 0 or token != previous for i in group)
            for i in candidates:
                pair_count += 1
                if pair_count > MAX_PAIRS_PER_SOURCE:
                    raise ComparisonError('Tài liệu có quá nhiều cụm từ lặp. Hãy tăng ngưỡng so khớp hoặc rút ngắn tài liệu.')
                length = n
                while i + length < len(target) and j + length < len(source) and target_keys[i+length] == src_keys[j+length]:
                    length += 1
                    extension_steps += 1
                    if extension_steps % 1024 == 0:
                        checkpoint()
                    if extension_steps > MAX_EXTENSION_STEPS:
                        raise ComparisonError('Nội dung lặp quá dày để xử lý trong một lượt. Hãy chia nhỏ tài liệu hoặc kho nguồn.')
                src_ranges.append((i, i + length))
                source_start = source[j].start
                source_end = source[j+length-1].end
                # Save a short source snapshot so historical results survive deletion.
                window_a = max(0, source_start - 95)
                window_b = min(len(src['content']), source_end + 95)
                excerpt_chars += window_b - window_a
                if excerpt_chars > MAX_EXCERPT_CHARS:
                    raise ComparisonError('Các đoạn đối chiếu vượt giới hạn lưu trữ của một lượt. Hãy chia nhỏ tài liệu hoặc kho nguồn.')
                all_matches.append({
                    'document_id': src['id'], 'source_key': src['id'], 'source_name': src['filename'],
                    'start_token': i, 'end_token': i + length,
                    'start_char': target[i].start, 'end_char': target[i+length-1].end,
                    'source_start_char': source_start, 'source_end_char': source_end,
                    'source_excerpt': src['content'][window_a:window_b],
                    'word_count': length,
                })
                if len(all_matches) > MAX_MATCHES:
                    raise ComparisonError('Số đoạn trùng vượt giới hạn 15.000. Hãy tăng ngưỡng hoặc chia nhỏ tài liệu.')
        covered_source = sum(e-s for s, e in merge_ranges(src_ranges))
        if covered_source:
            per_source.append({
                'document_id': src['id'], 'name': src['filename'],
                'covered_words': covered_source,
                'similarity': round(100 * covered_source / len(target), 2),
                'match_count': len(src_ranges),
            })
            all_ranges.extend(src_ranges)
        processed_sources += 1
        if on_progress is not None:
            on_progress(processed_sources, src['filename'])
    checkpoint()
    covered = sum(end - start for start, end in merge_ranges(all_ranges))
    all_matches.sort(key=lambda m: (m['start_token'], -m['word_count'], m['source_name'], m['source_start_char']))
    per_source.sort(key=lambda s: (-s['covered_words'], s['name']))
    return {
        'word_count': len(target), 'covered_words': covered,
        'similarity': round(100 * covered / len(target), 2),
        'match_count': len(all_matches), 'source_count': len(per_source),
        'sources': per_source, 'matches': all_matches, 'min_words': min_words,
        'method': 'exact_word_ngram_union_v2_nfc',
    }
