"""Проверка метаданных, статусов, дедлайна и добавления книг."""

import asyncio
import os
import time

import grpc

from library.v1 import library_pb2, library_service_pb2, library_service_pb2_grpc

API_TOKEN = os.getenv("LIBRARY_TOKEN", "local-demo")


async def fetch_many(ids: list[int]) -> None:
    async with grpc.aio.insecure_channel("127.0.0.1:50052") as channel:
        stub = library_service_pb2_grpc.LibraryServiceStub(channel)
        calls = [stub.GetBook(library_service_pb2.GetBookRequest(id=i), timeout=2) for i in ids]
        results = await asyncio.gather(*calls, return_exceptions=True)
    for book_id, result in zip(ids, results):
        if isinstance(result, grpc.aio.AioRpcError):
            print(f"id={book_id}: {result.code().name}")
        else:
            print(f"id={book_id}: {result.title}")


def run():
    with grpc.insecure_channel("127.0.0.1:50052") as channel:
        stub = library_service_pb2_grpc.LibraryServiceStub(channel)
        book, call = stub.GetBook.with_call(
            library_service_pb2.GetBookRequest(id=1),
            metadata=[("x-request-id", "req-42")],
            timeout=2,
        )
        print(book.title, "—", book.authors[0].name)
        print("Метаданные ответа:", dict(call.trailing_metadata()))

        for book_id in (2, 999, 0):
            try:
                found = stub.GetBook(library_service_pb2.GetBookRequest(id=book_id), timeout=2)
                print(f"id={book_id}: {found.title}")
            except grpc.RpcError as error:
                print(f"id={book_id}: {error.code().name} — {error.details()}")

        # Серверный поток с фильтром
        for found in stub.ListBooks(
            library_service_pb2.ListBooksRequest(genre=library_pb2.GENRE_FICTION), timeout=5
        ):
            print(found.id, found.title)

        auth = [("authorization", f"Bearer {API_TOKEN}")]
        scenarios = [
            ("без токена", [], 1.0, 5),
            ("короткий дедлайн", auth, 2.0, 0.5),
            ("успех", auth, 1.0, 5),
        ]
        for title, metadata, work_seconds, timeout in scenarios:
            started = time.monotonic()
            try:
                report = stub.BuildReport(
                    library_service_pb2.BuildReportRequest(work_seconds=work_seconds),
                    metadata=metadata,
                    timeout=timeout,
                )
                result = f"OK: {report.total_books} книги, {dict(report.books_by_genre)}"
            except grpc.RpcError as error:
                result = f"{error.code().name} — {error.details()}"
            print(f"{title:<18} {time.monotonic() - started:4.1f} с  {result}")
        batch = [
            library_pb2.Book(id=5, title="Dune", genre=library_pb2.GENRE_FICTION),
            library_pb2.Book(id=6, title="Cosmos", genre=library_pb2.GENRE_SCIENCE),
        ]
        report = stub.AddBooks(iter(batch), timeout=3)
        print("После AddBooks:", report.total_books, dict(report.books_by_genre))
        assert stub.GetBook(library_service_pb2.GetBookRequest(id=6), timeout=2).title == "Cosmos"
    asyncio.run(fetch_many([1, 2, 3, 4, 42]))


if __name__ == "__main__":
    run()
