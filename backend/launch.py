"""Start SEMLab: pick a free port, start the server and open the browser.

  python launch.py                      # this computer only (http://127.0.0.1:8000)
  python launch.py --share              # lab server on the network; needs SEMLAB_USERS="name:password,..."
  python launch.py --port 8100 --no-browser
"""
import argparse
import os
import socket
import sys
import asyncio
import webbrowser
from pathlib import Path


def free_port(host, start, tries=50):
    """First port from `start` that can be bound on `host`."""
    for port in range(start, start + tries):
        with socket.socket() as s:
            try:
                s.bind((host, port))
                return port
            except OSError:
                continue
    raise SystemExit(f'No free port between {start} and {start + tries - 1}.')


def check(host):
    """Refuse to listen on the network without accounts: anyone could read and upload files."""
    spec = os.environ.get('SEMLAB_USERS', '').strip()
    if spec:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from server import parse_users
        try:
            parse_users(spec)
        except ValueError as e:
            raise SystemExit(f'SEMLAB_USERS: {e}')
    if host not in ('127.0.0.1', 'localhost', '::1') and not spec:
        raise SystemExit('Sharing on the network needs accounts. Set SEMLAB_USERS, e.g.\n'
                         '  Windows:      set SEMLAB_USERS=aurelia:secret1,sam:secret2\n'
                         '  macOS/Linux:  export SEMLAB_USERS="aurelia:secret1,sam:secret2"\n'
                         'Each person then has a private workspace.')


def lan_address():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(('10.255.255.255', 1))
            return s.getsockname()[0]
    except OSError:
        return '127.0.0.1'


def main(argv=None):
    ap = argparse.ArgumentParser(description='Start Nanoveris Studio.')
    ap.add_argument('--share', action='store_true', help='listen on the network (needs SEMLAB_USERS)')
    ap.add_argument('--host', default=None)
    ap.add_argument('--port', type=int, default=8000)
    ap.add_argument('--no-browser', action='store_true')
    a = ap.parse_args(argv)
    host = a.host or ('0.0.0.0' if a.share else '127.0.0.1')
    check(host)
    port = free_port(host, a.port)
    os.chdir(Path(__file__).resolve().parent)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import uvicorn
    local = f'http://127.0.0.1:{port}/'
    print('Starting Nanoveris Studio. Your first start may take a moment...', flush=True)

    class Launcher(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets=sockets)
            if not self.started:
                return
            print(f'Nanoveris Studio is ready. Open {local}', flush=True)
            if host == '0.0.0.0':
                print(f'Colleagues on the same network open http://{lan_address()}:{port}/ and sign in with their SEMLAB_USERS name.')
            print('Keep this window open. Close it (or press Ctrl+C) to stop Nanoveris Studio.', flush=True)
            if not a.no_browser:
                asyncio.get_running_loop().run_in_executor(None, webbrowser.open, local)

    Launcher(uvicorn.Config('server:app', host=host, port=port, log_level='warning')).run()


if __name__ == '__main__':
    main()
