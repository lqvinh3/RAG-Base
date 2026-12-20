import json
import re
from collections.abc import Callable
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf


WORK_DIR = Path(__file__).resolve().parent
PROCESS_DIR = WORK_DIR.parent / "create_vector_db_process"
INDENT_JSON = "step_01_pdf_indent.json"
INDENT_PDF = "step_01_pdf_indent.pdf"
IMAGES_DIR = "test-phan-cum-pdf-image"


def write_json(path: Path, data: dict) -> None:
    """Thay file kết quả sau khi ghi xong JSON."""
    # Ghi vào file tạm cùng ổ đĩa để chỉ thay file chính sau khi ghi hoàn tất.
    with TemporaryDirectory(prefix=".pdf-output-", dir=path.parent) as folder:
        pending = Path(folder) / path.name
        with pending.open("w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        pending.replace(path)


def _find_line_hits(image: pymupdf.Pixmap, dpi: int, ink_threshold: int) -> list[dict]:
    """Tìm điểm chạm vào đầu mỗi dòng chữ trên ảnh."""
    # Đổi ảnh sang xám rồi đánh dấu pixel tối theo ngưỡng mực.
    gray = pymupdf.Pixmap(pymupdf.csGRAY, image)
    width, height, stride = gray.width, gray.height, gray.stride
    lookup = bytes(value <= ink_threshold for value in range(256))
    mask = gray.samples.translate(lookup)
    left, right = round(width * 0.025), round(width * 0.925)
    top, bottom = round(height * 0.05), round(height * 0.95)
    # Đếm pixel mực trong vùng nội dung sau khi lọc các nét ngang dài.
    horizontal_rule = re.compile(rb"\x01{%d,}" % max(12, round(dpi / 3)))
    counts = [
        horizontal_rule.sub(b"", mask[y * stride + left : y * stride + right]).count(1)
        for y in range(top, bottom)
    ]

    bands = []
    radius = max(3, round(dpi * 0.1))
    noise_floor = max(3, round(dpi * 0.045))
    join_gap = max(1, round(dpi / 150))
    # Nhóm các hàng đủ mực và nằm gần nhau thành một dải chữ.
    for index, count in enumerate(counts):
        local_peak = max(counts[max(0, index - radius) : index + radius + 1])
        if count < max(noise_floor, local_peak * 0.2):
            continue
        y = top + index
        # Mở dải mới khi khoảng cách lớn, còn lại kéo dài dải gần nhất.
        if not bands or y - bands[-1][1] > join_gap + 1:
            bands.append([y, y])
        else:
            bands[-1][1] = y

    hits = []
    min_height = max(3, round(dpi * 0.04))
    support_width = max(2, round(dpi / 40))
    # Bỏ dải quá thấp rồi quét từ trái sang để tìm đầu dòng.
    for start, end in bands:
        band_height = end - start + 1
        if band_height < min_height:
            continue
        required_ink = max(3, band_height // 5)
        letter_ink = max(4, round(band_height * 0.36))
        first_row, last_row = start * stride, (end + 1) * stride
        middle = (start + end) / 2
        for x in range(left, right - 1):
            column = mask[first_row + x : last_row + x : stride]
            neighbor = mask[first_row + x + 1 : last_row + x + 1 : stride]
            # Kiểm tra mực ở hai cột kề nhau để loại nhiễu đứng riêng.
            if column.count(1) < required_ink or neighbor.count(1) < 2:
                continue
            has_letter_stroke = any(
                mask[first_row + candidate : last_row + candidate : stride].count(1) >= letter_ink
                for candidate in range(x, min(right, x + support_width))
            )
            # Chỉ chốt điểm chạm khi vùng gần đó đủ mực để là nét chữ.
            if not has_letter_stroke:
                continue
            y = min(
                (start + offset for offset, value in enumerate(column) if value),
                key=lambda row: (mask[row * stride : row * stride + x].count(1), abs(row - middle)),
            )
            hits.append({"x_px": x, "y_px": y, "top_px": start, "bottom_px": end})
            break
    return hits


def process_pdf_indent(
    input_pdf: str | Path,
    tolerance: float = 10,
    *,
    output_dir: Path,
    excluded_pages: set[int],
    on_page: Callable[[int, int], None],
    dpi: int = 150,
    ink_threshold: int = 175,
) -> Path:
    """Phân cụm PDF và trả đường dẫn JSON trong thư mục cùng tên tài liệu."""
    # Kiểm tra dung sai, độ phân giải và ngưỡng mực trước khi tạo ảnh.
    if not isfinite(tolerance) or tolerance < 0:
        raise ValueError("Ngưỡng gom cụm phải là số hữu hạn lớn hơn hoặc bằng 0.")
    if type(dpi) is not int or dpi <= 0 or type(ink_threshold) is not int or not 0 <= ink_threshold < 255:
        raise ValueError("DPI phải là số nguyên dương và ngưỡng mực phải nằm trong khoảng 0–254.")

    source = Path(input_pdf).resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Không tìm thấy tệp PDF: {source}")
    # Các tệp đầu ra nằm trong thư mục làm việc riêng của lượt xử lý.
    json_path = output_dir / INDENT_JSON
    pdf_path = output_dir / INDENT_PDF
    images_path = (output_dir / IMAGES_DIR).resolve()
    if images_path.parent != output_dir or pdf_path.resolve() == source:
        raise ValueError("Đường dẫn PDF đánh dấu hoặc thư mục ảnh không hợp lệ.")

    pages = []
    # Mỗi trang hợp lệ được kết xuất thành PNG trước khi dò nét chữ.
    with pymupdf.open(source) as doc:
        if not doc.is_pdf or not doc.page_count:
            raise ValueError("Tệp đầu vào phải là PDF có ít nhất một trang.")
        if doc.needs_pass:
            raise ValueError("Hãy mở khóa PDF trước khi tách ảnh.")
        # Giữ số trang gốc trong JSON dù PDF đánh dấu chỉ chứa các trang được chọn.
        if any(not 1 <= number <= doc.page_count for number in excluded_pages) or len(excluded_pages) == doc.page_count:
            raise ValueError("Danh sách loại trừ không hợp lệ hoặc không còn trang để xử lý.")
        images_path.mkdir(parents=True, exist_ok=True)
        for number in range(1, doc.page_count + 1):
            if number in excluded_pages:
                continue
            page = doc[number - 1]
            original_image = images_path / f"page_{number:03d}.png"
            marked_image = images_path / f"page_{number:03d}_marked.png"
            # Kiểm tra ảnh trang không ghi đè các file gốc hoặc file tổng hợp.
            if {original_image.resolve(), marked_image.resolve()} & {source, json_path, pdf_path}:
                raise ValueError(f"Đường dẫn ảnh trang {number} trùng tệp đầu vào hoặc đầu ra.")
            raster = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
            raster.save(original_image)
            pages.append({
                "page": number, "image": original_image.name, "marked_image": marked_image.name,
                "width_px": raster.width, "height_px": raster.height,
                "width_pt": page.rect.width, "height_pt": page.rect.height,
            })

    all_hits = []
    # Dò điểm chạm trên từng ảnh và gắn số trang cho mọi điểm.
    for page_info in pages:
        image = pymupdf.Pixmap(images_path / page_info["image"])
        hits = _find_line_hits(image, dpi, ink_threshold)
        page_info["hits"] = hits
        page_info["line_count"] = len(hits)
        for hit in hits:
            hit["page"] = page_info["page"]
            all_hits.append(hit)

    clusters = []
    # Gom theo vị trí ngang. Điểm vượt dung sai của cụm hiện tại mở level mới.
    for hit in sorted(all_hits, key=lambda item: item["x_px"]):
        if not clusters or hit["x_px"] - clusters[-1][0]["x_px"] > tolerance:
            clusters.append([])
        hit["level"] = len(clusters) - 1
        clusters[-1].append(hit)
    levels = [round(sum(item["x_px"] for item in group) / len(group), 1) for group in clusters]

    root = {
        "level": -1, "indent_px": 0, "text": "ROOT", "children": [],
        "dpi": dpi, "coordinate_unit": "px", "indent_levels_map": levels,
        "line_count": len(all_hits),
    }
    stack = [root]
    # Dựng cây theo thứ tự đọc và quay lên cha khi độ thụt giảm hoặc bằng nhau.
    for hit in all_hits:
        level = hit["level"]
        while stack[-1]["level"] >= level:
            stack.pop()
        node = {**hit, "indent_px": levels[level], "text": "", "children": []}
        stack[-1]["children"].append(node)
        stack.append(node)

    # Ghép các ảnh đã đánh dấu thành PDF và đặt nhãn level vào từng trang.
    with pymupdf.open() as marked_pdf:
        for index, page_info in enumerate(pages, start=1):
            image = pymupdf.Pixmap(images_path / page_info["image"])
            # Vẽ vạch đỏ từ mép ảnh đến điểm chạm đầu dòng.
            for hit in page_info["hits"]:
                x, y = hit["x_px"], hit["y_px"]
                image.set_rect(pymupdf.IRect(0, y, x, min(y + 2, image.height)), (255, 0, 0))
            marked_image = images_path / page_info["marked_image"]
            image.save(marked_image)
            page = marked_pdf.new_page(width=page_info["width_pt"], height=page_info["height_pt"])
            page.insert_image(page.rect, filename=marked_image, keep_proportion=False)
            # Đổi tọa độ pixel sang tọa độ PDF trước khi in nhãn.
            for hit in page_info["hits"]:
                x_pt = hit["x_px"] * page.rect.width / image.width
                y_pt = hit["y_px"] * page.rect.height / image.height
                label = f"L{hit['level']} ({hit['x_px']} px)"
                label_x = x_pt - pymupdf.get_text_length(label, fontsize=6) - 2
                # Chỉ in nhãn khi còn chỗ ở phía trái điểm chạm.
                if label_x >= 2:
                    page.insert_text((label_x, y_pt - 2), label, fontsize=6, color=(0, 0, 1))
            on_page(index, len(pages))
        with TemporaryDirectory(prefix=".pdf-output-", dir=output_dir) as folder:
            pending_pdf = Path(folder) / pdf_path.name
            marked_pdf.save(pending_pdf, deflate=True)
            pending_pdf.replace(pdf_path)

    # Lưu thông tin ảnh trang và liệt kê các level trên từng trang theo thứ tự số.
    root["pages"] = [{key: value for key, value in page_info.items() if key != "hits"} for page_info in pages]

    level_info = []
    for page_info in pages:
        levels_on_page = sorted({hit["level"] for hit in page_info["hits"]})
        level_info.append({
            "page": page_info["page"],
            "levels": ",".join(map(str, levels_on_page)),
            "isTableOfContent": False,
        })
    root["list_level_info_appear_first_time"] = level_info
    write_json(json_path, root)
    return json_path


def read_page_numbers(indent: dict) -> list[int]:
    """Đọc số trang gốc theo thứ tự vật lý của PDF đã đánh dấu."""
    return [page["page"] for page in indent["pages"]]
