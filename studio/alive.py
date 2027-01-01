"""One file in, animated GLB out. No visual reasoning needed by the caller."""
import argparse
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from shutil import which
from threading import Thread

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent


class Local(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@contextmanager
def studio():
    handler = partial(Local, directory=str(HERE))
    with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            browser = pw.chromium.launch(executable_path=which('chromium'))
            page = browser.new_page()
            page.set_default_timeout(10000)
            page.goto(f'http://127.0.0.1:{server.server_port}/')
            yield page, browser.version
            browser.close()
        finally:
            server.shutdown()


def export(page, path):
    with page.expect_download() as event:
        page.locator('#save').click()
    with path.open('xb') as output:
        output.write(event.value.path().read_bytes())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    with studio() as (page, _):
        page.locator('#file').set_input_files(args.source.resolve())
        page.wait_for_function("!document.querySelector('output').value.startsWith('Choose')")
        if page.locator('#save').is_disabled():
            raise SystemExit(page.locator('output').inner_text())
        export(page, args.output)
