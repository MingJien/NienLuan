"""Opt-in Brave discovery and bounded public-source retrieval, with pinned DNS."""
from datetime import datetime, timezone
from html.parser import HTMLParser
import http.client
import ipaddress
import json
import os
import re
import socket
import ssl
from time import monotonic
from urllib.parse import quote, urlencode, urljoin, urlsplit, urlunsplit
from uuid import NAMESPACE_URL, uuid5

from .extractor import DocumentError, MAX_FILE_BYTES, MAX_TEXT_CHARS, extract_bytes
from .locations import simple_layout
from .matcher import ComparisonError, tokenize
from .media import checkpoint

MAX_RESULTS = 6
MAX_QUERIES = 3


class InternetError(ComparisonError):
    pass


def capability():
    return {'provider': 'Brave Search', 'configured': bool(os.environ.get('BRAVE_SEARCH_API_KEY', '').strip()),
            'max_queries': MAX_QUERIES, 'max_sources': MAX_RESULTS,
            'setup': 'Đặt BRAVE_SEARCH_API_KEY trong .env rồi khởi động lại ứng dụng.'}


def requested(form):
    value = form.get('internet_enabled', '0')
    if value not in ('0', '1'):
        raise InternetError('internet_enabled phải là 0 hoặc 1.')
    enabled = value == '1'
    if enabled and not capability()['configured']:
        raise InternetError('Chưa cấu hình tìm kiếm internet. ' + capability()['setup'])
    return enabled


def normalize_url(url):
    if not isinstance(url, str) or len(url) > 2048 or any(ord(c) < 32 or c.isspace() for c in url):
        raise InternetError('URL nguồn không hợp lệ.')
    try:
        parts = urlsplit(url)
        if parts.scheme not in ('http', 'https') or not parts.hostname or parts.username or parts.password:
            raise ValueError()
        port = parts.port or (443 if parts.scheme == 'https' else 80)
        if port not in (80, 443):
            raise ValueError()
        host = parts.hostname.encode('idna').decode('ascii').lower().rstrip('.')
        if host in ('localhost',) or host.endswith(('.localhost', '.local', '.internal')):
            raise ValueError()
        netloc = '[' + host + ']' if ':' in host else host
        if port != (443 if parts.scheme == 'https' else 80):
            netloc += ':' + str(port)
        return urlunsplit((parts.scheme, netloc, quote(parts.path or '/', safe="/%:@!$&'()*+,;=-._~"),
                           quote(parts.query, safe="%=&+;/:?@!$'()*,-._~"), ''))
    except (ValueError, UnicodeError):
        raise InternetError('Chỉ đọc URL HTTP/HTTPS công khai, không có tài khoản hoặc cổng riêng.')


def public_addresses(host, port):
    try:
        records = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        raise InternetError('Không phân giải được tên miền nguồn.')
    addresses = list(dict.fromkeys(record[4][0] for record in records))
    for address in addresses:
        ip = ipaddress.ip_address(address)
        ip = ip.ipv4_mapped if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped else ip
        if not ip.is_global or ip.is_multicast:
            raise InternetError('Từ chối địa chỉ nội bộ hoặc không công khai.')
    if not addresses:
        raise InternetError('Nguồn không có địa chỉ công khai.')
    return addresses


def _request(url, *, headers=None, max_bytes=MAX_FILE_BYTES, cancelled=None, deadline=None):
    for _redirect in range(5):
        checkpoint(cancelled)
        if deadline and monotonic() > deadline:
            raise InternetError('Đã hết thời gian đọc các nguồn internet.')
        url = normalize_url(url)
        parts = urlsplit(url)
        port = parts.port or (443 if parts.scheme == 'https' else 80)
        address = public_addresses(parts.hostname, port)[0]
        if parts.scheme == 'https':
            connection = http.client.HTTPSConnection(parts.hostname, port, timeout=10, context=ssl.create_default_context())
        else:
            connection = http.client.HTTPConnection(parts.hostname, port, timeout=10)
        # Pin the checked public IP while keeping original hostname for Host and TLS SNI.
        connection._create_connection = lambda _address, timeout, source_address=None: socket.create_connection((address, port), timeout, source_address)
        try:
            connection.request('GET', urlunsplit(('', '', parts.path or '/', parts.query, '')),
                               headers={'User-Agent': 'DauVet/1.1 (public document comparison)', 'Accept-Encoding': 'identity', **(headers or {})})
            response = connection.getresponse()
            info = {key.lower(): value for key, value in response.getheaders()}
            if response.status in (301, 302, 303, 307, 308):
                if not info.get('location'):
                    raise InternetError('Nguồn chuyển hướng không có địa chỉ đích.')
                # Never forward the search credential to a redirected hostname.
                if headers:
                    raise InternetError('Dịch vụ tìm kiếm trả chuyển hướng ngoài dự kiến.')
                url = urljoin(url, info['location'])
                continue
            if response.status != 200:
                raise InternetError(f'Nguồn trả HTTP {response.status}; không đọc nội dung bị chặn.')
            try:
                if int(info.get('content-length', 0)) > max_bytes:
                    raise InternetError('Nguồn vượt giới hạn tải xuống 6 MB.')
            except ValueError:
                raise InternetError('Nguồn có dung lượng không hợp lệ.')
            chunks, size = [], 0
            while True:
                checkpoint(cancelled)
                if deadline and monotonic() > deadline:
                    raise InternetError('Đã hết thời gian đọc nguồn internet.')
                chunk = response.read(min(65536, max_bytes + 1 - size))
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise InternetError('Nguồn vượt giới hạn tải xuống 6 MB.')
                chunks.append(chunk)
            return b''.join(chunks), info, url
        except (OSError, http.client.HTTPException) as error:
            raise InternetError('Không tải được nguồn internet hoặc kết nối đã hết thời gian.') from error
        finally:
            connection.close()
    raise InternetError('Nguồn chuyển hướng quá nhiều lần.')


class ReadableHTML(HTMLParser):
    ignored = {'script', 'style', 'nav', 'footer', 'header', 'aside', 'form', 'head', 'noscript', 'svg'}
    blocks = {'p', 'div', 'article', 'main', 'section', 'h1', 'h2', 'h3', 'h4', 'li', 'tr', 'blockquote', 'br'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.title, self.skip = [], [], []
        self.in_title = False
        self.author = ''

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'title':
            self.in_title = True
        if tag == 'meta' and attrs.get('name', '').lower() == 'author':
            self.author = attrs.get('content', '')[:255]
        if tag in self.ignored:
            self.skip.append(tag)
        if tag in self.blocks and not self.skip:
            self.parts.append('\n\n')

    def handle_endtag(self, tag):
        if tag == 'title':
            self.in_title = False
        if tag in self.skip:
            index = len(self.skip) - 1 - self.skip[::-1].index(tag)
            del self.skip[index:]
        if tag in self.blocks and not self.skip:
            self.parts.append('\n\n')

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)
        if not self.skip:
            self.parts.append(data)

    def content(self):
        paragraphs = [re.sub(r'\s+', ' ', part).strip() for part in ''.join(self.parts).split('\n\n')]
        return '\n\n'.join(part for part in paragraphs if part)


def query_samples(text):
    tokens = tokenize(text)
    if len(tokens) < 8:
        return []
    starts = list(dict.fromkeys([0, max(0, len(tokens)//2 - 9), max(0, len(tokens)-18)]))
    samples = []
    for start in starts:
        end = min(len(tokens), start + 18)
        phrase = text[tokens[start].start:tokens[end-1].end]
        phrase = re.sub(r'\s+', ' ', phrase).strip()[:240]
        if phrase and phrase not in samples:
            samples.append(phrase)
    return samples[:MAX_QUERIES]


def search_urls(queries, *, cancelled=None, deadline=None):
    key = os.environ.get('BRAVE_SEARCH_API_KEY', '').strip()
    if not key:
        raise InternetError('Chưa có BRAVE_SEARCH_API_KEY.')
    found, seen = [], set()
    for query in queries:
        checkpoint(cancelled)
        url = 'https://api.search.brave.com/res/v1/web/search?' + urlencode({'q': query, 'count': MAX_RESULTS, 'safesearch': 'moderate'})
        raw, _, _ = _request(url, headers={'X-Subscription-Token': key, 'Accept': 'application/json'},
                             max_bytes=2*1024*1024, cancelled=cancelled, deadline=deadline)
        try:
            response = json.loads(raw)
            results = response.get('web', {}).get('results', [])
            if not isinstance(results, list):
                raise ValueError()
        except (ValueError, AttributeError):
            raise InternetError('Dịch vụ tìm kiếm trả dữ liệu không hợp lệ.')
        for item in results:
            if not isinstance(item, dict):
                continue
            try:
                address = normalize_url(item.get('url'))
            except InternetError:
                continue
            if address not in seen:
                seen.add(address)
                found.append({'url': address, 'title': str(item.get('title') or '')[:255]})
        if len(found) >= MAX_RESULTS:
            break
    return found[:MAX_RESULTS]


def fetch_source(candidate, *, cancelled=None, deadline=None):
    raw, headers, url = _request(candidate['url'], cancelled=cancelled, deadline=deadline)
    mime = headers.get('content-type', '').split(';')[0].strip().lower()
    path = urlsplit(url).path.lower()
    title, author = candidate.get('title', ''), ''
    def budget(*_):
        checkpoint(cancelled)
        if deadline and monotonic() > deadline:
            raise InternetError('Đã hết thời gian đọc/OCR nguồn internet.')
    if raw.startswith(b'%PDF-') or mime == 'application/pdf':
        data = extract_bytes('internet.pdf', raw, is_cancelled=cancelled,
                             on_progress=budget)
    elif mime == 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' or path.endswith('.docx'):
        data = extract_bytes('internet.docx', raw, is_cancelled=cancelled, on_progress=budget)
    elif mime in ('text/html', 'application/xhtml+xml', 'text/plain') or (not mime and raw.lstrip().startswith(b'<')):
        charset = re.search(r'charset\s*=\s*[\"\']?([\w-]+)', headers.get('content-type', ''), re.I)
        meta_charset = re.search(br'charset\s*=\s*[\"\']?([\w-]+)', raw[:4096], re.I)
        encoding = charset.group(1) if charset else meta_charset.group(1).decode('ascii') if meta_charset else 'utf-8-sig'
        try:
            html = raw.decode(encoding, errors='replace')
        except LookupError:
            raise InternetError('Nguồn dùng bảng mã không được hỗ trợ.')
        if mime == 'text/plain':
            content = html
        else:
            parser = ReadableHTML();parser.feed(html)
            content = parser.content()
            title = ' '.join(''.join(parser.title).split())[:255] or title
            author = parser.author
            if title.strip().casefold() in ('just a moment...', 'access denied', 'robot check', 'checking your browser'):
                raise InternetError('Trang yêu cầu xác minh hoặc chặn truy cập tự động.')
        if len(content) > MAX_TEXT_CHARS:
            raise InternetError('Nội dung nguồn dài hơn 250.000 ký tự.')
        data = {'content': content, 'word_count': len(tokenize(content)), 'assets': [],
                'extraction': {'layout': simple_layout(content, 'web'), 'ocr_units': 0}, 'file_type': 'WEB'}
    else:
        raise InternetError('Nguồn không phải HTML, TXT, PDF hoặc DOCX có thể đọc.')
    if data['word_count'] < 3 and not data['assets']:
        raise InternetError('Nguồn không có đủ nội dung công khai để đối chiếu.')
    title = title or urlsplit(url).hostname
    title = ''.join(char for char in title if char.isprintable()).strip() or urlsplit(url).hostname
    return {**data, 'id': str(uuid5(NAMESPACE_URL, url)), 'filename': title[:245] + ' [Web]',
            'reference': {'title': title[:255], 'author': author, 'url': url,
                          'retrieved_at': datetime.now(timezone.utc).isoformat(),
                          'file_type': data['file_type'], 'extraction': data['extraction']}}


def discover(text, *, cancelled=None, on_progress=None):
    queries = query_samples(text)
    report = {'enabled': True, 'provider': 'Brave Search', 'queries': queries, 'sources': [], 'errors': [], 'status': 'completed'}
    if not queries:
        report.update(status='no_queries', error='Cần ít nhất 8 từ nhận diện để tìm nguồn văn bản trên internet.')
        return [], report
    deadline = monotonic() + 90
    try:
        candidates = search_urls(queries, cancelled=cancelled, deadline=deadline)
    except InternetError as error:
        report.update(status='failed', error=str(error))
        return [], report
    sources, seen = [], set()
    for index, candidate in enumerate(candidates):
        checkpoint(cancelled)
        if on_progress:
            on_progress(f'Đọc nguồn internet {index + 1}/{len(candidates)} · {urlsplit(candidate["url"]).hostname}')
        try:
            data = fetch_source(candidate, cancelled=cancelled, deadline=deadline)
            if data['id'] in seen:
                continue
            seen.add(data['id']);sources.append(data)
            report['sources'].append({key: data['reference'].get(key) for key in ('title', 'url', 'retrieved_at', 'file_type')})
        except (InternetError, DocumentError) as error:
            report['errors'].append({'url': candidate['url'], 'error': str(error)})
    if report['errors']:
        report['status'] = 'partial' if sources else 'failed'
    elif not sources:
        report['status'] = 'no_results'
    return sources, report
