from concurrent.futures import ThreadPoolExecutor

import grpc
import pytest

from library.v1 import library_pb2 as pb
from library.v1 import library_service_pb2 as rpc
from library.v1 import library_service_pb2_grpc as service
from library_server import API_TOKEN, LibraryService


@pytest.fixture
def stub():
    with ThreadPoolExecutor(max_workers=2) as pool:
        server = grpc.server(pool)
        service.add_LibraryServiceServicer_to_server(LibraryService(), server)
        port = server.add_insecure_port("127.0.0.1:0")
        server.start()
        try:
            with grpc.insecure_channel(f"127.0.0.1:{port}") as channel:
                yield service.LibraryServiceStub(channel)
        finally:
            server.stop(None).wait()


def test_add_stream_and_read_back(stub):
    books = [pb.Book(id=i, title=str(i), genre=pb.GENRE_HISTORY) for i in [5, 6]]
    report = stub.AddBooks(iter(books), timeout=2)
    assert report.total_books == 6
    assert report.books_by_genre["GENRE_HISTORY"] == 3
    assert stub.GetBook(rpc.GetBookRequest(id=6), timeout=2) == books[1]


@pytest.mark.parametrize(
    "last, status",
    [
        (pb.Book(id=1, title="Duplicate"), grpc.StatusCode.ALREADY_EXISTS),
        (pb.Book(id=5, title="Duplicate"), grpc.StatusCode.ALREADY_EXISTS),
        (pb.Book(id=6, title=" "), grpc.StatusCode.INVALID_ARGUMENT),
    ],
)
def test_invalid_batch_keeps_catalog_intact(stub, last, status):
    with pytest.raises(grpc.RpcError) as error:
        stub.AddBooks(iter([pb.Book(id=5, title="A"), last]), timeout=2)
    assert error.value.code() == status
    assert len(list(stub.ListBooks(rpc.ListBooksRequest(), timeout=2))) == 4


def test_build_report_requires_token(stub):
    with pytest.raises(grpc.RpcError) as error:
        stub.BuildReport(rpc.BuildReportRequest(), timeout=2)
    assert error.value.code() == grpc.StatusCode.UNAUTHENTICATED
    report = stub.BuildReport(
        rpc.BuildReportRequest(), timeout=2, metadata=[("authorization", f"Bearer {API_TOKEN}")]
    )
    assert report.total_books == 4
