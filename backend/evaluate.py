"""Reproduce labelled coverage checks and performance measurements without a DB."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import platform
from statistics import median
import sys
from time import perf_counter
import unicodedata

from core.matcher import compare


ROOT = Path(__file__).resolve().parents[1]


def sources(texts):
    return [{'id': str(i), 'filename': f'source-{i}.txt', 'content': text} for i, text in enumerate(texts)]


def measure(function, target, references, minimum):
    times = []
    result = None
    try:
        for _ in range(3):
            started = perf_counter()
            result = function(target, references, minimum)
            times.append((perf_counter() - started) * 1000)
        return {'median_ms': round(median(times), 3), 'similarity': result['similarity'], 'matches': result['match_count']}
    except ValueError as exc:
        return {'error': str(exc)}


def evaluate(baseline_path=None):
    data = json.loads((ROOT / 'samples/evaluation_cases.json').read_text(encoding='utf-8'))
    accuracy = []
    for case in data['cases']:
        target = unicodedata.normalize(case.get('target_normalization', 'NFC'), case['target'])
        for threshold, expected in case['expected_covered'].items():
            started = perf_counter()
            result = compare(target, sources(case['sources']), int(threshold))
            accuracy.append({
                'case': case['name'], 'min_words': int(threshold), 'expected_covered': expected,
                'actual_covered': result['covered_words'], 'word_count': result['word_count'],
                'similarity': result['similarity'], 'elapsed_ms': round((perf_counter() - started) * 1000, 3),
                'pass': result['covered_words'] == expected and result['word_count'] == case['words'],
            })
    baseline = None
    if baseline_path:
        spec = importlib.util.spec_from_file_location('baseline_matcher', baseline_path)
        baseline = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = baseline
        spec.loader.exec_module(baseline)
    workloads = [
        ('2.000 từ, 30 nguồn trùng toàn bộ', ' '.join(f't{i}' for i in range(2000)),
         [' '.join(f't{i}' for i in range(2000))] * 30, 8, 100),
        ('10.000 từ, 10 nguồn trùng toàn bộ', ' '.join(f't{i}' for i in range(10000)),
         [' '.join(f't{i}' for i in range(10000))] * 10, 8, 100),
        ('500 từ lặp, một nguồn', 'a ' * 500, ['a ' * 500], 8, 100),
        ('Cụm 5 từ lặp, ngưỡng 24', ' '.join(f'a b c d e t{i}' for i in range(500)),
         [' '.join(f'a b c d e s{i}' for i in range(500))], 24, 0),
    ]
    performance = []
    for name, target, texts, threshold, expected in workloads:
        refs = sources(texts)
        measurement = measure(compare, target, refs, threshold)
        assert measurement.get('similarity') == expected, (name, measurement)
        row = {'case': name, 'min_words': threshold, 'current': measurement}
        if baseline:
            row['baseline'] = measure(baseline.compare, target, refs, threshold)
        performance.append(row)
    assert all(row['pass'] for row in accuracy)
    return {
        'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'python': platform.python_version(), 'platform': platform.platform(),
        'dataset': 'samples/evaluation_cases.json', 'data_kind': 'synthetic_with_predefined_coverage',
        'accuracy': accuracy, 'performance': performance,
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--baseline', type=Path)
    args = parser.parse_args()
    report = evaluate(args.baseline)
    output = ROOT / 'docs/EVALUATION.json'
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    lines = [
        '# Kết quả đánh giá Dấu Vết', '',
        f"Môi trường Python {report['python']} trên {report['platform']}. Đo lúc {report['created_at_utc']}.", '',
        'Dữ liệu tổng hợp trong `samples/evaluation_cases.json` có số vị trí trùng được xác định trước. '
        'Kết quả phản ánh độ phủ theo quy tắc so khớp nguyên văn của ứng dụng.', '',
        f"Đã đạt {len(report['accuracy'])}/{len(report['accuracy'])} trường hợp với các ngưỡng 4, 8, 12 và 24. "
        'Có trùng toàn bộ, trùng một phần, không trùng, nhiều nguồn chồng lấn, hoa thường, dấu tổ hợp và emoji.', '',
        'Chi tiết số vị trí dự kiến, thực tế, tỷ lệ và thời gian của từng trường hợp nằm trong `EVALUATION.json`.', '',
        '| Kịch bản | Hiện tại (ms) | Phiên bản trước (ms hoặc lỗi) |',
        '| --- | ---: | --- |',
    ]
    for row in report['performance']:
        previous = row.get('baseline', {})
        value = previous.get('median_ms', previous.get('error', 'Chưa đo'))
        lines.append(f"| {row['case']} | {row['current']['median_ms']} | {value} |")
    lines += ['', 'Mỗi phép đo hiệu năng lấy trung vị của ba lần chạy trên cùng máy. Thời gian gồm tách từ, '
              'lập chỉ mục, so khớp và tạo các trích đoạn. Dữ liệu sinh có cấu trúc lặp rõ để tái lập phép đo.', '',
              'Chạy lại bằng `.venv\\Scripts\\python.exe backend\\evaluate.py`. '
              'Tham số `--baseline` nhận đường dẫn đến mã matcher phiên bản trước nếu cần so sánh.', '']
    (ROOT / 'docs/EVALUATION.md').write_text('\n'.join(lines), encoding='utf-8')
    print(f"PASS {len(report['accuracy'])} labelled cases; results in docs/EVALUATION.md")
