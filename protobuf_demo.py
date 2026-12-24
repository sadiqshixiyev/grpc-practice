"""Части 1 и 2. Сериализация, структура сообщения и совместимость схем."""

import json
import timeit
from datetime import datetime, timezone

from google.protobuf import (
    descriptor_pb2,
    descriptor_pool,
    json_format,
    message_factory,
)
from google.protobuf.timestamp_pb2 import Timestamp

import encoding_demo_pb2 as ed
from evolution.v1 import user_pb2 as user_v1
from evolution.v2 import user_pb2 as user_v2
from library.v1 import library_pb2

WIRE_TYPES = {0: "VARINT", 1: "I64", 2: "LEN", 5: "I32"}


def read_varint(data: bytes, pos: int) -> tuple[int, int]:
    """Читает varint начиная с позиции pos. Возвращает (значение, новая позиция)."""
    result = shift = 0
    while shift < 70:
        if pos >= len(data):
            raise ValueError("Оборванный varint")
        byte = data[pos]
        pos += 1
        result |= (byte & 0x7F) << shift  # младшие 7 бит — полезные данные
        if not byte & 0x80:  # старший бит 0 — последний байт числа
            return result, pos
        shift += 7
    raise ValueError("Слишком длинный varint")


def dump_fields(data: bytes, indent: str = "") -> None:
    """Печатает поля сообщения без знания схемы."""
    pos = 0
    while pos < len(data):
        key, pos = read_varint(data, pos)
        field_number, wire_type = key >> 3, key & 0b111
        if wire_type == 0:
            value, pos = read_varint(data, pos)
        elif wire_type == 1:
            value, pos = data[pos : pos + 8], pos + 8
        elif wire_type == 2:
            length, pos = read_varint(data, pos)
            value, pos = data[pos : pos + length], pos + length
        elif wire_type == 5:
            value, pos = data[pos : pos + 4], pos + 4
        else:
            raise ValueError(f"Неподдерживаемый wire type {wire_type}")
        if pos > len(data):
            raise ValueError("Оборванное значение поля")
        print(f"{indent}поле {field_number:>2}  {WIRE_TYPES[wire_type]:<6}  {value!r}")


def example_book():
    book = library_pb2.Book(id=1, title="Solaris", genre=library_pb2.GENRE_FICTION)
    book.authors.add(name="Stanisław Lem", birth_year=1921)
    book.attributes["language"] = "pl"
    book.attributes["publisher"] = "MON"
    book.published_at.FromDatetime(datetime(1961, 1, 1, tzinfo=timezone.utc))
    book.isbn = "978-0-15-602760-1"

    print(book)  # текстовое представление для отладки

    data = book.SerializeToString()
    print(type(data).__name__, len(data), "байт")
    print(data.hex(" "))

    restored = library_pb2.Book.FromString(data)
    assert restored == book
    print("Объекты равны:", restored == book)
    print("Заголовок после разбора:", restored.title)

    as_json = json_format.MessageToJson(book, indent=None)
    print(as_json)
    print()
    print("JSON:    ", len(as_json.encode()), "байт")
    print("protobuf:", len(data), "байт")

    # Имена полей как в .proto
    print(json_format.MessageToDict(book, preserving_proto_field_name=True)["published_at"])
    return book


def benchmark():
    catalog = library_pb2.Catalog()
    for i in range(1, 1001):
        item = catalog.books.add(id=i, title=f"Book #{i}", genre=library_pb2.GENRE_SCIENCE)
        item.authors.add(name=f"Author {i % 50}", birth_year=1900 + i % 100)
        item.attributes["language"] = "en"

    proto_bytes = catalog.SerializeToString()
    catalog_dict = json_format.MessageToDict(catalog, preserving_proto_field_name=True)
    json_bytes = json.dumps(catalog_dict).encode()

    print(f"protobuf: {len(proto_bytes):>7} байт")
    print(
        f"JSON:     {len(json_bytes):>7} байт  (в {len(json_bytes) / len(proto_bytes):.1f} раза больше)"
    )

    n = 200
    t_proto_dump = timeit.timeit(catalog.SerializeToString, number=n) / n * 1000
    t_json_dump = timeit.timeit(lambda: json.dumps(catalog_dict), number=n) / n * 1000
    t_proto_load = (
        timeit.timeit(lambda: library_pb2.Catalog.FromString(proto_bytes), number=n) / n * 1000
    )
    t_json_load = timeit.timeit(lambda: json.loads(json_bytes), number=n) / n * 1000
    print(f"\nСериализация: protobuf {t_proto_dump:.3f} мс, json {t_json_dump:.3f} мс")
    print(f"Разбор:        protobuf {t_proto_load:.3f} мс, json {t_json_load:.3f} мс")


def check_fields():
    empty = library_pb2.Book()
    print(repr(empty.title), empty.id, empty.genre, list(empty.authors), dict(empty.attributes))
    print("Пустое сообщение занимает", len(empty.SerializeToString()), "байт")

    # Поле-сообщение отслеживает наличие всегда
    print("published_at задано?", empty.HasField("published_at"))

    # optional-скаляр тоже отслеживает наличие
    author = library_pb2.Author(name="Lem")
    print("birth_year задано?", author.HasField("birth_year"))
    author.birth_year = 0
    print("birth_year задано после присваивания 0?", author.HasField("birth_year"))

    # Обычный скаляр наличие не отслеживает
    try:
        empty.HasField("title")
    except ValueError as error:
        print("ValueError:", error)

    b = library_pb2.Book(title="Solaris", isbn="978-0-15-602760-1")
    print("Задано:", b.WhichOneof("source"))
    b.ebook_url = "https://example.com/solaris.epub"
    print("Задано:", b.WhichOneof("source"), "| isbn теперь:", repr(b.isbn))

    # Типы проверяются при присваивании
    for value in ("1", 2**70, 1.5):
        try:
            b.id = value
        except (TypeError, ValueError) as error:
            print(f"{value!r:>25} → {type(error).__name__}: {error}")

    # Поле-сообщение нельзя присвоить целиком
    try:
        b.published_at = Timestamp()
    except (AttributeError, TypeError) as error:
        print("AttributeError:", error)
    b.published_at.CopyFrom(Timestamp(seconds=0))  # так правильно
    print(b.published_at.ToDatetime())


def encoding_examples():
    examples = {
        "a = 300": ed.Demo(a=300),
        "a = 150": ed.Demo(a=150),
        "b = 'testing'": ed.Demo(b="testing"),
        "negative = -1 (int32)": ed.Demo(negative=-1),
        "zigzag = -1 (sint32)": ed.Demo(zigzag=-1),
        "zigzag = 1 (sint32)": ed.Demo(zigzag=1),
        "nums = [1, 2, 300]": ed.Demo(nums=[1, 2, 300]),
    }
    # 300 = 2 * 128 + 44. Ключ поля 1, затем два байта varint.
    assert ed.Demo(a=300).SerializeToString() == bytes([1 << 3, 44 | 0x80, 2])
    for title, message in examples.items():
        raw = message.SerializeToString()
        print(f"{title:<24} {len(raw):>2} байт: {raw.hex(' ')}")


def schema_evolution():
    # Прямая совместимость: старый код читает данные нового
    new_bytes = user_v2.User(id=1, name="Ann", email="ann@example.com").SerializeToString()
    old_view = user_v1.User.FromString(new_bytes)
    print("v1 читает данные v2:", old_view)
    forwarded = user_v2.User.FromString(old_view.SerializeToString())
    assert forwarded.email == "ann@example.com"
    print("После пересылки через старый код:", forwarded)

    # Обратная совместимость: новый код читает данные старого
    old_bytes = user_v1.User(id=2, name="Bob", nickname="bobby").SerializeToString()
    new_view = user_v2.User.FromString(old_bytes)
    print("v2 читает данные v1:", new_view, "email =", repr(new_view.email))

    FieldProto = descriptor_pb2.FieldDescriptorProto
    broken_file = descriptor_pb2.FileDescriptorProto(
        name="broken.proto", package="broken", syntax="proto3"
    )
    broken_message = broken_file.message_type.add(name="User")
    broken_message.field.add(
        name="id", number=1, type=FieldProto.TYPE_INT64, label=FieldProto.LABEL_OPTIONAL
    )
    broken_message.field.add(
        name="name", number=2, type=FieldProto.TYPE_INT32, label=FieldProto.LABEL_OPTIONAL
    )

    pool = descriptor_pool.DescriptorPool()
    pool.Add(broken_file)
    BrokenUser = message_factory.GetMessageClass(pool.FindMessageTypeByName("broken.User"))

    broken = BrokenUser.FromString(user_v1.User(id=3, name="Eve").SerializeToString())
    print("id =", broken.id, "| name =", broken.name)  # name == 0, ошибки нет!
    assert broken.name == 0


if __name__ == "__main__":
    sample = example_book()
    benchmark()
    check_fields()
    dump_fields(sample.SerializeToString())
    dump_fields(sample.authors[0].SerializeToString(), indent="  ")
    encoding_examples()
    schema_evolution()
