"""HTTP-интерфейс к сервису Recommendations."""

import html
import os
from contextlib import asynccontextmanager
from pathlib import Path
from string import Template
from typing import Annotated, Literal

import grpc
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi_offline import FastAPIOffline
from pydantic import BaseModel, Field
from recommendations_pb2 import BookCategory, RecommendationRequest
from recommendations_pb2_grpc import RecommendationsStub

CategoryName = Literal["mystery", "science_fiction", "self_help"]
Int32 = Annotated[int, Field(ge=-(2**31), le=2**31 - 1)]
CATEGORIES = {
    "mystery": BookCategory.BOOK_CATEGORY_MYSTERY,
    "science_fiction": BookCategory.BOOK_CATEGORY_SCIENCE_FICTION,
    "self_help": BookCategory.BOOK_CATEGORY_SELF_HELP,
}
LABELS = {"mystery": "Детективы", "science_fiction": "Фантастика", "self_help": "Саморазвитие"}
PAGE = Template(Path(__file__).with_name("index.html").read_text(encoding="utf-8"))


class BookOut(BaseModel):
    id: int
    title: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    host = os.getenv("RECOMMENDATIONS_HOST", "127.0.0.1")
    port = os.getenv("RECOMMENDATIONS_PORT", "50051")
    async with grpc.aio.insecure_channel(f"{host}:{port}") as channel:
        app.state.recommendations = RecommendationsStub(channel)
        yield


app = FastAPIOffline(title="Marketplace", version="1.1.0", lifespan=lifespan)


async def fetch_recommendations(
    stub: RecommendationsStub,
    user_id: int,
    category: CategoryName,
    max_results: int,
    exclude_ids: list[int] | None = None,
) -> list[BookOut]:
    request = RecommendationRequest(
        user_id=user_id,
        category=CATEGORIES[category],
        max_results=max_results,
        exclude_ids=exclude_ids or [],
    )
    try:
        response = await stub.Recommend(request, timeout=2.0)
    except grpc.aio.AioRpcError as error:
        if error.code() == grpc.StatusCode.INVALID_ARGUMENT:
            raise HTTPException(status_code=400, detail=error.details()) from error
        if error.code() == grpc.StatusCode.NOT_FOUND:
            raise HTTPException(status_code=404, detail=error.details()) from error
        raise HTTPException(
            status_code=503, detail="Recommendations service is unavailable"
        ) from error
    return [BookOut(id=book.id, title=book.title) for book in response.recommendations]


@app.get(
    "/api/v1/recommendations",
    tags=["recommendations"],
    responses={
        400: {"description": "Ошибка аргумента gRPC"},
        503: {"description": "Сервис рекомендаций недоступен"},
    },
)
async def get_recommendations(
    request: Request,
    user_id: Annotated[Int32, Query(description="Положительный идентификатор читателя")],
    category: CategoryName = "mystery",
    max_results: Annotated[int, Query(ge=1, le=10)] = 3,
    exclude_ids: Annotated[list[Int32] | None, Query(description="Прочитанные книги")] = None,
) -> list[BookOut]:
    """Рекомендации книг выбранной категории без повторений."""
    return await fetch_recommendations(
        request.app.state.recommendations, user_id, category, max_results, exclude_ids
    )


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def homepage(request: Request, category: CategoryName = "mystery") -> str:
    books = await fetch_recommendations(
        request.app.state.recommendations, user_id=1, category=category, max_results=3
    )
    tabs = "\n".join(
        f'<a href="/?category={key}" aria-current="{str(key == category).lower()}">{label}</a>'
        for key, label in LABELS.items()
    )
    items = "\n".join(
        f'<li><span>№ {book.id:02d}</span><strong lang="en">{html.escape(book.title)}</strong></li>'
        for book in books
    )
    return PAGE.substitute(tabs=tabs, items=items, category=category)
