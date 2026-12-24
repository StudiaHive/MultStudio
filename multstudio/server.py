import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from multstudio import config as config_store
from multstudio.orchestrator import cancel, get_job, list_jobs, stitch_episode, submit, submit_chain


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        return

    def _send(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS")
        self.end_headers()
        self.wfile.write(raw)

    def do_OPTIONS(self) -> None:
        self._send(200, {"ok": True})

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/api/health":
            cfg = config_store.load()
            self._send(200, {"ok": True, "name": "МультСтудия", "memory_mode": cfg.get("memory_mode")})
            return
        if path == "/api/jobs":
            self._send(200, {"jobs": list_jobs()})
            return
        if path.startswith("/api/jobs/"):
            job = get_job(path.split("/")[3])
            self._send(200 if job else 404, job or {"error": "Нет такой задачи"})
            return
        if path == "/api/config":
            self._send(200, config_store.load())
            return
        self._send(404, {"error": "Неизвестный адрес"})

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length).decode("utf-8") if length else "{}"
        try:
            payload = json.loads(raw or "{}")
        except json.JSONDecodeError:
            self._send(400, {"error": "Нужен JSON"})
            return
        path = self.path.split("?", 1)[0]
        try:
            if path == "/api/stitch":
                episode = stitch_episode(list(payload.get("files") or []), str(payload.get("dest") or ""))
                self._send(200, {"file": episode})
                return
            if path == "/api/chain":
                ids = submit_chain(payload)
                self._send(202, {"ids": ids})
                return
            if path == "/api/jobs":
                ids = submit(payload)
                self._send(202, {"ids": ids})
                return
            if path.endswith("/cancel") and path.startswith("/api/jobs/"):
                cancel(path.split("/")[3])
                self._send(200, {"ok": True})
                return
        except Exception as error:
            self._send(400, {"error": str(error)})
            return
        self._send(404, {"error": "Неизвестный адрес"})

    def do_PUT(self) -> None:
        if self.path.split("?", 1)[0] != "/api/config":
            self._send(404, {"error": "Неизвестный адрес"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        current = config_store.load()
        current.update(payload)
        config_store.save(current)
        self._send(200, current)


def serve(host: str = "127.0.0.1", port: int = 7865) -> None:
    ThreadingHTTPServer((host, port), Handler).serve_forever()
