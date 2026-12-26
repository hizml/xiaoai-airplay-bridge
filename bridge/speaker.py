"""Local S12 discovery and AVTransport. No proxies, redirects or remote control URLs."""

import http.client
import ipaddress
import socket
import time
import xml.etree.ElementTree as ET
from urllib.parse import urljoin, urlsplit
from xml.sax.saxutils import escape

SERVICE = "urn:schemas-upnp-org:service:AVTransport:1"
GROUP = ("239.255.255.250", 1900)
SEARCH = (
    b"M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n"
    b'MAN: "ssdp:discover"\r\nMX: 1\r\nST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n\r\n'
)
LIMIT = 256 * 1024


def endpoint(url, peer):
    u = urlsplit(url)
    ip = ipaddress.IPv4Address(peer)
    if (
        u.scheme != "http"
        or u.netloc != f"{ip}:9999"
        or not ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_unspecified
        or ip.is_multicast
        or u.fragment
        or not u.path.startswith("/")
        or u.path.startswith("//")
    ):
        raise ValueError("not a local renderer endpoint")
    return u


def locations(interface, seconds=3):
    result = set()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((interface, 0))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        if interface:
            sock.setsockopt(
                socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(interface)
            )
        for _ in range(2):
            sock.sendto(SEARCH, GROUP)
        until = time.monotonic() + seconds
        while time.monotonic() < until and len(result) < 24:
            sock.settimeout(max(0.001, until - time.monotonic()))
            try:
                data, (peer, _) = sock.recvfrom(8192)
            except socket.timeout:
                break
            for line in data.decode("latin1").splitlines():
                k, _, url = line.partition(":")
                if k.lower() != "location":
                    continue
                try:
                    endpoint(url.strip(), peer)
                except ValueError:
                    continue
                result.add((peer, url.strip()))
    return sorted(result)


def request(ip, url, body=None, headers=None):
    u = endpoint(url, ip)
    conn = http.client.HTTPConnection(ip, 9999, timeout=3)
    try:
        conn.request(
            "POST" if body else "GET",
            u.path + ("?" + u.query if u.query else ""),
            body,
            headers or {},
        )
        r = conn.getresponse()
        if r.status != 200:
            raise OSError("UPnP request failed")
        raw = r.read(LIMIT + 1)
        if len(raw) > LIMIT or b"<!DOCTYPE" in raw.upper():
            raise ValueError("invalid document")
        return ET.fromstring(raw)
    finally:
        conn.close()


class Speaker:
    def __init__(self, ip, url):
        self.ip, self.url = ip, url
        doc = request(ip, url)
        if (
            doc.findtext(".//{*}manufacturer") != "Mi, Inc."
            or doc.findtext(".//{*}modelName") != "S12"
        ):
            raise ValueError("not an S12")
        self.name = doc.findtext(".//{*}friendlyName") or ""
        self.uid = doc.findtext(".//{*}UDN") or ""
        if not self.name or not self.uid:
            raise ValueError("missing identity")
        for s in doc.findall(".//{*}service"):
            if s.findtext("{*}serviceType") == SERVICE and s.findtext("{*}controlURL"):
                self.control = urljoin(url, s.findtext("{*}controlURL"))
                endpoint(self.control, ip)
                return
        raise ValueError("missing AVTransport")

    def call(self, action, **args):
        xml = "".join(f"<{k}>{escape(str(v))}</{k}>" for k, v in args.items())
        data = f'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body><u:{action} xmlns:u="{SERVICE}"><InstanceID>0</InstanceID>{xml}</u:{action}></s:Body></s:Envelope>'
        result = request(
            self.ip,
            self.control,
            data.encode(),
            {
                "Content-Type": 'text/xml; charset="utf-8"',
                "SOAPAction": f'"{SERVICE}#{action}"',
            },
        )
        return {x.tag.split("}")[-1]: x.text for x in result[0][0]}

    def idle(self):
        return self.call("GetTransportInfo").get("CurrentTransportState") in (
            "STOPPED",
            "NO_MEDIA_PRESENT",
        )
