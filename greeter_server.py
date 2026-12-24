"""Сервер gRPC: реализация сервиса helloworld.Greeter."""

import logging
from concurrent import futures

import grpc

import helloworld_pb2
import helloworld_pb2_grpc


class Greeter(helloworld_pb2_grpc.GreeterServicer):
    def SayHello(self, request, context):
        return helloworld_pb2.HelloReply(message=f"Hello, {request.name}!")

    def SayHelloAgain(self, request, context):
        return helloworld_pb2.HelloReply(message=f"Hello again, {request.name}!")

    def SayGoodbye(self, request, context):
        return helloworld_pb2.GoodbyeReply(message=f"Goodbye, {request.name}!")

    def SayMyName(self, request, context):
        return helloworld_pb2.MyNameReply(
            message=f"— You're {request.name}.\n— You're goddamn right."
        )


def serve(port: int = 50051) -> None:
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    helloworld_pb2_grpc.add_GreeterServicer_to_server(Greeter(), server)
    server.add_insecure_port(f"127.0.0.1:{port}")
    server.start()
    print(f"Server started, listening on {port}", flush=True)
    server.wait_for_termination()


if __name__ == "__main__":
    logging.basicConfig()
    serve()
