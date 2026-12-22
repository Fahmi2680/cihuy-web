"""Jalankan 31 tes Black Box dengan DB dan server lokal terisolasi."""
import argparse
import json
import os
import secrets
import socket
import subprocess
import threading
import time
from urllib.request import urlopen

from seed_blackbox import ROOT, RANDOM_SEED, create_fixture


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=RANDOM_SEED)
    parser.add_argument('--port', type=int, default=0, help='Port Vite, 0 untuk otomatis')
    args = parser.parse_args()
    if args.port and not 49152 <= args.port <= 65535:
        parser.error('Gunakan 0 atau port uji 49152–65535.')
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', args.port))
        port = probe.getsockname()[1]
    front = ROOT / 'frontend'
    url = f'http://127.0.0.1:{port}'
    password = os.environ.get('BB_TEST_PASSWORD') or secrets.token_urlsafe(24)
    # Seed mengimpor server untuk fingerprint; origin dibaca saat impor pertama.
    os.environ.update(CIHUY_ALLOWED_ORIGINS=url, CIHUY_DEV_MODE='true', CIHUY_TEST_MODE='false')
    from backend import server
    db = create_fixture(args.seed, password)
    out = db.parent.parent / 'hasil'
    (out / 'screenshots').mkdir(parents=True)
    os.environ['CIHUY_DEV_MODE'] = 'true'
    with server.server(0, db) as http, (out / 'vite.log').open('wb') as log:
        if getattr(http, 'db_path', None) != str(db):
            raise SystemExit('Path DB server bukan fixture.')
        worker = threading.Thread(target=http.serve_forever)
        worker.start()
        vite = None
        try:
            env = dict(os.environ, CIHUY_BACKEND_TARGET=f'http://127.0.0.1:{http.server_port}')
            env.pop('BB_TEST_PASSWORD', None)
            vite = subprocess.Popen(['node', 'node_modules/vite/bin/vite.js', '--host',
                                     '127.0.0.1', '--port', str(port), '--strictPort'],
                                    cwd=front, env=env, stdout=log, stderr=subprocess.STDOUT)
            for _ in range(120):
                if vite.poll() is not None:
                    raise SystemExit(f'Vite berhenti. Lihat {log.name}')
                try:
                    with urlopen(url, timeout=1):
                        break
                except OSError:
                    time.sleep(0.25)
            else:
                raise SystemExit('Vite tidak siap.')
            env.update(BB_PORT=str(port), BB_RUN_ROOT=str(out), BB_TEST_PASSWORD=password,
                       BB_RESTORE_TARGET=str(db.parent / 'backup' / 'restore-test.sqlite'))
            result = subprocess.run(['node', 'node_modules/@playwright/test/cli.js', 'test',
                                     '-c', 'playwright.blackbox.config.ts', '--workers=1',
                                     '--retries=0', '--output', str(out / 'results')], cwd=front, env=env)
            if result.returncode:
                return result.returncode
            stats = json.loads((out / 'playwright-results.json').read_text(encoding='utf-8'))['stats']
            if stats['expected'] != 31 or any(stats[k] for k in ('skipped', 'unexpected', 'flaky')):
                raise SystemExit('Hasil tidak memenuhi syarat 31 tes lulus tanpa skip atau retry.')
            return 0
        finally:
            http.shutdown()
            worker.join()
            if vite is not None and vite.poll() is None:
                vite.terminate()
                try:
                    vite.wait(10)
                except subprocess.TimeoutExpired:
                    vite.kill()
                    vite.wait()


if __name__ == '__main__':
    raise SystemExit(main())
