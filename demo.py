"""Локальный прогон частей 1–5. Все создаваемые процессы завершаются при выходе."""

import shutil
import subprocess
import sys
from pathlib import Path

import grpc

ROOT = Path(__file__).resolve().parent


def run(script):
    subprocess.run([sys.executable, script], cwd=ROOT, check=True, timeout=30)


def demonstrate(name, port):
    address = f"127.0.0.1:{port}"
    print(f"\n--- {name} ({address}) ---", flush=True)
    server = subprocess.Popen([sys.executable, f"{name}_server.py"], cwd=ROOT)
    try:
        with grpc.insecure_channel(address) as channel:
            grpc.channel_ready_future(channel).result(timeout=10)
        if server.poll() is not None:
            raise RuntimeError(f"Не удалось запустить {name} на {address}")
        run(f"{name}_client.py")
        if name == "greeter":
            print("Вызов с ошибочным типом сообщения", flush=True)
            run("wrong_type_client.py")
        if name == "library" and shutil.which("grpcurl"):
            for args in (
                ["list"],
                ["describe", "library.v1.LibraryService"],
                ["-d", '{"id":1}', "library.v1.LibraryService/GetBook"],
                ["-d", '{"genre":"GENRE_FICTION"}', "library.v1.LibraryService/ListBooks"],
            ):
                options = args[:2] if args[0] == "-d" else []
                subprocess.run(
                    ["grpcurl", "-plaintext", *options, address, *args[len(options) :]],
                    check=True,
                    timeout=10,
                )
    finally:
        server.terminate()
        server.wait(timeout=5)


if __name__ == "__main__":
    run("protobuf_demo.py")
    demonstrate("greeter", 50051)
    demonstrate("stats", 50053)
    demonstrate("library", 50052)
