"""Fetch the two optional local model releases and verify their SHA-256 digests."""

import argparse
import hashlib
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

ASR = "iic/SenseVoiceSmall-onnx"
LLM = "Qwen/Qwen2.5-1.5B-Instruct-GGUF"
FILES = [
    (
        ASR,
        "am.mvn",
        "am.mvn",
        "29b3c740a2c0cfc6b308126d31d7f265fa2be74f3bb095cd2f143ea970896ae5",
    ),
    (
        ASR,
        "tokens.json",
        "tokens.json",
        "a2594fc1474e78973149cba8cd1f603ebed8c39c7decb470631f66e70ce58e97",
    ),
    (
        ASR,
        "model_quant.onnx",
        "model_quant.onnx",
        "21dc965f689a78d1604717bf561e40d5a236087c85a95584567835750549e822",
    ),
    (
        LLM,
        "qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "qwen.gguf",
        "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
    ),
]


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    args.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    for repo, name, filename, checksum in FILES:
        final = args.folder / filename
        if not args.check and not final.exists():
            print("Fetching", name, flush=True)
            with NamedTemporaryFile(dir=args.folder, delete=False) as tmp:
                tmp_path = Path(tmp.name)
                try:
                    with urlopen(
                        "https://modelscope.cn/models/"
                        + repo
                        + "/resolve/master/"
                        + name,
                        timeout=90,
                    ) as stream:
                        while block := stream.read(1024 * 1024):
                            tmp.write(block)
                            if tmp.tell() > 1200000000:
                                raise ValueError("size limit")
                    tmp.flush()
                    if digest(tmp_path) != checksum:
                        raise ValueError("checksum mismatch")
                    os.link(tmp_path, final)
                finally:
                    tmp_path.unlink(missing_ok=True)
        if not final.is_file() or digest(final) != checksum:
            raise SystemExit("Missing or incorrect model file: " + filename)
        print("Verified", filename)


if __name__ == "__main__":
    main()
