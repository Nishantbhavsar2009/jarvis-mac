"""Secrets in the macOS login Keychain (generic passwords), through Apple's own `security` tool.

Values travel on stdin (`security -i`), never on a command line other processes could read.
Tests and preview builds (ATTICUS_DIR set) use a private file in that folder instead, so they never touch the real Keychain.
"""
import json
import os
import subprocess

SERVICE = 'Jarvis Notes'


def _test_file():
    root = os.environ.get('ATTICUS_DIR')
    return os.path.join(root, 'keychain-test.json') if root else None


def _quote(text):
    return '"' + str(text).replace('\\', '\\\\').replace('"', '\\"') + '"'


def _test_load(path):
    try:
        with open(path) as f: return json.load(f)
    except (OSError, ValueError): return {}


def _test_save(path, data):
    with open(path, 'w') as f: json.dump(data, f)
    os.chmod(path, 0o600)


def set(account, value, service=SERVICE):
    """Save (or replace) one secret. True when stored."""
    path = _test_file()
    if path:
        data = _test_load(path); data[f'{service}\0{account}'] = str(value); _test_save(path, data); return True
    if '\n' in str(value) or '\n' in str(account): return False
    command = f'add-generic-password -U -s {_quote(service)} -a {_quote(account)} -w {_quote(value)}\n'
    r = subprocess.run(['/usr/bin/security', '-i'], input=command, capture_output=True, text=True, timeout=10)
    return r.returncode == 0 and 'error' not in (r.stderr or '').lower()


def get(account, service=SERVICE):
    """The secret, or None."""
    path = _test_file()
    if path: return _test_load(path).get(f'{service}\0{account}')
    r = subprocess.run(['/usr/bin/security', 'find-generic-password', '-s', service, '-a', account, '-w'],
                       capture_output=True, text=True, timeout=10)
    return r.stdout.rstrip('\n') if r.returncode == 0 else None


def delete(account, service=SERVICE):
    path = _test_file()
    if path:
        data = _test_load(path); found = data.pop(f'{service}\0{account}', None) is not None; _test_save(path, data); return found
    return subprocess.run(['/usr/bin/security', 'delete-generic-password', '-s', service, '-a', account],
                          capture_output=True, timeout=10).returncode == 0
