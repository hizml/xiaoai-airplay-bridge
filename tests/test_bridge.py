import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace
from xml.etree import ElementTree
from manager import discover, identity
from speaker import Speaker, endpoint, SERVICE
from relay import session
from privacy import inspect


class Bridge(unittest.TestCase):
    def test_local(self):
        ip = ".".join(map(str, [10, 0, 0, 8]))
        base = f"http://{ip}:9999"
        endpoint(base + "/s", ip)
        for url in [
            base + "0/x",
            base + "@example.org:9999/x",
            base.replace("http:", "https:") + "/x",
            "http://example.org:9999/x",
        ]:
            with self.assertRaises(ValueError):
                endpoint(url, ip)
        doc = ElementTree.fromstring(
            f"<root><device><manufacturer>Mi, Inc.</manufacturer><modelName>S12</modelName><friendlyName>demo</friendlyName><UDN>unit</UDN><service><serviceType>{SERVICE}</serviceType><controlURL>http://example.org:9999/c</controlURL></service></device></root>"
        )
        with patch("speaker.request", return_value=doc):
            with self.assertRaises(ValueError):
                Speaker(ip, base + "/unit")
        with self.assertRaises(ValueError):
            inspect(base.encode())

    def test_labels(self):
        a = SimpleNamespace(uid="one", name='room "demo" 1234')
        b = SimpleNamespace(uid="two", name='room "demo" 1234')
        self.assertNotEqual(identity(a)[0], identity(b)[0])
        self.assertEqual(identity(a)[1], "1234")
        a.name = "user name"
        self.assertNotIn("user", identity(a)[1])

    def test_allowlist(self):
        with (
            patch("manager.locations", return_value=[("a", "path"), ("b", "path")]),
            patch("manager.Speaker") as cls,
        ):
            cls.return_value.uid = "demo"
            self.assertEqual(len(discover("", {"a"})), 1)
            cls.assert_called_once_with("a", "path")

    def test_busy(self):
        speaker = Mock()
        speaker.idle.return_value = False
        session(speaker, None, None, None)
        speaker.call.assert_not_called()
