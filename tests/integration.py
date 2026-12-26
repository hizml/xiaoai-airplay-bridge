"""Run inside the packaged receiver on an isolated Docker network, without real hardware."""

import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import socket
import threading
import time
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

from speaker import GROUP, SERVICE

host = socket.gethostbyname(socket.gethostname())
received = threading.Event()
released = threading.Event()
state = {"uri": ""}


def fetch(uri):
    url = urlsplit(uri)
    client = http.client.HTTPConnection(url.hostname, url.port, timeout=8)
    client.request("GET", "/invalid")
    assert client.getresponse().status == 403
    client.close()
    client.request("GET", url.path)
    response = client.getresponse()
    assert response.status == 200 and response.getheader("Content-Type") == "audio/mpeg"
    if len(response.read(4096)) == 4096:
        received.set()
    response.read()
    client.close()


class SpeakerAPI(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, xml):
        data = xml.encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        name = self.path[1:]
        self.respond(
            f"<root><device><manufacturer>Mi, Inc.</manufacturer><modelName>S12</modelName><friendlyName>Test</friendlyName><UDN>uuid:{name}</UDN><serviceList><service><serviceType>{SERVICE}</serviceType><controlURL>/control</controlURL></service></serviceList></device></root>"
        )

    def do_POST(self):
        req = ET.fromstring(self.rfile.read(int(self.headers["Content-Length"])))[0][0]
        op = req.tag.split("}")[-1]
        reply = ""
        if op == "GetTransportInfo":
            reply = "<CurrentTransportState>STOPPED</CurrentTransportState>"
        elif op == "SetAVTransportURI":
            state["uri"] = req.findtext("CurrentURI")
        elif op == "Play":
            threading.Thread(target=fetch, args=(state["uri"],), daemon=True).start()
        elif op == "GetMediaInfo":
            reply = f"<CurrentURI>{state['uri']}</CurrentURI>"
        elif op == "Stop":
            released.set()
        self.respond(f"<Envelope><Body><Response>{reply}</Response></Body></Envelope>")


def respond():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("", GROUP[1]))
    sock.setsockopt(
        socket.IPPROTO_IP,
        socket.IP_ADD_MEMBERSHIP,
        socket.inet_aton(GROUP[0]) + socket.inet_aton(host),
    )
    while True:
        packet, addr = sock.recvfrom(8192)
        if packet.startswith(b"M-SEARCH"):
            for name in ("left", "right", "left"):
                sock.sendto(
                    f"HTTP/1.1 200 OK\r\nLOCATION: http://{host}:9999/{name}\r\n\r\n".encode(),
                    addr,
                )


def ready():
    try:
        for port in (18000, 18001):
            with socket.create_connection((host, port), timeout=1) as s:
                s.sendall(b"OPTIONS * RTSP/1.0\r\nCSeq: 1\r\n\r\n")
                if not s.recv(128).startswith(b"RTSP/1.0 200"):
                    return False
        return True
    except OSError:
        return False


server = ThreadingHTTPServer((host, 9999), SpeakerAPI)
for fn in (server.serve_forever, respond):
    threading.Thread(target=fn, daemon=True).start()
for _ in range(60):
    if ready():
        break
    time.sleep(1)
else:
    raise RuntimeError("two receiver ports not ready")
fifos = list(Path("/tmp").glob("*/audio"))
assert len(fifos) == 2 and all(p.is_fifo() for p in fifos)
with open(fifos[0], "wb", buffering=0) as sink:
    for _ in range(60):
        sink.write(bytes(3528))
        time.sleep(0.02)
assert received.wait(5), "missing MP3"
assert released.wait(12), "speaker not released"
print(
    "PASS: SSDP, duplicate filtering, two RTSP endpoints, PCM to MP3, restricted GET, Stop"
)
