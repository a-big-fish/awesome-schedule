"""Prepare the pinned sherpa-onnx Android library and streaming model."""

import argparse
import hashlib
import shutil
import tarfile
from pathlib import Path
from urllib.request import urlopen


RELEASES = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
LIBRARY = "sherpa-onnx-2.0.3.aar"
MODEL = "sherpa-onnx-streaming-zipformer-small-bilingual-zh-en-2023-02-16"
MODEL_FILES = (
    "encoder-epoch-99-avg-1.int8.onnx",
    "decoder-epoch-99-avg-1.onnx",
    "joiner-epoch-99-avg-1.int8.onnx",
    "tokens.txt",
)
PACKAGES = Path(__file__).resolve().parents[1] / "app" / "asr"


def fetch(cache: Path, release: str, name: str, digest: str) -> Path:
    path = cache / name
    if not path.exists():
        partial = path.with_suffix(".partial")
        print(f"Downloading {name}", flush=True)
        with urlopen(f"{RELEASES}/{release}/{name}", timeout=60) as source, partial.open("wb") as out:
            shutil.copyfileobj(source, out)
        check_digest(partial, digest)
        partial.replace(path)
    else:
        check_digest(path, digest)
    return path


def check_digest(path: Path, digest: str) -> None:
    actual = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            actual.update(block)
    if actual.hexdigest() != digest:
        raise ValueError(f"SHA-256 mismatch for {path}; obtain a fresh copy of the official asset")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archives-dir", type=Path, default=PACKAGES / "downloads")
    cache = parser.parse_args().archives_dir
    cache.mkdir(parents=True, exist_ok=True)
    library = fetch(cache, "v2.0.3", LIBRARY,
                    "4c766e2e74c9d33d595338c21fe3b305c73ba45d47e96a235675c33142a2ec50")
    model = fetch(cache, "asr-models", MODEL + ".tar.bz2",
                  "2b7c63322b32e5e0f2526043a1103366119ca58dd615cd7105a37c01db9553d7")

    model_dir = PACKAGES / "assets" / "asr" / "zipformer"
    model_dir.mkdir(parents=True, exist_ok=True)
    needed = {f"{MODEL}/{name}" for name in MODEL_FILES}
    with tarfile.open(model, "r|bz2") as archive:
        for member in archive:
            if member.name not in needed or not member.isfile():
                continue
            target = model_dir / Path(member.name).name
            partial = target.with_suffix(".partial")
            with archive.extractfile(member) as source, partial.open("wb") as out:
                shutil.copyfileobj(source, out)
            partial.replace(target)
            needed.remove(member.name)
            if not needed:
                break
    if needed:
        raise ValueError(f"Missing model files: {', '.join(sorted(needed))}")
    shutil.copyfile(library, PACKAGES / LIBRARY)
    print(f"Offline ASR assets ready at {PACKAGES}")


if __name__ == "__main__":
    main()
