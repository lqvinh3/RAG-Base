import asyncio
import json
from collections.abc import Callable
from hashlib import sha256
from itertools import batched
from math import isfinite
from pathlib import Path

import chromadb
from chromadb.config import Settings
from openrouter import OpenRouter
from openrouter.errors import OpenRouterError, ResponseValidationError

from .step_01_process_pdf_indent import write_json
from .step_02_DanhGia_Evaluate_EachPagePDF import openrouter_client


CHROMA_DIR = Path(__file__).resolve().parent.parent / "ChromaDB"
MAX_EMBEDDING_REQUESTS = 20
SAVED_FLAG = "isFinishSaveVtDB"


def _read_vector_report(source: Path) -> tuple[dict, list[dict]]:
    """Đọc danh sách chunk trong báo cáo Step 04."""
    data = json.loads(source.read_text(encoding="utf-8-sig"))
    rows = data.get("all_nodes_to_store_vectorDB") if isinstance(data, dict) else None
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError(f"{source.name} cần có danh sách all_nodes_to_store_vectorDB.")
    return data, rows


def read_vector_progress(source: Path) -> tuple[int, int]:
    """Đếm số chunk đã lưu bền vững và tổng số chunk để báo tiến độ."""
    _, rows = _read_vector_report(source)
    saved = sum(row.get(SAVED_FLAG) is True for row in rows) if (CHROMA_DIR / "chroma.sqlite3").is_file() else 0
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


def _chroma_metadata(row: dict) -> dict:
    """Giữ metadata của Step 04, mã hóa đối tượng lồng thành chuỗi JSON."""
    return {
        key: value if isinstance(value, (str, int, float, bool)) else json.dumps(value, ensure_ascii=False)
        for key, value in row.get("metadata", {}).items()
        if value is not None
    }


async def save_vt_db_chromadb(
    step_04_json: str | Path, *, on_progress: Callable[[int, int], None] | None = None,
) -> None:
    """Tạo embedding và lưu chunk vào collection riêng của PDF."""
    source = Path(step_04_json).resolve()
    report, rows = _read_vector_report(source)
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

    client, model = openrouter_client("modelEmbedding", timeout_ms=120_000)
    # Tên lưu trên đĩa phân biệt cả các PDF trùng tên hiển thị.
    file_key = source.parent.name
    collection_name = "pdf_" + sha256(file_key.encode("utf-8")).hexdigest()[:32]
    store = chromadb.PersistentClient(path=str(CHROMA_DIR), settings=Settings(anonymized_telemetry=False))
    collection = store.get_or_create_collection(
        name=collection_name, embedding_function=None,
        metadata={"storedFile": file_key, "embeddingModel": model},
    )
    if (collection.metadata or {}).get("embeddingModel") != model:
        raise ValueError("Model embedding trong key2.json khác model của collection đã lưu.")

    # Đối chiếu ChromaDB với JSON để khôi phục nếu dừng sau upsert nhưng trước khi ghi cờ.
    pending = []
    changed = False
    for batch in batched(rows, MAX_EMBEDDING_REQUESTS):
        records = collection.get(ids=[str(row["id"]) for row in batch], include=["documents"])
        documents = dict(zip(records["ids"], records["documents"], strict=True))
        for row in batch:
            saved = documents.get(str(row["id"])) == row["text_to_vector"]
            if row.get(SAVED_FLAG) is not saved:
                row[SAVED_FLAG] = saved
                changed = True
            if not saved:
                pending.append(row)
    if changed:
        write_json(source, report)
    saved_count = total - len(pending)
    if on_progress is not None:
        on_progress(saved_count, total)

    async with client:
        for batch in batched(pending, MAX_EMBEDDING_REQUESTS):
            # Gửi tối đa 20 request. Giữ các vector đã trả thành công nếu một request bị lỗi.
            results = await asyncio.gather(
                *(_embed_chunk(client, model, row) for row in batch), return_exceptions=True,
            )
            ready = [(row, vector) for row, vector in zip(batch, results, strict=True) if isinstance(vector, list)]
            if ready:
                collection.upsert(
                    ids=[str(row["id"]) for row, _ in ready],
                    embeddings=[vector for _, vector in ready],
                    documents=[row["text_to_vector"] for row, _ in ready],
                    metadatas=[{"chunkId": row["id"], **_chroma_metadata(row)} for row, _ in ready],
                )
                # Đánh dấu và báo tiến độ sau khi ChromaDB xác nhận lưu.
                for row, _ in ready:
                    row[SAVED_FLAG] = True
                write_json(source, report)
                saved_count += len(ready)
                if on_progress is not None:
                    on_progress(saved_count, total)
            for result in results:
                if isinstance(result, BaseException):
                    raise result
