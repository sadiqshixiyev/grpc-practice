"""Генерация сообщений, аннотаций и заглушек из корня проекта."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MS = ROOT / "microservices"


def generate(source: Path, target: Path) -> None:
    schemas = sorted(source.rglob("*.proto"))
    print(f"{source.relative_to(ROOT)} → {target.relative_to(ROOT)}", flush=True)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "grpc_tools.protoc",
            "-I",
            str(source),
            f"--python_out={target}",
            f"--pyi_out={target}",
            f"--grpc_python_out={target}",
            *map(str, schemas),
        ],
        check=True,
    )


if __name__ == "__main__":
    generate(ROOT / "protos", ROOT)
    for service in ("recommendations", "marketplace"):
        generate(MS / "protos", MS / service)
