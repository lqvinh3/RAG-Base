import asyncio
import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from hashlib import sha256
from itertools import batched
from math import isfinite
from pathlib import Path
from threading import RLock

import chromadb
from chromadb import Collection
from chromadb.config import Settings
from openrouter import OpenRouter
from openrouter.errors import OpenRouterError, ResponseValidationError

from constants.constants import CONSTANTS

from .step_01_process_pdf_indent import write_json
from .step_02_DanhGia_Evaluate_EachPagePDF import openrouter_client


chroma_lock = RLock()


def vector_collection_name(file_key: str) -> str:
    """Dùng tên lưu của PDF để tạo tên collection ổn định."""
    return "pdf_" + sha256(file_key.encode("utf-8")).hexdigest()[:32]


@contextmanager
def open_chroma_store() -> Iterator[chromadb.ClientAPI]:
    """Đóng kết nối sau mỗi lượt đọc hoặc ghi để giải phóng tệp chỉ mục trên Windows."""
    with chroma_lock, chromadb.PersistentClient(
        path=str(CONSTANTS.CHROMA_DIR), settings=Settings(anonymized_telemetry=False),
    ) as store:
        yield store


def chroma_sqlite_path() -> Path:
    """Trả đường dẫn SQLite của ChromaDB đang dùng."""
    return CONSTANTS.CHROMA_DIR / CONSTANTS.CHROMA_DB_NAME


def chroma_store_exists() -> bool:
    """Kiểm tra kho vector đã được tạo trên đĩa."""
    return chroma_sqlite_path().is_file()


def _read_vector_report(source: Path) -> tuple[dict, list[dict]]:
    """Đọc danh sách chunk trong báo cáo Step 04."""
    data = json.loads(source.read_text(encoding="utf-8-sig"))
    rows = data.get("all_nodes_to_store_vectorDB") if isinstance(data, dict) else None
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError(f"{source.name} cần có danh sách all_nodes_to_store_vectorDB.")
    return data, rows


def ensure_vector_report_file_id(source: Path, file_id: int) -> tuple[dict, list[dict]]:
    """Đổi metadata Step 04 cũ sang ID và giữ tiến độ đã lưu."""
    report, rows = _read_vector_report(source)
    changed = False
    for row in rows:
        metadata = row.get("metadata", {})
        if not isinstance(metadata, dict):
            raise ValueError("Metadata của chunk không hợp lệ.")
        if metadata.get(CONSTANTS.VECTOR_FILE_ID_KEY, file_id) != file_id:
            raise ValueError("ID tài liệu không khớp với báo cáo Step 04 đã lưu.")
        updated = {key: value for key, value in metadata.items() if key not in ("fileName", "pathFile")}
        updated[CONSTANTS.VECTOR_FILE_ID_KEY] = file_id
        if updated != row.get("metadata"):
            row["metadata"] = updated
            changed = True
        if "isSaveVTFinish" in row:
            del row["isSaveVTFinish"]
            changed = True
        if CONSTANTS.VECTOR_SAVED_FLAG not in row:
            row[CONSTANTS.VECTOR_SAVED_FLAG] = False
            changed = True
    if changed:
        write_json(source, report)
    return report, rows


def read_vector_progress(source: Path) -> tuple[int, int]:
    """Đếm số chunk đã lưu bền vững và tổng số chunk để báo tiến độ."""
    _, rows = _read_vector_report(source)
    saved = sum(row.get(CONSTANTS.VECTOR_SAVED_FLAG) is True for row in rows) if chroma_store_exists() else 0
    return saved, len(rows)


async def _embed_chunk(client: OpenRouter, model: str, row: dict) -> list[float]:
    """Lấy một vector từ nội dung text_to_vector."""
    try:
        reply = await client.embeddings.generate_async(
            model=model, input=row["text_to_vector"], encoding_format="float",
        )
    except ResponseValidationError:
        raise ValueError(f"Chunk {row['id']} có phản hồi embedding không đúng định dạng.") from None
    except OpenRouterError as error:
        raise ValueError(f"Chunk {row['id']} gặp lỗi OpenRouter HTTP {error.status_code}.") from None

    embedding = reply.data[0].embedding if not isinstance(reply, str) and len(reply.data) == 1 else None
    if not isinstance(embedding, list) or not embedding or not all(isfinite(value) for value in embedding):
        raise ValueError(f"Chunk {row['id']} chưa nhận được vector hợp lệ.")
    return embedding


def _normalize_hierarchy(value: object) -> dict | None:
    """Bỏ một cặp ngoặc vuông bọc ngoài, giữ các ngoặc nằm trong tiêu đề."""
    if isinstance(value, str) and value.lstrip().startswith("{"):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            # Hỗ trợ chunk cũ lưu hierarchy dưới dạng chuỗi thường.
            pass
    hierarchy = value if isinstance(value, dict) else {"text": value}
    text = hierarchy.get("text")
    if not isinstance(text, str):
        return None

    text = text.strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1].strip()
    return {**hierarchy, "text": text}


def read_hierarchy_text(value: object) -> str | None:
    """Đọc giá trị dùng để tìm chuỗi con trong ChromaDB."""
    hierarchy = _normalize_hierarchy(value)
    return hierarchy["text"] if hierarchy is not None else None


def _hierarchy_metadata(value: object) -> dict[str, str]:
    """Lưu cùng một giá trị đã chuẩn hóa trong hierarchy.text và hierarchy_text."""
    hierarchy = _normalize_hierarchy(value)
    if hierarchy is None:
        return {}
    return {"hierarchy": json.dumps(hierarchy, ensure_ascii=False), CONSTANTS.VECTOR_HIERARCHY_KEY: hierarchy["text"]}


def _chroma_metadata(row: dict) -> dict:
    """Mã hóa metadata của Step 04 và chuẩn hóa hierarchy trước khi lưu."""
    source = row.get("metadata", {})
    metadata = {
        key: value if isinstance(value, (str, int, float, bool)) else json.dumps(value, ensure_ascii=False)
        for key, value in source.items()
        if value is not None
    }
    metadata.update(_hierarchy_metadata(source.get("hierarchy")))
    return metadata


def ensure_hierarchy_filter(collection: Collection) -> None:
    """Chuẩn hóa hierarchy của các chunk đã lưu theo phiên bản hiện tại."""
    metadata = collection.metadata or {}
    if metadata.get("hierarchy_text_version") == CONSTANTS.VECTOR_HIERARCHY_VERSION:
        return

    # Chỉ cập nhật metadata theo ID, giữ nguyên văn bản PDF và embedding đã lưu.
    batch_size = CONSTANTS.CHROMA_BATCH_SIZE
    for offset in range(0, collection.count(), batch_size):
        rows = collection.get(limit=batch_size, offset=offset, include=["metadatas"])
        ids = []
        updates = []
        for row_id, row_metadata in zip(rows["ids"], rows["metadatas"] or [], strict=True):
            row_metadata = row_metadata or {}
            normalized = _hierarchy_metadata(row_metadata.get("hierarchy"))
            if any(row_metadata.get(key) != value for key, value in normalized.items()):
                ids.append(row_id)
                updates.append(normalized)
        if ids:
            collection.update(ids=ids, metadatas=updates)

    collection.modify(metadata={**metadata, "hierarchy_text_version": CONSTANTS.VECTOR_HIERARCHY_VERSION})


def ensure_collection_file_id(collection: Collection, file_id: int) -> None:
    """Gắn ID fileUpload vào collection cũ mà không tạo lại embedding."""
    metadata = collection.metadata or {}
    field = CONSTANTS.VECTOR_FILE_ID_KEY
    if metadata.get(field) == file_id:
        return
    if field in metadata:
        raise ValueError("ID tài liệu không khớp với collection đã lưu.")

    # ChromaDB dùng None để bỏ khóa metadata cũ trong thao tác update.
    batch_size = CONSTANTS.CHROMA_BATCH_SIZE
    for offset in range(0, collection.count(), batch_size):
        ids = collection.get(limit=batch_size, offset=offset, include=[])["ids"]
        if ids:
            collection.update(ids=ids, metadatas=[{field: file_id, "fileName": None, "pathFile": None} for _ in ids])
    collection.modify(metadata={**metadata, field: file_id})


async def save_vt_db_chromadb(
    step_04_json: str | Path, *, file_id: int, on_progress: Callable[[int, int], None] | None = None,
) -> None:
    """Tạo embedding và lưu chunk vào collection riêng của PDF."""
    source = Path(step_04_json).resolve()
    report, rows = ensure_vector_report_file_id(source, file_id)
    total = len(rows)
    if not rows:
        if on_progress is not None:
            on_progress(0, 0)
        return

    # ID ổn định để lần chạy lại có thể upsert và không tạo bản sao.
    if any(
        type(row.get("id")) is not int or row["id"] < 1
        or not isinstance(row.get("text_to_vector"), str) or not row["text_to_vector"].strip()
        or not isinstance(row.get("metadata", {}), dict)
        for row in rows
    ) or len({row["id"] for row in rows}) != total:
        raise ValueError("Mỗi chunk phải có id nguyên dương riêng, text_to_vector và metadata hợp lệ.")

    client, model = openrouter_client(
        CONSTANTS.EMBEDDING_MODEL_FIELD, timeout_ms=CONSTANTS.OPENROUTER_SHORT_TIMEOUT_MS,
    )
    # Tên lưu trên đĩa phân biệt cả các PDF trùng tên hiển thị.
    file_key = source.parent.name
    collection_name = vector_collection_name(file_key)
    pending = []
    changed = False
    with open_chroma_store() as store:
        collection = store.get_or_create_collection(
            name=collection_name, embedding_function=None,
            metadata={"storedFile": file_key, "embeddingModel": model},
        )
        collection_metadata = collection.metadata or {}
        if collection_metadata.get("storedFile") != file_key:
            raise ValueError("Tên tài liệu không khớp với collection đã lưu.")
        if collection_metadata.get("embeddingModel") != model:
            raise ValueError("Model embedding trong key2.json khác model của collection đã lưu.")
        ensure_collection_file_id(collection, file_id)

        # Đối chiếu ChromaDB với JSON để tiếp tục nếu dừng giữa lúc lưu và ghi cờ.
        for batch in batched(rows, CONSTANTS.MAX_OPENROUTER_REQUESTS):
            records = collection.get(ids=[str(row["id"]) for row in batch], include=["documents"])
            documents = dict(zip(records["ids"], records["documents"], strict=True))
            for row in batch:
                saved = documents.get(str(row["id"])) == row["text_to_vector"]
                if row.get(CONSTANTS.VECTOR_SAVED_FLAG) is not saved:
                    row[CONSTANTS.VECTOR_SAVED_FLAG] = saved
                    changed = True
                if not saved:
                    pending.append(row)
    if changed:
        write_json(source, report)
    saved_count = total - len(pending)
    if on_progress is not None:
        on_progress(saved_count, total)

    async with client:
        for batch in batched(pending, CONSTANTS.MAX_OPENROUTER_REQUESTS):
            # Gửi tối đa 20 request. Giữ các vector đã trả thành công nếu một request bị lỗi.
            results = await asyncio.gather(
                *(_embed_chunk(client, model, row) for row in batch), return_exceptions=True,
            )
            ready = [(row, vector) for row, vector in zip(batch, results, strict=True) if isinstance(vector, list)]
            if ready:
                with open_chroma_store() as store:
                    store.get_collection(collection_name, embedding_function=None).upsert(
                        ids=[str(row["id"]) for row, _ in ready],
                        embeddings=[vector for _, vector in ready],
                        documents=[row["text_to_vector"] for row, _ in ready],
                        metadatas=[{"chunkId": row["id"], **_chroma_metadata(row)} for row, _ in ready],
                    )
                # Đánh dấu và báo tiến độ sau khi ChromaDB xác nhận lưu.
                for row, _ in ready:
                    row[CONSTANTS.VECTOR_SAVED_FLAG] = True
                write_json(source, report)
                saved_count += len(ready)
                if on_progress is not None:
                    on_progress(saved_count, total)
            for result in results:
                if isinstance(result, BaseException):
                    raise result
