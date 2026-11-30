import hashlib
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import sys


def test_copied_broken_environment_is_rebuilt(tmp_path, monkeypatch):
    path = Path(__file__).resolve().parents[2] / 'scripts/bootstrap.py'
    spec = importlib.util.spec_from_file_location('bootstrap_under_test', path)
    bootstrap = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bootstrap)
    bootstrap.ROOT = tmp_path
    requirements = tmp_path / 'backend/requirements.txt'
    requirements.parent.mkdir()
    requirements.write_text('Flask>=3.1,<4\n')
    python = tmp_path / '.venv' / ('Scripts/python.exe' if sys.platform == 'win32' else 'bin/python')
    python.parent.mkdir(parents=True)
    python.touch()
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=1 if len(calls) == 1 else 0)

    rebuilds = []
    class Builder:
        def __init__(self, **kwargs):
            assert kwargs == {'with_pip': True, 'clear': True}
        def create(self, folder):
            rebuilds.append(folder)

    monkeypatch.setattr(bootstrap.subprocess, 'run', run)
    monkeypatch.setattr(bootstrap.venv, 'EnvBuilder', Builder)
    assert bootstrap.prepare() == python
    assert rebuilds == [tmp_path / '.venv']
    assert any(args[1:4] == ['-m', 'pip', 'install'] for args in calls)
    assert (tmp_path / '.venv/.dauvet-requirements').read_text() == hashlib.sha256(requirements.read_bytes()).hexdigest()

    calls.clear()
    monkeypatch.setattr(bootstrap.subprocess, 'run', lambda args, **kwargs: calls.append(args) or SimpleNamespace(returncode=0))
    bootstrap.prepare()
    assert not any('install' in args for args in calls)
