"""Serving the dashboard to this computer only, refreshing it, and keeping the last figures."""
import json
import sys
import threading
import webbrowser
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import asdict
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from yt_shorts import ShortsError, account
from yt_shorts.dashboard import youtube
from yt_shorts.dashboard.figures import Answers, Day, Video, Watched, present

SAVED = "dashboard.json"
PAGE = Path(__file__).parent / "page"
# Nothing else in the project can be asked for.
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/page.js": ("page.js", "text/javascript; charset=utf-8"),
    "/figtree.woff2": ("figtree.woff2", "font/woff2"),
}
HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; "
                               "connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; "
                               "frame-ancestors 'none'",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


def now() -> datetime:
    return datetime.now().astimezone()


def run(root: Path, *, sign_in: bool = False) -> None:
    """Open the dashboard in the browser and serve it until Ctrl+C."""
    local = root / ".local"
    youtube.upload_channel(local)
    if sign_in:
        channel = youtube.sign_in(root / "client_secrets.json", local)
        print(f"signed in; the dashboard can read {channel.title} and change nothing")
    elif not (local / youtube.TOKEN).exists():
        raise account.SignInNeeded(f"the dashboard needs its own read-only sign-in; {youtube.SIGN_IN}")
    with Server(Dashboard(local)) as server:
        print(f"the dashboard is at {server.url}\npress Ctrl+C to stop it", flush=True)
        try:
            webbrowser.open(server.url)
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nstopped")


def save(local: Path, answers: Answers) -> None:
    account.write_private(local / SAVED, json.dumps(asdict(answers)))


def load(local: Path) -> Answers | None:
    """The last figures, unless they are missing, damaged or another channel's."""
    try:
        saved = json.loads((local / SAVED).read_text(encoding="utf-8"))
        answers = Answers(**saved | {
            "videos": [Video(**v) for v in saved["videos"]],
            "days": [Day(**d) for d in saved["days"]],
            "watched": {video_id: Watched(**w) for video_id, w in saved["watched"].items()}})
        present(answers, now())  # figures that can't be shown are as good as damaged
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None
    return answers if answers.channel_id == youtube.upload_channel(local).id else None


class Dashboard:
    def __init__(self, local: Path, clock: Callable[[], datetime] | None = None):
        self._local, self._clock = local, clock or now
        self._lock, self._running = threading.Lock(), None

    def state(self, problem: str | None = None) -> dict:
        answers = load(self._local)
        figures = present(answers, self._clock()) if answers else None
        return {"figures": figures, "problem": problem and _explain(problem, figures)}

    def refresh(self) -> dict:
        """Ask YouTube again. Pages that ask while it is running share the one answer."""
        with self._lock:
            running = self._running
            if not running:
                mine = self._running = Future()
        if running:
            return running.result()
        try:
            state = self._refresh()
        except BaseException as e:
            mine.set_exception(e)
            raise
        else:
            mine.set_result(state)
            return state
        finally:
            with self._lock:
                self._running = None

    def _refresh(self) -> dict:
        try:
            save(self._local, youtube.fetch(self._local, self._clock()))
        except ShortsError as e:
            return self.state(str(e))
        return self.state()


def _explain(problem: str, figures: dict | None) -> str:
    words = f"{problem[0].upper()}{problem[1:]}.".replace("'", "’")
    if figures:
        updated = figures["updated"]
        words += f" Still showing the figures {updated[0].lower()}{updated[1:]}."
    return words


class Server(ThreadingHTTPServer):
    daemon_threads = True  # a refresh still waiting for YouTube doesn't hold up Ctrl+C

    def __init__(self, dashboard: Dashboard):
        super().__init__(("127.0.0.1", 0), _Handler)  # this computer only, on any free port
        self.dashboard = dashboard
        self.url = f"http://127.0.0.1:{self.server_port}/"

    def handle_error(self, request, client_address):
        if not isinstance(sys.exception(), ConnectionError):  # only a page closed before its answer came
            super().handle_error(request, client_address)


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if not self._from_here():
            return self._reply(403, "text/plain; charset=utf-8", b"Only the dashboard's own page can ask for this.")
        if self.path == "/figures":
            return self._reply_json(self.server.dashboard.state())
        if self.path in FILES:
            name, kind = FILES[self.path]
            return self._reply(200, kind, (PAGE / name).read_bytes())
        self._reply(404, "text/plain; charset=utf-8", b"There is nothing here.")

    def do_POST(self):
        if not self._from_here():
            return self._reply(403, "text/plain; charset=utf-8", b"Only the dashboard's own page can ask for this.")
        if self.path == "/refresh":
            return self._reply_json(self.server.dashboard.refresh())
        self._reply(404, "text/plain; charset=utf-8", b"There is nothing here.")

    def _from_here(self) -> bool:
        """Whether this was addressed to the dashboard, by the dashboard's own page or by the user.

        Any website open in the browser can send requests to this computer, and a
        website can also make its own name point here. Browsers say where a request
        was addressed and where it came from, and a page can't change either.
        """
        names = {f"{host}:{self.server.server_port}" for host in ("127.0.0.1", "localhost")}
        host, origin = self.headers.get("Host"), self.headers.get("Origin")
        return (host in names
                and (origin is None or origin == f"http://{host}")
                and self.headers.get("Sec-Fetch-Site") in (None, "same-origin", "none"))

    def _reply_json(self, body: dict) -> None:
        self._reply(200, "application/json; charset=utf-8", json.dumps(body).encode())

    def _reply(self, status: int, kind: str, body: bytes) -> None:
        self.send_response(status)
        for name, value in {**HEADERS, "Content-Type": kind, "Content-Length": str(len(body))}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:
        pass  # the terminal only shows how to stop the dashboard
