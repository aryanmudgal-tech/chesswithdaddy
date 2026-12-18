"""Render a reviewed game as a square MP4. Run `python make_video.py --help` for the options."""

import argparse
import json
import math
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from chessmatch.book import REVIEWS
from chessmatch.server import PIECES

ROOT = Path(__file__).resolve().parent
VIDEO = ROOT / "video"
MEDIA = ROOT / "media"
SIZE = 1080
WAIT_MS = 5 * 60 * 1000
PAGES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/video.js": ("video.js", "text/javascript; charset=utf-8"),
    "/video.css": ("video.css", "text/css; charset=utf-8"),
}


def read_options(args: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render a reviewed game as a square MP4 for social media.")
    parser.add_argument("game", help="a game made ready with review.py, for example 2026-12-17-152606-fable-vs-astra")
    parser.add_argument("--name", help="file name for the video, without .mp4 (default: the game's name)")
    parser.add_argument("--fps", type=int, default=30, help="frames a second (default: 30)")
    parser.add_argument("--port", type=int, default=0, help="port for --preview (default: any free one)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preview", action="store_true", help="serve the page to play and scrub in a browser")
    mode.add_argument("--stills", metavar="SECONDS", help="save single frames at these times, e.g. 2,6.5,40")
    return parser.parse_args(args)


def serve(review: bytes, port: int = 0) -> tuple[ThreadingHTTPServer, str]:
    """Serve the video page and one game's review on this computer only."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urlsplit(self.path).path
            if path in PAGES:
                name, kind = PAGES[path]
                self._send(200, kind, (VIDEO / name).read_bytes())
            elif path == "/review.json":
                self._send(200, "application/json", review)
            elif path in PIECES:
                self._send(200, "image/svg+xml", PIECES[path].encode())
            else:
                self._send(404, "text/plain", b"Not found")

        def _send(self, status, kind, body):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = Server(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"


class Server(ThreadingHTTPServer):
    request_queue_size = 64  # the page asks for all twelve pieces at once; the default queue holds five


def ffmpeg_command(output: Path, fps: int) -> list[str]:
    """Read PNG frames from stdin and write an MP4 that plays anywhere, X included."""
    return [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "image2pipe", "-c:v", "png", "-framerate", str(fps), "-i", "-",
        "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p",
        "-r", str(fps), "-movflags", "+faststart", str(output),
    ]


def open_page(playwright, address: str):
    browser = playwright.chromium.launch(channel="chrome")  # the Chrome already on this computer
    page = browser.new_page(viewport={"width": SIZE, "height": SIZE}, device_scale_factor=1)
    page.set_default_timeout(WAIT_MS)  # a busy computer can stall a screenshot for a while
    page.goto(f"{address}/?capture")
    duration = page.evaluate("window.videoReady")
    return browser, page, duration


def frame(page, t: float) -> bytes:
    """One PNG of the video at t seconds, trying a second time if the browser stalls."""
    for attempt in range(2):
        try:
            page.evaluate("t => window.renderAt(t)", t)
            return page.screenshot(type="png", clip={"x": 0, "y": 0, "width": SIZE, "height": SIZE})
        except Exception:
            if attempt:
                raise
    raise AssertionError("unreachable")


def render(address: str, name: str, fps: int) -> None:
    from playwright.sync_api import sync_playwright

    MEDIA.mkdir(exist_ok=True)
    output = MEDIA / f"{name}.mp4"
    partial = MEDIA / f"{name}.partial.mp4"  # renamed to the real name only once every frame is in
    with sync_playwright() as playwright:
        browser, page, duration = open_page(playwright, address)
        total = math.ceil(duration * fps)
        encoder = subprocess.Popen(ffmpeg_command(partial, fps), stdin=subprocess.PIPE)
        try:
            for number in range(total):
                encoder.stdin.write(frame(page, number / fps))
                if number % fps == 0 or number == total - 1:
                    print(f"\r  {number + 1} of {total} frames", end="", flush=True)
        except BaseException:
            encoder.kill()
            encoder.wait()
            partial.unlink(missing_ok=True)
            print(f"\nStopped before the end, so no video was saved.", file=sys.stderr)
            raise
        encoder.stdin.close()
        if encoder.wait() != 0:
            partial.unlink(missing_ok=True)
            sys.exit("ffmpeg couldn't make the video.")
        partial.replace(output)
        (MEDIA / f"{name}-review.png").write_bytes(frame(page, duration - 0.01))
        browser.close()
    print(f"\nSaved {output.relative_to(ROOT)} and media/{name}-review.png")


def stills(address: str, name: str, moments: list[float]) -> None:
    from playwright.sync_api import sync_playwright

    folder = MEDIA / "stills"
    folder.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser, page, _duration = open_page(playwright, address)
        for t in moments:
            path = folder / f"{name}-{t:06.2f}s.png"
            path.write_bytes(frame(page, t))
            print(path.relative_to(ROOT))
        browser.close()


def main(args: list[str] | None = None) -> None:
    options = read_options(args)
    game_id = Path(options.game).stem
    path = REVIEWS / f"{game_id}.json"
    if not path.exists():
        sys.exit(f"{game_id} hasn't been reviewed yet. Run `python review.py {game_id}` first.")
    review = path.read_bytes()
    json.loads(review)  # fail early on a broken file
    name = options.name or game_id
    server, address = serve(review, options.port if options.preview else 0)
    try:
        if options.preview:
            print(f"Open {address} to play the video. Press Ctrl+C to stop.", flush=True)
            threading.Event().wait()
        elif options.stills:
            stills(address, name, [float(t) for t in options.stills.split(",")])
        else:
            render(address, name, options.fps)
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
