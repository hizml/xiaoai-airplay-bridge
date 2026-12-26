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


# The empty directory initializes a Docker named volume with non-root ownership.
def image_layer():
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf,mode="w") as t:
        for name in ["cache", "input"]:
            directory = tarfile.TarInfo(name)
            directory.type = tarfile.DIRTYPE
            directory.uid = directory.gid = 65534
            directory.mode = 0o755
            t.addfile(directory)
        for src, dst, mode in [("launcher","launcher",0o755),("/etc/ssl/certs/ca-certificates.crt","etc/ssl/certs/ca-certificates.crt",0o644)]:
            data = pathlib.Path(src).read_bytes()
            f = tarfile.TarInfo(dst)
            f.size = len(data)
            f.mode = mode
            t.addfile(f,io.BytesIO(data))
    return buf.getvalue()

layer = image_layer()
c = dict(
    architecture="amd64",
    os="linux",
    config=dict(
        User="65534:65534",
        Entrypoint=["/launcher"],
        Cmd=["-Z", "-o", "S12", "-c", "mp3:192", "-g", "-1"],
        WorkingDir="/",
    ),
    rootfs=dict(type="layers", diff_ids=["sha256:" + sha(layer)]),
    history=[dict(created_by="XiaoAI bridge launcher")],
)
ln = sha(layer) + "/layer.tar"
id = sha(layer)

c["created"] = "2026-12-17T13:20:08Z"
c["docker_version"] = "20.10.24"
c["container_config"] = c["config"]
config = js(c)
key = sha(config) + ".json"
manifest = js([dict(Config=key, RepoTags=["local/xiaoai-bridge:1.12.8"], Layers=[ln])])
c["id"] = id
pathlib.Path("xiaoai-bridge-amd64.tar").write_bytes(
    pack(
        {
            key: config,
            id + "/VERSION": b"1.0",
            id + "/json": js(c),
            ln: layer,
            "manifest.json": manifest,
            "repositories": js({"local/xiaoai-bridge": {"1.12.8": id}}),
        }
    )
)
