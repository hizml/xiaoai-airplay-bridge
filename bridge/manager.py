"""Discover speakers at runtime and supervise a separate receiver for each UDN."""

import hashlib
import ipaddress
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import threading
from relay import relay
from speaker import Speaker, locations


def identity(device):
    key = hashlib.sha256(("xiaoai-ap2/" + device.uid).encode()).hexdigest().upper()
    suffix = re.search(r"([0-9]{4})$", device.name)
    return key[:10], suffix[1] if suffix else key[:4]


def config(key, label, port, fifo):
    return f'''general = {{
        name = "小爱音箱-{label} (AirPlay 2)";
        output_backend = "pipe";
        port = {port};
        airplay_device_id = 0x02{key}L;
        nqptp_shared_memory_interface_name = "/nqptp-{key}";
    }};
    metadata = {{enabled = "no";}};
    pipe = {{name = "{fifo}"; output_rate = 44100; output_format = "S16_LE"; output_channels = 2;}};
    '''


class Receiver:
    def __init__(self, device, port, label):
        self.device = device
        self.port = port
        self.label = label
        self.stop = threading.Event()
        key, _ = identity(device)
        self.tmp = tempfile.TemporaryDirectory(dir="/tmp")
        fifo = Path(self.tmp.name) / "audio"
        os.mkfifo(fifo, 0o600)
        conf = fifo.with_name("receiver.conf")
        conf.write_text(config(key, label, port, fifo))
        self.proc = subprocess.Popen(
            ["shairport-sync", "-c", str(conf)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.worker = threading.Thread(
            target=relay, args=(device, fifo, self.stop), daemon=True
        )
        self.worker.start()

    def close(self):
        self.stop.set()
        self.proc.terminate()
        try:
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.worker.join(timeout=5)
        self.tmp.cleanup()


def discover(interface, allow):
    devices = {}
    for ip, url in locations(interface):
        if allow and ip not in allow:
            continue
        try:
            device = Speaker(ip, url)
        except Exception:
            continue
        devices[device.uid] = device
    return devices


def main():
    interface = os.getenv("LAN_IP", "")
    if interface:
        ipaddress.IPv4Address(interface)
    allow = {
        str(ipaddress.IPv4Address(v.strip()))
        for v in os.getenv("SPEAKER_IPS", "").split(",")
        if v.strip()
    }
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    clock = subprocess.Popen(
        ["nqptp"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    active = {}
    misses = {}
    try:
        while not stop.is_set():
            if clock.poll() is not None:
                raise RuntimeError("Check availability of UDP 319/320")
            try:
                found = discover(interface, allow)
            except OSError:
                print("Discovery unavailable. Check host networking and LAN_IP.")
                stop.wait(10)
                continue
            for uid, r in list(active.items()):
                misses[uid] = 0 if uid in found else misses.get(uid, 0) + 1
                changed = uid in found and r.device.url != found[uid].url
                if (
                    changed
                    or misses[uid] >= 5
                    or r.proc.poll() is not None
                    or not r.worker.is_alive()
                ):
                    r.close()
                    del active[uid]
                    misses.pop(uid, None)
            for uid, d in sorted(found.items()):
                if uid in active or len(active) >= 16 or stop.is_set():
                    continue
                key, label = identity(d)
                if any(r.label == label for r in active.values()):
                    label += "-" + key[:6]
                port = next(
                    p
                    for p in range(18000, 18016)
                    if all(r.port != p for r in active.values())
                )
                active[uid] = Receiver(d, port, label)
            print("S12 receivers:", len(active), flush=True)
            for _ in range(27):
                if stop.wait(1):
                    break
                if clock.poll() is not None:
                    raise RuntimeError("Clock stopped")
                if any(r.proc.poll() is not None for r in active.values()):
                    print("Receiver exited. Check ports, mDNS and clock.", flush=True)
                    stop.wait(3)
                    break
    finally:
        for r in active.values():
            r.close()
        clock.terminate()
        clock.wait(timeout=3)


if __name__ == "__main__":
    main()
