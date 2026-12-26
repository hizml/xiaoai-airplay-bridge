"""Build a Docker v1-compatible, single-layer archive for QNAP, using pinned public inputs."""

import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile
from concurrent.futures import ThreadPoolExecutor

CACHE = Path(".cache")
BASE = "57e7394a85f07bd531d1356f2cd9bef7793a43582d112cfb808f15ec3cc7d8d8"
PYTHON = "f9a9704946281a492ad813560c8fd26d81bd9b81197db8acea2c0e46d18b713d"
LAME = "86a942a5f8d21004ca36ab5398efb131a72ebbb943847c8870131e7a8f6855ae"
TAG = "local/xiaoai-bridge:2.0.0"
ARCHIVE = "xiaoai-bridge-amd64.tar"
SOURCES = (
    "bridge/start.sh",
    "bridge/manager.py",
    "bridge/speaker.py",
    "bridge/relay.py",
    "LICENSE",
    "THIRD_PARTY.md",
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def js(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


def get(url, token=""):
    options = [
        "curl",
        "--fail",
        "--silent",
        "--show-error",
        "--location",
        "--proto",
        "=https",
        "--max-time",
        "120",
        "--retry",
        "4",
        "--retry-all-errors",
        "--header",
        "@-",
        url,
    ]
    headers = (
        "Accept: application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json\n"
        if token
        else ""
    )
    if token:
        headers += "Authorization: Bearer " + token + "\n"
    return subprocess.run(
        options, input=headers.encode(), stdout=subprocess.PIPE, check=True
    ).stdout


def verified(digest, url, token=""):
    path = CACHE / digest
    data = path.read_bytes() if path.exists() else get(url, token)
    if sha(data) != digest:
        raise ValueError("dependency checksum mismatch")
    if not path.exists():
        path.write_bytes(data)
    return data


def layers(repo, digest):
    prefix = "https://registry-1.docker.io/v2/" + repo
    token = ""
    if not (CACHE / digest).exists() or not all(
        (CACHE / x["digest"][7:]).exists()
        for x in json.loads((CACHE / digest).read_bytes())["layers"]
    ):
        token = json.loads(
            get(
                "https://auth.docker.io/token?service=registry.docker.io&scope=repository:"
                + repo
                + ":pull"
            )
        )["token"]
    manifest = json.loads(
        verified(digest, prefix + "/manifests/sha256:" + digest, token)
    )

    def blob(item):
        return verified(item["digest"][7:], prefix + "/blobs/" + item["digest"], token)

    with ThreadPoolExecutor(4) as pool:
        yield from pool.map(blob, manifest["layers"])


def add(t, name, data, mode=0o644):
    f = tarfile.TarInfo(name)
    f.size = len(data)
    f.mode = mode
    t.addfile(f, io.BytesIO(data))


def rootfs():
    files = {}
    for repo, digest in [
        ("mikebrady/shairport-sync", BASE),
        ("library/python", PYTHON),
    ]:
        for layer in layers(repo, digest):
            with tarfile.open(fileobj=io.BytesIO(layer)) as t:
                for f in t:
                    name = f.name
                    if digest == PYTHON and (
                        not name.startswith(
                            (
                                "usr/local/bin/python",
                                "usr/local/lib/python3.13/",
                                "usr/local/lib/libpython",
                                "usr/lib/libncursesw",
                                "usr/lib/libbz2",
                                "usr/lib/liblzma",
                                "usr/lib/libsqlite",
                                "usr/lib/libreadline",
                            )
                        )
                        or "site-packages" in name
                        or "__pycache__" in name
                    ):
                        continue
                    if name in (
                        "etc/hostname",
                        "etc/hosts",
                        "etc/resolv.conf",
                        "etc/machine-id",
                        "var/lib/dbus/machine-id",
                        "run.sh",
                    ):
                        continue
                    if "/.wh." in name:
                        path = name.replace("/.wh.", "/")
                        for key in list(files):
                            if key == path or key.startswith(path + "/"):
                                del files[key]
                        continue
                    f.mtime = 0
                    f.pax_headers = {}
                    files[name] = (f, t.extractfile(f).read() if f.isfile() else b"")
    apk = verified(
        LAME,
        "https://dl-cdn.alpinelinux.org/alpine/v3.23/main/x86_64/lame-3.100-r5.apk",
    )
    with tarfile.open(
        fileobj=io.BytesIO(apk), mode="r:gz", ignore_zeros=True
    ) as package:
        lame = package.extractfile("usr/bin/lame").read()
    if sha(lame) != "915abf2c574d6c65e9e935e0d055d372d6524f250928ccec20f54f754f32297b":
        raise ValueError("encoder mismatch")
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as t:
        for f, data in files.values():
            t.addfile(f, io.BytesIO(data))
        for name in SOURCES:
            add(t, name, Path(name).read_bytes())
        add(t, "usr/bin/lame", lame, 0o755)
    return buf.getvalue()


def main():
    CACHE.mkdir(exist_ok=True)
    layer = rootfs()
    ident = sha(layer)
    image, tag = TAG.split(":")
    cfg = {
        "Entrypoint": ["/bin/sh", "/bridge/start.sh"],
        "WorkingDir": "/",
        "Env": ["LANG=C.UTF-8", "PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"],
    }
    metadata = dict(
        architecture="amd64",
        os="linux",
        created="2026-01-01T00:00:00Z",
        docker_version="20.10.24",
        container_config=cfg,
        config=cfg,
        rootfs=dict(type="layers", diff_ids=["sha256:" + ident]),
        history=[dict(created_by="XiaoAI AirPlay Bridge " + tag)],
    )
    key = sha(js(metadata)) + ".json"
    path = ident + "/layer.tar"
    with tarfile.open(ARCHIVE, "w") as t:
        add(t, key, js(metadata))
        add(t, ident + "/VERSION", b"1.0")
        add(t, ident + "/json", js(dict(metadata, id=ident)))
        add(t, path, layer)
        add(t, "manifest.json", js([dict(Config=key, RepoTags=[TAG], Layers=[path])]))
        add(t, "repositories", js({image: {tag: ident}}))


if __name__ == "__main__":
    main()
