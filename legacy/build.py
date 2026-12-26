import tarfile, io, json, hashlib, pathlib


def pack(items):
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w") as t:
        for name, data in items.items():
            f = tarfile.TarInfo(name)
            f.size = len(data)
            f.mode = 0o755 if name == "airupnp" else 0o644
            t.addfile(f, io.BytesIO(data))
    return b.getvalue()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def js(x):
    return json.dumps(x).encode()


import zipfile, sys

digest = "c2564d91fa2f64b2c0a0d28fa3a1b8fd42f2f13e72b2662cc7e49fd0ef42e70b"
if len(sys.argv) != 2:
    sys.exit("python3 build.py AirConnect-1.12.8.zip")
archive = pathlib.Path(sys.argv[1])
if sha(archive.read_bytes()) != digest:
    sys.exit("SHA-256 mismatch")
with zipfile.ZipFile(archive) as z:
    layer = pack({"airupnp": z.read("airupnp-linux-x86_64-static")})
c = dict(
    architecture="amd64",
    os="linux",
    config=dict(
        User="65534:65534",
        Entrypoint=["/airupnp"],
        Cmd=["-Z", "-o", "S12", "-c", "mp3:192", "-g", "-1"],
        WorkingDir="/",
    ),
    rootfs=dict(type="layers", diff_ids=["sha256:" + sha(layer)]),
    history=[dict(created_by="AirConnect v1.12.8 linux x86_64 static")],
)
ln = sha(layer) + "/layer.tar"
id = sha(layer)

c["created"] = "2026-12-17T13:20:08Z"
c["docker_version"] = "20.10.24"
c["container_config"] = c["config"]
config = js(c)
key = sha(config) + ".json"
manifest = js([dict(Config=key, RepoTags=["local/airupnp:1.12.8"], Layers=[ln])])
c["id"] = id
pathlib.Path("airupnp-legacy.tar").write_bytes(
    pack(
        {
            key: config,
            id + "/VERSION": b"1.0",
            id + "/json": js(c),
            ln: layer,
            "manifest.json": manifest,
            "repositories": js({"local/airupnp": {"1.12.8": id}}),
        }
    )
)
