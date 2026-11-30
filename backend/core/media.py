"""Local visual fingerprints; scores describe appearance, never semantic meaning."""
import base64
import hashlib
import io
import math
import statistics
from difflib import SequenceMatcher
import unicodedata

from PIL import Image, ImageOps, ImageStat

from .matcher import ComparisonCancelled

MAX_ASSETS = 60
MAX_IMAGE_PIXELS = 20_000_000
COSINES = [[math.cos((2*x+1)*u*math.pi/64) for x in range(32)] for u in range(8)]


def checkpoint(cancelled=None):
    if cancelled and cancelled():
        raise ComparisonCancelled('Đã hủy kiểm tra.')


def open_image(data):
    image = Image.open(io.BytesIO(data))
    if image.width * image.height > MAX_IMAGE_PIXELS:
        raise ValueError('Ảnh vượt quá 20 triệu điểm ảnh.')
    image = ImageOps.exif_transpose(image)
    rgba = image.convert('RGBA')
    background = Image.new('RGBA', rgba.size, 'white')
    background.alpha_composite(rgba)
    return background.convert('RGB')


def fingerprint(image, label, page=None):
    if min(image.size) < 32:
        return None
    gray = image.convert('L').resize((32, 32), Image.Resampling.LANCZOS)
    values = list(gray.get_flattened_data())
    rows = [[sum(values[y*32+x] * COSINES[u][x] for x in range(32)) for u in range(8)] for y in range(32)]
    coefficients = [sum(rows[y][u]*COSINES[v][y] for y in range(32)) for v in range(8) for u in range(8)]
    median = statistics.median(coefficients[1:])
    bits = sum((value > median) << index for index, value in enumerate(coefficients[1:]))
    sample = gray.resize((16, 16), Image.Resampling.BILINEAR).tobytes()
    preview = image.copy()
    preview.thumbnail((420, 420), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    preview.save(buffer, format='JPEG', quality=78, optimize=True)
    return {'label': label, 'page': page, 'width': image.width, 'height': image.height,
            'digest': hashlib.sha256(str(image.size).encode() + image.tobytes()).hexdigest(),
            'phash': f'{bits:016x}', 'gray': base64.b64encode(sample).decode(),
            'color': [round(x, 2) for x in ImageStat.Stat(image.resize((16, 16))).mean],
            'deviation': ImageStat.Stat(gray).stddev[0],
            'thumbnail': 'data:image/jpeg;base64,' + base64.b64encode(buffer.getvalue()).decode()}


def preview(asset):
    return {**{key: asset[key] for key in ('label', 'page', 'width', 'height', 'thumbnail')},
            'ocr_excerpt': asset.get('ocr_text', '')[:300]}


def compare_visual(targets, sources, is_cancelled=None):
    matches, source_assets, matched = [], {}, set()
    truncated = False
    for source in sources:
        checkpoint(is_cancelled)
        for si, source_asset in enumerate(source.get('assets', [])):
            for ti, target in enumerate(targets):
                checkpoint(is_cancelled)
                exact = target['digest'] == source_asset['digest']
                distance = (int(target['phash'], 16) ^ int(source_asset['phash'], 16)).bit_count()
                error = 0
                ocr_score = None
                if not exact:
                    if distance > 6 or min(target['deviation'], source_asset['deviation']) < 8:
                        continue
                    ratio_a = target['width'] / target['height']
                    ratio_b = source_asset['width'] / source_asset['height']
                    if abs(math.log(ratio_a/ratio_b)) > .12:
                        continue
                    if sum(abs(a-b) for a, b in zip(target['color'], source_asset['color']))/3 > 35:
                        continue
                    a, b = base64.b64decode(target['gray']), base64.b64decode(source_asset['gray'])
                    error = sum(abs(x-y) for x, y in zip(a, b))/(256*255)
                    if error > .15:
                        continue
                    def letters(value):
                        return ''.join(char for char in unicodedata.normalize('NFC', value).casefold() if char.isalnum())[:2000]
                    text_a, text_b = letters(target.get('ocr_text', '')), letters(source_asset.get('ocr_text', ''))
                    if min(len(text_a), len(text_b)) >= 30:
                        ocr_score = round(100 * SequenceMatcher(None, text_a, text_b).ratio(), 2)
                        if ocr_score < 60:
                            continue
                matched.add(ti)
                if len(matches) >= 500:
                    truncated = True
                    continue
                key = source['id'] + ':' + str(si)
                source_assets[key] = preview(source_asset)
                matches.append({'target_index': ti, 'source_asset': key, 'source_key': source['id'],
                                'source_name': source['filename'],
                                'score': min(99.99, round(100*(.8*(1-distance/63)+.2*(1-error)), 2)) if not exact else 100,
                                'ocr_score': ocr_score, 'distance': distance, 'exact': exact})
    return {'method': 'phash63_rgb_gray_ocr_v2', 'threshold': 6,
            'target_count': len(targets), 'matched_count': len(matched),
            'coverage': round(100*len(matched)/len(targets), 2) if targets else 0,
            'truncated': truncated, 'matches': matches,
            'target_assets': [preview(asset) for asset in targets], 'source_assets': source_assets}
