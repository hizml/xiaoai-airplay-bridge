"""One in-memory MP3 stream per active receiver. Never stop someone else's media."""

import contextlib
import os
import queue
import secrets
import select
import socket
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

from speaker import Speaker


def session(s, pcm, first, stop, timeout=6):
    if not s.idle():
        return
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect((s.ip, 9999))
        host = sock.getsockname()[0]
    path = "/" + secrets.token_hex(16) + ".mp3"
    chunks = queue.Queue(240)
    closed = threading.Event()

    class Stream(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.client_address[0] != s.ip or self.path != path:
                return self.send_error(403)
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Connection", "close")
            self.end_headers()
            if self.command == "HEAD":
                return
            try:
                while not closed.is_set():
                    data = chunks.get(timeout=3)
                    if not data:
                        break
                    self.wfile.write(data)
            except (OSError, queue.Empty):
                pass

        do_HEAD = do_GET

    class Server(HTTPServer):
        def verify_request(self, request, addr):
            request.settimeout(3)
            return addr[0] == s.ip

        def handle_error(self, *args):
            pass

    with Server((host, 0), Stream) as server:
        url = f"http://{host}:{server.server_port}{path}"

        def play():
            try:
                if not s.idle() or closed.is_set():
                    closed.set()
                    return
                s.call("SetAVTransportURI", CurrentURI=url, CurrentURIMetaData="")
                if not closed.is_set():
                    s.call("Play", Speed=1)
            except Exception:
                print("Speaker rejected stream", flush=True)
                closed.set()

        args = [
            "lame",
            "--silent",
            "-r",
            "-s",
            "44.1",
            "--bitwidth",
            "16",
            "-m",
            "s",
            "-b",
            "192",
            "-",
            "-",
        ]
        with subprocess.Popen(
            args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0
        ) as enc:
            thread = threading.Thread(
                target=server.serve_forever, args=(0.15,), daemon=True
            )
            starter = threading.Thread(target=play, daemon=True)
            thread.start()
            starter.start()
            stamp = time.monotonic()
            data = first
            try:
                while (
                    not (stop.is_set() or closed.is_set())
                    and time.monotonic() - stamp < timeout
                ):
                    if data:
                        enc.stdin.write(data)
                        data = b""
                        stamp = time.monotonic()
                    ready = select.select([pcm, enc.stdout], [], [], 0.25)[0]
                    if enc.stdout in ready:
                        block = enc.stdout.read(4096)
                        if not block:
                            break
                        chunks.put_nowait(block)
                    if pcm in ready:
                        data = os.read(pcm, 8192)
            finally:
                closed.set()
                enc.terminate()
                with contextlib.suppress(queue.Full):
                    chunks.put_nowait(None)
                starter.join(4)
                server.shutdown()
                if s.call("GetMediaInfo").get("CurrentURI") == url:
                    s.call("Stop")


def relay(device, fifo, stop):
    pcm = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    try:
        while not stop.is_set():
            if not select.select([pcm], [], [], 0.5)[0]:
                continue
            first = os.read(pcm, 8192)
            if not first:
                continue
            try:
                current = Speaker(device.ip, device.url)
                if current.uid == device.uid:
                    session(current, pcm, first, stop)
            except Exception as exc:
                print("Stream ended:", type(exc).__name__, flush=True)
            # Drain a busy or disconnected stream. Do not retry and interrupt a new source.
            while not stop.is_set() and select.select([pcm], [], [], 0.5)[0]:
                os.read(pcm, 65536)
    finally:
        os.close(pcm)
