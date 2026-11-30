from .matcher import ComparisonError

DEFAULT_THRESHOLDS = {'review': 15, 'high': 30, 'version': 1}


def threshold_options(form):
    try:
        review = int(form.get('warning_review', 15))
        high = int(form.get('warning_high', 30))
    except (TypeError, ValueError):
        raise ComparisonError('Ngưỡng cảnh báo phải là số nguyên.')
    if not 1 <= review < high <= 100:
        raise ComparisonError('Ngưỡng cảnh báo cần thỏa 1 ≤ cần xem lại < cao ≤ 100%.')
    return {'review': review, 'high': high, 'version': 1}


def warning_for(similarity, word_count, options):
    thresholds = options.get('warning_thresholds') or DEFAULT_THRESHOLDS
    if not word_count:
        text_level = 'unknown'
    elif similarity == 0:
        text_level = 'none'
    elif similarity >= thresholds['high']:
        text_level = 'high'
    elif similarity >= thresholds['review']:
        text_level = 'review'
    else:
        text_level = 'low'
    image_matches = options.get('visual_summary', {}).get('matched_count', 0)
    level = 'review' if image_matches and text_level in ('unknown', 'none', 'low') else text_level
    labels = {'unknown': 'Chưa đủ dữ liệu chữ', 'none': 'Chưa phát hiện trùng', 'low': 'Thấp',
              'review': 'Cần xem lại', 'high': 'Cao'}
    return {'level': level, 'label': labels[level], 'text_level': text_level,
            'image_review': bool(image_matches), 'thresholds': thresholds,
            'note': 'Cảnh báo dựa trên ngưỡng tham khảo, không tự kết luận đạo văn.'}
