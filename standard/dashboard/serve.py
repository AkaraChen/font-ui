"""Static preview. Revalidate the entry document as well as subresources."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


class Preview(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def list_directory(self, path):
        self.send_error(404)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--bind", default="127.0.0.1")
    args.add_argument("--port", type=int, default=8192)
    args.add_argument("--directory", default="dist/standard-dashboard")
    options = args.parse_args()
    handler = partial(Preview, directory=options.directory)
    with ThreadingHTTPServer((options.bind, options.port), handler) as server:
        server.serve_forever()
