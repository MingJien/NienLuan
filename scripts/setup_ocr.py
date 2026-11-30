"""Install official, pinned Tesseract language data. No executable is required by PyMuPDF."""
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
MODELS = {
    'vie.traineddata': ('tessdata_best', 'e12c65a915945e4c28e237a9b52bc4a8f39a0cec', 'b6b49293d95d0b6dbd8780174627e82c75be957b6f4ed9862155540d6b00bb45'),
    'eng.traineddata': ('tessdata_fast', '87416418657359cb625c412a48b6e1d6d41c29bd', '7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2'),
    'LICENSE': ('tessdata_best', 'e12c65a915945e4c28e237a9b52bc4a8f39a0cec', 'cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30'),
}


def prepare():
    target = ROOT / 'instance' / 'tessdata'
    target.mkdir(parents=True, exist_ok=True)
    manifest = {'profile': 'best_vie_fast_eng_v1', 'files': {}}
    for name, (repository, revision, expected) in MODELS.items():
        path = target / name
        url = f'https://raw.githubusercontent.com/tesseract-ocr/{repository}/{revision}/{name}'
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            with urlopen(url, timeout=60) as response:
                data = response.read(20 * 1024 * 1024 + 1)
            if hashlib.sha256(data).hexdigest() != expected:
                raise RuntimeError(f'OCR model checksum mismatch: {name}')
            temporary = path.with_suffix('.download')
            temporary.write_bytes(data)
            temporary.replace(path)
        manifest['files'][name] = {'url': url, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
        print(f'[OCR] {name}: {path.stat().st_size} bytes', flush=True)
    (target / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    return target


if __name__ == '__main__':
    prepare()
