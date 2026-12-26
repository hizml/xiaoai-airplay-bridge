"""Fail closed on unexpected repository paths, private settings and unplanned image files."""

import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile

sys.path.insert(0, "bridge")
sys.path.insert(0, ".")
import build

PUBLIC_FILES = {
    ".gitignore",
    ".github/workflows/release.yml",
    "README.md",
    "LICENSE",
    "THIRD_PARTY.md",
    "quickstart.yaml",
    "build.py",
    "tests/privacy.py",
    "tests/integration.py",
    "tests/smoke.sh",
    "tests/test_bridge.py",
    "legacy/README.md",
    "legacy/build.py",
    "legacy/launcher.go",
    "legacy/image.py",
    "legacy/compose.yaml",
    "legacy/quickstart.yaml",
    *build.SOURCES,
}
PATTERNS = [
    rb"(?<![\d.])(?:10|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.(?:\d{1,3}\.){1,2}\d{1,3}(?![\d.])",
    rb"/(?:Users|home)/[\w.-]+/",
    rb"(?i)(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]{20,}",
    rb"-----BEGIN [ A-Z]*PRIVATE KEY-----",
    rb"(?i)https?://[^\s/]+@",
    rb"(?i)\b[\w-]+\.local\b",
    rb"(?i)\b[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}\b",
    rb"(?i)\b(?:[\da-f]{2}:){5}[\da-f]{2}\b",
    rb"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}",
]


def inspect(data):
    for idx, p in enumerate(PATTERNS):
        if re.search(p, data):
            raise ValueError(f"private data pattern {idx}; value withheld")


def main():
    tracked = set(
        subprocess.check_output(["git", "ls-files", "-z"])
        .decode()
        .strip("\0")
        .split("\0")
    )
    if tracked != PUBLIC_FILES:
        raise ValueError("unexpected or missing repository file")
    for name in tracked:
        data = Path(name).read_bytes()
        if Path(name).is_symlink() or b"\0" in data:
            raise ValueError("unexpected binary or symlink")
        inspect(data)
    compose = Path("quickstart.yaml").read_text()
    if (
        'LAN_IP: ""' not in compose
        or 'SPEAKER_IPS: ""' not in compose
        or build.TAG not in compose
    ):
        raise ValueError("non-default deployment config")
    if "--source" in sys.argv:
        return
    with tarfile.open(build.ARCHIVE) as tar:
        manifest = json.load(tar.extractfile("manifest.json"))[0]
        assert manifest["RepoTags"] == [build.TAG]
        (layer,) = manifest["Layers"]
        cfg = manifest["Config"]
        assert set(tar.getnames()) == {
            "manifest.json",
            cfg,
            "repositories",
            layer,
            layer.replace("layer.tar", "json"),
            layer.replace("layer.tar", "VERSION"),
        }
        config = tar.extractfile(cfg).read()
        inspect(config)
        raw = tar.extractfile(layer).read()
        assert build.sha(raw) == layer.split("/")[0]
        with tarfile.open(fileobj=io.BytesIO(raw)) as fs:
            assert {n for n in fs.getnames() if n.startswith("bridge/")} == {
                n for n in build.SOURCES if n.startswith("bridge/")
            }
            for name in build.SOURCES:
                assert fs.extractfile(name).read() == Path(name).read_bytes()
            assert not any(
                n.startswith(
                    (
                        "Users/",
                        "root/.ssh/",
                        "root/.docker/",
                        ".git/",
                        "etc/machine-id",
                        "tmp/",
                        "run/secrets/",
                    )
                )
                for n in fs.getnames()
            )
    print("PASS: source allowlist, deployment defaults, archive and image")


if __name__ == "__main__":
    main()
