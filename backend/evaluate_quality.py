"""Standalone equivalent of the app's quality dashboard, using the same corpus."""
import json
import sys
from pathlib import Path

from core.quality import evaluate

if __name__=='__main__':
    if hasattr(sys.stdout,'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8',errors='replace')
    root=Path(__file__).resolve().parents[1]
    report=evaluate(progress=lambda done,total,name:print(f'{done}/{total} {name}',flush=True))
    (root/'docs/QUALITY_EVALUATION.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    summary=report['summary']
    def rate(value):return 'không có mẫu số' if value is None else f'{100*value:.2f}%'
    lines=['# Đánh giá chất lượng Dấu Vết','',report['limitations'],'',
           f'Phiên bản bộ mẫu: {report["dataset_version"]}. SHA-256: {report["dataset_sha256"]}.','',
           f'Tổng số ca: {summary["total"]}; lỗi thực thi: {summary["errors"]}.',
           f'- Văn bản: {summary["text_cases_passed"]}/{summary["text_cases"]} ca đúng độ phủ.',
           f'- OCR: WER gộp {rate(summary["wer"]["rate"])}; CER gộp {rate(summary["cer"]["rate"])}; {summary["ocr_errors"]} ca lỗi thực thi.',
           f'- Ảnh: precision {rate(summary["images"]["precision"])}; recall {rate(summary["images"]["recall"])}; F1 {rate(summary["images"]["f1"])}.',
           '', 'Các lỗi OCR, trường hợp ảnh bỏ sót hoặc nhận nhầm được giữ nguyên trong JSON. Không dùng tỷ lệ trên mẫu tổng hợp để khẳng định độ chính xác cho mọi tài liệu.',
           '', '| Ca | Nhóm | Kết quả | ms |','|---|---|---|---|']
    for case in report['cases']:
        outcome=case.get('error') or ('Đúng' if case.get('passed') else 'Sai') if case['category']!='ocr' else ('Lỗi thực thi' if case['status']=='error' else f'WER {rate(case["wer"]["rate"])}')
        lines.append(f'| {case["name"]} | {case["category"]} | {outcome} | {case["elapsed_ms"]:.2f} |')
    (root/'docs/QUALITY_EVALUATION.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('Saved docs/QUALITY_EVALUATION.json and docs/QUALITY_EVALUATION.md')
