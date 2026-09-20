"""Loopback-only, latest-state SSE bridge. Never transfers PCM or recordings."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import threading
import time
from urllib.parse import urlsplit, unquote


class Stage:
    def __init__(self, clock=time.perf_counter):
        self.clock = clock
        self.condition = threading.Condition()
        self.closed = False
        self.revision = 0
        self.generation = 0
        self.count = 0
        self.state = "waiting"
        self.bpm = None
        self.beat = None
        self.server = None

    def publish(self, event):
        kind = event['type']
        if kind not in ('loading', 'beat', 'state', 'status', 'finished', 'error'):
            return
        with self.condition:
            if kind == 'loading':
                self.generation += 1
                self.count = 0
                self.beat, self.bpm, self.state = None, None, 'waiting'
            elif kind in ('finished', 'error'):
                self.state, self.beat, self.bpm = 'stopped', None, None
            elif kind == 'beat':
                self.count = event['beat_index']
                lag = max(0, event['emitted_time_ms'] - event['beat_time_ms'])
                self.beat = {'index': event['beat_index'], 'at': self.clock() - lag / 1000,
                             'output_lag_ms': lag}
                self.bpm, self.state = event.get('bpm'), event['state']
            else:
                bpm = event.get('bpm', self.bpm)
                if self.state == event['state'] and self.bpm == bpm:
                    return
                self.state, self.bpm = event['state'], bpm
                if self.state == 'waiting':
                    self.beat, self.bpm = None, None
            self.revision += 1
            self.condition.notify_all()

    def snapshot(self):
        with self.condition:
            beat = None if self.beat is None else {
                'index': self.beat['index'],
                'age_ms': max(0, (self.clock() - self.beat['at']) * 1000),
                'output_lag_ms': self.beat['output_lag_ms']}
            return {'revision': self.revision, 'generation': self.generation,
                    'count': self.count,
                    'state': self.state, 'bpm': self.bpm, 'beat': beat}

    def start(self):
        if self.server:
            return self.url
        stage = self
        root = Path(__file__).parent / 'avatar'

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                # Reject cross-origin / DNS-rebinding reads; no CORS, no controls.
                if self.headers.get('Host') != urlsplit(stage.url).netloc:
                    self.send_error(403)
                    return
                if self.headers.get('Origin') not in (None, stage.url.rstrip('/')):
                    self.send_error(403)
                    return
                path = unquote(urlsplit(self.path).path)
                if path == '/events':
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/event-stream')
                    self.send_header('Cache-Control', 'no-store')
                    self.end_headers()
                    revision = -1
                    try:
                        while not stage.closed:
                            with stage.condition:
                                stage.condition.wait_for(lambda: stage.revision != revision or stage.closed, timeout=.5)
                                if stage.closed:
                                    break
                                data = stage.snapshot()
                            revision = data['revision']
                            self.wfile.write(('data: ' + json.dumps(data) + '\n\n').encode())
                            self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError, TimeoutError):
                        pass
                    return
                target = (root / (path.lstrip('/') or 'index.html')).resolve()
                if not target.is_relative_to(root.resolve()) or not target.is_file():
                    self.send_error(404)
                    return
                content = target.read_bytes()
                self.send_response(200)
                self.send_header('Content-Type', mimetypes.guess_type(target)[0] or 'application/octet-stream')
                self.send_header('Content-Length', str(len(content)))
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.send_header('Cache-Control', 'no-cache')
                self.end_headers()
                self.wfile.write(content)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.url = f'http://127.0.0.1:{self.server.server_port}/'
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self.url

    def close(self):
        with self.condition:
            self.closed = True
            self.condition.notify_all()
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(timeout=2)
