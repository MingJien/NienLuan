from core.matcher import tokenize, merge_ranges, compare
import pytest


def src(uid, filename, content):
    return {'id': uid, 'filename': filename, 'content': content}


def test_union_prevents_double_counting():
    target = 'a b c d e f g h i j'
    result = compare(target, [src('a','a.txt','a b c d e f'),src('b','b.txt','e f g h i j')], min_words=4)
    assert result['word_count'] == 10
    assert result['covered_words'] == 10
    assert result['similarity'] == 100
    assert result['source_count'] == 2
    assert [s['covered_words'] for s in result['sources']] == [6, 6]
    assert sum(s['similarity'] for s in result['sources']) == 120


def test_full_duplicate_across_many_sources_is_still_100():
    target = 'Một ví dụ ngắn về một đoạn văn bản được sao chép hoàn toàn'
    sources = [src(str(i),f'file-{i}.txt',target) for i in range(3)]
    result = compare(target,sources,8)
    assert result['similarity'] == 100
    assert result['covered_words'] == result['word_count']
    assert result['source_count'] == 3


def test_punctuation_case_are_ignored_without_losing_offsets():
    target = 'Trên nền giấy, Những KÝ TỰ! hiện ra rất rõ ràng.'
    source = 'trên nền giấy những ký tự hiện ra rất rõ ràng'
    result = compare(target,[src('s','s.txt',source)],4)
    assert result['similarity'] == 100
    m = result['matches'][0]
    assert target[m['start_char']:m['end_char']] == 'Trên nền giấy, Những KÝ TỰ! hiện ra rất rõ ràng'


def test_vietnamese_accents_are_preserved():
    result = compare('người học đang nghiên cứu về văn bản',
                     [src('s','s.txt','nguoi hoc dang nghien cuu ve van ban')],4)
    assert result['similarity'] == 0
    assert not result['matches']


def test_minimum_passage_threshold():
    source = src('s','ref','một hai ba bốn năm sáu')
    result = compare('đầu một hai ba bốn năm sáu cuối',[source],6)
    assert result['covered_words'] == 6
    assert compare('đầu một hai ba bốn năm sáu cuối',[source],7)['similarity'] == 0


def test_short_target_returns_zero_if_below_minimum():
    assert compare('a b c',[src('s','s','a b c')],8)['similarity'] == 0


def test_merge_adjacent_and_overlapping():
    assert merge_ranges([(3,5),(1,4),(5,9),(11,13)]) == [(1,9),(11,13)]


def test_invalid_minimum():
    with pytest.raises(ValueError):
        compare('hello world', [], 25)


def test_multiple_occurrences_in_target_are_counted():
    target = 'một hai ba bốn năm sáu. xyz abc. một hai ba bốn năm sáu'
    result = compare(target,[src('s','a.txt','một hai ba bốn năm sáu')],6)
    assert result['covered_words'] == 12
    assert result['word_count'] == 14
    assert result['match_count'] >= 2


def test_sample_files_expected_overlap():
    samples = __import__('pathlib').Path(__file__).resolve().parents[2] / 'samples'
    target = (samples/'check_this.txt').read_text(encoding='utf8')
    sources = [src(f.stem,f.name,f.read_text(encoding='utf8')) for f in samples.glob('reference_*.txt')]
    result = compare(target,sources,8)
    assert 15 < result['similarity'] < 100
    assert result['source_count'] >= 2
    assert sum(s['covered_words'] for s in result['sources']) > result['covered_words']
