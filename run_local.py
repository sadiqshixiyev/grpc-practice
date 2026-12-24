"""Запуск двух сервисов в отдельных процессах или проверка с их остановкой."""

import argparse
import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import grpc
import requests

ROOT = Path(__file__).resolve().parent
MS = ROOT / "microservices"
HOST = "127.0.0.1"


@contextmanager
def process(directory, *args, **env):
    child = subprocess.Popen([sys.executable, *args], cwd=MS / directory, env={**os.environ, **env})
    try:
        yield child
    finally:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def wait_for_http(child, base):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline and child.poll() is None:
        try:
            if requests.get(f"{base}/openapi.json", timeout=1).status_code == 200:
                return
        except requests.ConnectionError:
            pass
        time.sleep(0.2)
    raise RuntimeError(f"Marketplace не запустился на {base}")


def check(base, backend):
    api = f"{base}/api/v1/recommendations"
    for query, expected in [
        ("user_id=1&category=science_fiction&max_results=2", 200),
        ("user_id=1&max_results=50", 422),
        ("user_id=0", 400),
    ]:
        response = requests.get(f"{api}?{query}", timeout=5)
        print(query, response.status_code, response.json(), flush=True)
        assert response.status_code == expected
    subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests", "microservices"],
        cwd=ROOT,
        env={**os.environ, "MARKETPLACE_URL": base},
        check=True,
        timeout=90,
    )
    backend.terminate()
    backend.wait(timeout=5)
    response = requests.get(api, params={"user_id": 1}, timeout=5)
    print("После остановки Recommendations", response.status_code, response.json(), flush=True)
    assert response.status_code == 503
    assert requests.get(f"{base}/openapi.json", timeout=5).ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="проверить запросы, тесты и отказ gRPC"
    )
    parser.add_argument("--port", type=int, default=8000, help="порт HTTP")
    parser.add_argument("--grpc-port", type=int, default=50051, help="порт Recommendations")
    args = parser.parse_args()
    if args.port == args.grpc_port:
        parser.error("Нужны разные порты для HTTP и gRPC")
    for port in (args.port, args.grpc_port):
        if not 1 <= port <= 65535:
            parser.error("Порт должен быть в диапазоне от 1 до 65535")
        with socket.socket() as sock:
            if sock.connect_ex((HOST, port)) == 0:
                parser.error(f"Порт {port} занят. Укажите другой порт.")
    base = f"http://{HOST}:{args.port}"
    with process(
        "recommendations", "recommendations.py", GRPC_HOST=HOST, PORT=str(args.grpc_port)
    ) as backend:
        with grpc.insecure_channel(f"{HOST}:{args.grpc_port}") as channel:
            grpc.channel_ready_future(channel).result(timeout=10)
        with process(
            "marketplace",
            "-m",
            "uvicorn",
            "marketplace:app",
            "--host",
            HOST,
            "--port",
            str(args.port),
            RECOMMENDATIONS_HOST=HOST,
            RECOMMENDATIONS_PORT=str(args.grpc_port),
        ) as web:
            wait_for_http(web, base)
            print(f"Marketplace {base}/  •  Swagger UI {base}/docs", flush=True)
            if args.check:
                check(base, backend)
            else:
                while backend.poll() is None and web.poll() is None:
                    time.sleep(0.5)
                raise RuntimeError("Один из процессов неожиданно завершился")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Сервисы остановлены")
