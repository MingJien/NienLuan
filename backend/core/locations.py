"""Stable Unicode offsets and honest citations; DOCX has no fixed page numbers."""
import re


def normalize_text(text):
    return text.replace('\r\n', '\n').replace('\r', '\n').replace('\x00', '')


def paragraph_blocks(text, offset=0, *, join_lines=False):
    pattern = r'\S[^\n]*(?:\n(?!\s*\n)[^\n]+)*' if join_lines else r'[^\n]+'
    return [{'number': index + 1, 'start': offset + match.start(), 'end': offset + match.end()}
            for index, match in enumerate(m for m in re.finditer(pattern, text) if m.group().strip())]


def simple_layout(text, kind='text'):
    return {'version': 1, 'kind': kind, 'pages': [], 'blocks': paragraph_blocks(text)}


def pdf_blocks(page, text, offset, textpage=None):
    blocks, cursor = [], 0
    for block in page.get_text('blocks', sort=True, textpage=textpage):
        if block[6] != 0 or not block[4].strip():
            continue
        words = block[4].split()
        pattern = r'\s+'.join(re.escape(word) for word in words)
        match = re.search(pattern, text[cursor:])
        if match:
            start, end = cursor + match.start(), cursor + match.end()
            blocks.append({'number': len(blocks) + 1, 'start': offset + start, 'end': offset + end})
            cursor = end
    return blocks or paragraph_blocks(text, offset, join_lines=True)


def locate(layout, start, end):
    layout = layout or {}
    pages = [page for page in layout.get('pages', []) if page['end'] > start and page['start'] < end]
    blocks = [block for page in pages for block in page.get('blocks', [])
              if block['end'] > start and block['start'] < end]
    if not pages:
        blocks = [block for block in layout.get('blocks', []) if block['end'] > start and block['start'] < end]
    page_numbers = list(dict.fromkeys(page['number'] for page in pages))
    block_numbers = list(dict.fromkeys(block['number'] for block in blocks))
    if page_numbers:
        label = 'trang ' + str(page_numbers[0]) + (f'–{page_numbers[-1]}' if len(page_numbers) > 1 else '')
        if len(page_numbers) == 1 and block_numbers:
            label += ', đoạn ' + str(block_numbers[0]) + (f'–{block_numbers[-1]}' if len(block_numbers) > 1 else '')
    elif block_numbers:
        label = 'đoạn trích ' + str(block_numbers[0]) + (f'–{block_numbers[-1]}' if len(block_numbers) > 1 else '')
    else:
        label = f'ký tự {start + 1}–{end}'
    return {'pages': page_numbers, 'paragraphs': block_numbers, 'label': label, 'start': start, 'end': end}


def source_reference(document):
    return {'title': document.title or document.filename, 'filename': document.filename,
            'author': document.author, 'year': document.publication_year,
            'collection_name': document.published_collection.name if document.published_collection else document.collection.name, 'file_type': document.file_type,
            'origin_collection_name': document.collection.name,
            'is_shared_source': bool(document.published_collection),
            'uploader_name': document.uploader.display_name if document.uploader else '',
            'uploader_username': document.uploader.username if document.uploader else '',
            'extraction': document.extraction}


def match_reference(source, match, target_layout=None):
    source = source or {}
    source_position = locate(source.get('extraction', {}).get('layout'), match['source_start_char'], match['source_end_char'])
    target_position = locate(target_layout, match['start_char'], match['end_char'])
    title = source.get('title') or match['source_name']
    details = [title]
    if source.get('author'):
        details.append(source['author'])
    if source.get('year'):
        details.append(str(source['year']))
    return {'title': title, 'author': source.get('author', ''), 'year': source.get('year'),
            'collection_name': source.get('collection_name', ''), 'file_type': source.get('file_type', ''),
            'origin_collection_name': source.get('origin_collection_name', ''),
            'is_shared_source': source.get('is_shared_source', False),
            'uploader_name': source.get('uploader_name', ''), 'uploader_username': source.get('uploader_username', ''),
            'url': source.get('url'), 'retrieved_at': source.get('retrieved_at'),
            'citation': ', '.join(details) + ', ' + source_position['label'],
            'source': source_position, 'target': target_position}
