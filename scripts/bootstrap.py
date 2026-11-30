"""Prepare or repair the project's virtual environment on the current machine."""
from __future__ import annotations

import hashlib
from pathlib import Path
import subprocess
import sys
import venv


ROOT = Path(__file__).resolve().parents[1]


def prepare() -> Path:
    if sys.version_info < (3, 11):
        raise RuntimeError('Can Python 3.11 tro len.')
    environment = ROOT / '.venv'
    python = environment / ('Scripts/python.exe' if sys.platform == 'win32' else 'bin/python')
    healthy = False
    if python.is_file():
        try:
            healthy = subprocess.run(
                [str(python), '-c', 'import sys; assert sys.version_info >= (3, 11)'],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15,
            ).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            pass
    if not healthy:
        if environment.resolve() != ROOT / '.venv' or environment.is_symlink():
            raise RuntimeError('Duong dan .venv khong hop le.')
        print('[Dau Vet] Tao lai moi truong Python cho may nay.', flush=True)
        venv.EnvBuilder(with_pip=True, clear=True).create(environment)
    requirements = ROOT / 'backend' / 'requirements.txt'
    stamp = environment / '.dauvet-requirements'
    digest = hashlib.sha256(requirements.read_bytes()).hexdigest()
    pip_ready = subprocess.run([str(python), '-m', 'pip', '--version'],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    if not pip_ready:
        subprocess.run([str(python), '-m', 'ensurepip', '--upgrade'], check=True)
    installed = subprocess.run(
        [str(python), '-c', 'import flask, sqlalchemy, dotenv, docx, fitz, reportlab, regex, waitress, psycopg, PIL'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).returncode == 0
    if not installed or not stamp.is_file() or stamp.read_text() != digest:
        subprocess.run([str(python), '-m', 'pip', 'install', '-r', str(requirements)], check=True)
        stamp.write_text(digest)
    subprocess.run([str(python), '-m', 'pip', 'check'], check=True)
    subprocess.run([str(python), str(ROOT / 'scripts' / 'setup_ocr.py')], check=True)
    return python


if __name__ == '__main__':
    try:
        prepare()
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f'[LOI] Khong chuan bi duoc moi truong: {exc}', file=sys.stderr)
        raise SystemExit(1)
