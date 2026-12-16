import json  # Ghi các tọa độ điểm chạm và cây thụt lề ra JSON.
import re  # Tìm vệt gạch ngang liền mạch trong mặt nạ.
import sys  # Chọn mã hóa khi in kết quả trong PowerShell.
from math import isfinite  # Kiểm tra ngưỡng gom cụm.
from pathlib import Path  # Chuẩn hóa các đường dẫn tệp.

import pymupdf  # Render PDF thành PNG và thao tác trên pixel.


# Tìm một điểm chạm từ trái sang phải cho mỗi hàng chữ phát hiện trong ảnh.
def _find_line_hits(image: pymupdf.Pixmap, dpi: int, ink_threshold: int) -> list[dict]:  # Chỉ đọc pixel trên ảnh.
    gray = pymupdf.Pixmap(pymupdf.csGRAY, image)  # Đổi ảnh RGB sang độ sáng để nhận diện mực.
    width, height, stride = gray.width, gray.height, gray.stride  # Lấy kích thước ảnh và bước nhảy giữa hai hàng.
    lookup = bytes(value <= ink_threshold for value in range(256))  # Pixel tối thành 1, nền sáng thành 0.
    mask = gray.samples.translate(lookup)  # Tạo mặt nạ mực từ ảnh chưa vẽ vạch đỏ.
    left, right = round(width * 0.025), round(width * 0.925)  # Bỏ viền mép trái và vùng watermark bên phải.
    top, bottom = round(height * 0.05), round(height * 0.95)  # Bỏ vùng sát mép trên và mép dưới.
    horizontal_rule = re.compile(rb"\x01{%d,}" % max(12, round(dpi / 3)))  # Nhận biết vệt ngang liền dài ít nhất khoảng một phần ba inch.
    counts = [  # Đếm mật độ mực để tìm dải chữ, bỏ vệt ngang dài khỏi phép đếm.
        horizontal_rule.sub(b"", mask[y * stride + left : y * stride + right]).count(1)  # Giữ nguyên mặt nạ gốc cho bước dò điểm chạm.
        for y in range(top, bottom)  # Đếm lần lượt các hàng trong vùng nội dung.
    ]  # Kết thúc danh sách mật độ mực.

    bands = []  # Mỗi dải gom các hàng pixel thuộc cùng một dòng chữ.
    radius = max(3, round(dpi * 0.1))  # Xét mật độ trong vùng lân cận quanh từng hàng.
    noise_floor = max(3, round(dpi * 0.045))  # Bỏ các hàng chỉ có vài đốm tối.
    join_gap = max(1, round(dpi / 150))  # Cho nối những khoảng trống nhỏ bên trong một dòng.
    for index, count in enumerate(counts):  # Tìm các hàng có mật độ chữ đủ rõ.
        local_peak = max(counts[max(0, index - radius) : index + radius + 1])  # Lấy mật độ cao nhất trong vùng lân cận.
        if count < max(noise_floor, local_peak * 0.2):  # Dùng vùng mật độ thấp để ngăn nối hai dòng sát nhau.
            continue  # Bỏ hàng trống hoặc chỉ có nhiễu.
        y = top + index  # Đổi chỉ số hàng về tọa độ của cả ảnh.
        if not bands or y - bands[-1][1] > join_gap + 1:  # Tách dòng khi có đủ khoảng trống.
            bands.append([y, y])  # Ghi hàng đầu tiên của dải mới.
        else:  # Hàng hiện tại vẫn thuộc dải ngay trước.
            bands[-1][1] = y  # Mở rộng dải xuống hàng hiện tại.

    hits = []  # Lưu điểm chạm đủ điều kiện của từng dải.
    min_height = max(3, round(dpi * 0.04))  # Bỏ dải quá mỏng để giảm nhận nhầm gạch ngang hoặc nhiễu.
    support_width = max(2, round(dpi / 40))  # Kiểm tra thêm vài pixel về bên phải điểm chạm.
    for start, end in bands:  # Lần lượt quét ngang mỗi dòng từ trái sang phải.
        band_height = end - start + 1  # Tính chiều cao dải theo pixel.
        if band_height < min_height:  # Kiểm tra dải có đủ chiều cao của nét chữ.
            continue  # Bỏ qua vệt mực quá mỏng.
        required_ink = max(3, band_height // 5)  # Yêu cầu cột đầu có nhiều pixel tối để bỏ nhiễu đơn lẻ.
        letter_ink = max(4, round(band_height * 0.36))  # Tìm một nét cao hơn vệt gạch ngang ở gần điểm chạm.
        first_row, last_row = start * stride, (end + 1) * stride  # Tính biên byte để đọc các cột trong dải.
        middle = (start + end) / 2  # Ưu tiên điểm trên nét mực gần giữa dòng.
        for x in range(left, right - 1):  # Dò từng cột từ mép trái vùng nội dung.
            column = mask[first_row + x : last_row + x : stride]  # Lấy các pixel của cột trong dải.
            neighbor = mask[first_row + x + 1 : last_row + x + 1 : stride]  # Kiểm tra cột sát bên có nét mực hỗ trợ.
            if column.count(1) < required_ink or neighbor.count(1) < 2:  # Bỏ ứng viên mỏng hoặc rời rạc.
                continue  # Dò tiếp sang phải khi chưa gặp nét phù hợp.
            has_letter_stroke = any(  # Xác nhận gần đó có một cột tối đủ cao như nét chữ.
                mask[first_row + candidate : last_row + candidate : stride].count(1) >= letter_ink  # Đếm độ cao nét trong cột bên cạnh.
                for candidate in range(x, min(right, x + support_width))  # Chỉ xét vài pixel sát điểm chạm.
            )  # Kết thúc kiểm tra nét theo chiều dọc.
            if not has_letter_stroke:  # Loại các vệt thấp kéo dài như dấu gạch dưới.
                continue  # Tìm vùng mực có dáng nét chữ ở phía sau.
            y = min(  # Chọn một pixel tối tại cột x mà phía trước ít vệt mực nhất.
                (start + offset for offset, value in enumerate(column) if value),  # Chỉ xét các hàng thực sự có mực ở x.
                key=lambda row: (mask[row * stride : row * stride + x].count(1), abs(row - middle)),  # Ưu tiên vạch ít chồng lên nhiễu và gần giữa dòng.
            )  # Đây là hàng kết thúc vạch tại điểm chạm.
            hits.append({"x_px": x, "y_px": y, "top_px": start, "bottom_px": end})  # Lưu điểm chạm và phạm vi dòng theo pixel.
            break  # Mỗi dải chỉ lấy lần chạm đầu tiên từ trái.
    return hits  # Trả điểm chạm theo thứ tự từ trên xuống dưới.


# Tách PDF thành ảnh, dò lề theo pixel và xuất ảnh đánh dấu, PDF cùng cây JSON.
def process_pdf_indent(  # Dùng được như một hàm độc lập.
    input_pdf: str | Path,  # PDF gốc, kể cả PDF scan chỉ chứa ảnh.
    output_json: str | Path = "file_inden.json",  # Tệp JSON lưu cây và tọa độ.
    output_pdf: str | Path = "file_inden.pdf",  # PDF tổng hợp từ các ảnh đã đánh dấu.
    tolerance: float = 10,  # Độ rộng cụm thụt lề theo pixel ở DPI đã chọn.
    *,  # Các tham số mới được đặt tên rõ khi gọi.
    output_images_dir: str | Path | None = None,  # Thư mục lưu ảnh gốc và ảnh có vạch.
    dpi: int = 150,  # Độ phân giải dùng khi tách ảnh từng trang.
    ink_threshold: int = 175,  # Ngưỡng độ sáng tối đa để xem pixel là mực.
) -> dict:  # Trả cùng cây dữ liệu đã ghi vào JSON.
    if not isfinite(tolerance) or tolerance < 0:  # Chỉ nhận ngưỡng gom cụm hữu hạn và không âm.
        raise ValueError("Ngưỡng gom cụm phải là số hữu hạn lớn hơn hoặc bằng 0.")  # Không xử lý nếu ngưỡng sai.
    if type(dpi) is not int or dpi <= 0 or type(ink_threshold) is not int or not 0 <= ink_threshold < 255:  # Kiểm tra tùy chọn ảnh.
        raise ValueError("DPI phải là số nguyên dương và ngưỡng mực phải nằm trong khoảng 0–254.")  # Báo rõ phạm vi được dùng.

    source = Path(input_pdf).resolve()  # Xác định đường dẫn tuyệt đối của PDF gốc.
    json_path = Path(output_json).resolve()  # Xác định vị trí lưu JSON.
    pdf_path = Path(output_pdf).resolve()  # Xác định vị trí lưu PDF đánh dấu.
    images_path = Path(output_images_dir).resolve() if output_images_dir else pdf_path.with_name(pdf_path.stem + "_images")  # Dùng thư mục gần PDF đầu ra nếu không ghi rõ.
    if not source.is_file():  # Kiểm tra PDF đầu vào trước khi lưu bất kỳ kết quả nào.
        raise FileNotFoundError(f"Không tìm thấy tệp PDF: {source}")  # Báo đường dẫn đang được dùng.
    if len({source, json_path, pdf_path, images_path}) != 4:  # Kiểm tra đường dẫn tệp và thư mục đầu ra khác nhau.
        raise ValueError("PDF gốc, PDF kết quả, JSON và thư mục ảnh phải có đường dẫn khác nhau.")  # Tránh ghi nhầm lên đầu vào.
    for output in (json_path, pdf_path):  # Kiểm tra nơi lưu hai tệp chính.
        if not output.parent.is_dir():  # Thư mục cha của tệp kết quả phải tồn tại.
            raise FileNotFoundError(f"Không tìm thấy thư mục đầu ra: {output.parent}")  # Báo sớm nếu đường dẫn bị sai.
        if output.exists() and not output.is_file():  # Đầu ra phải là tên tệp.
            raise ValueError(f"Đường dẫn đầu ra không phải tệp: {output}")  # Không ghi đè lên thư mục.

    pages = []  # Ghi đường dẫn ảnh và kích thước mỗi trang khi tách PDF.
    with pymupdf.open(source) as doc:  # Chỉ dùng PDF đầu vào để render các trang.
        if not doc.is_pdf or not doc.page_count:  # Kiểm tra nguồn là PDF có trang.
            raise ValueError("Tệp đầu vào phải là PDF có ít nhất một trang.")  # Báo sớm tài liệu không xử lý được.
        if doc.needs_pass:  # Kiểm tra tài liệu được bảo vệ bằng mật khẩu.
            raise ValueError("Hãy mở khóa PDF trước khi tách ảnh.")  # Yêu cầu quyền mở nội dung.
        images_path.mkdir(parents=True, exist_ok=True)  # Tạo thư mục để lưu các PNG.
        for number, page in enumerate(doc, start=1):  # Tách lần lượt tất cả các trang gốc.
            original_image = images_path / f"page_{number:03d}.png"  # PNG gốc của trang, chưa vẽ dấu.
            marked_image = images_path / f"page_{number:03d}_marked.png"  # PNG sẽ được vẽ vạch đỏ.
            if {original_image.resolve(), marked_image.resolve()} & {source, json_path, pdf_path}:  # Đề phòng một tên đầu ra trùng đường dẫn ảnh.
                raise ValueError(f"Đường dẫn ảnh trang {number} trùng tệp đầu vào hoặc đầu ra.")  # Dừng trước khi ghi trùng.
            raster = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)  # Render đúng hướng đang hiển thị của trang.
            raster.save(original_image)  # Lưu PNG gốc để bước dò mở ảnh này.
            pages.append({  # Giữ thông tin cần thiết cho bước dò và tạo PDF kết quả.
                "page": number, "image": original_image.name, "marked_image": marked_image.name,  # Gắn tên ảnh với số trang.
                "width_px": raster.width, "height_px": raster.height,  # Kích thước ảnh tính theo pixel.
                "width_pt": page.rect.width, "height_pt": page.rect.height,  # Kích thước trang khi đưa ảnh trở lại PDF.
            })  # Kết thúc thông tin trang.

    all_hits = []  # Gom điểm chạm trong thứ tự trang và thứ tự đọc từ trên xuống.
    for page_info in pages:  # Bắt đầu xử lý sau khi đã tách xong các PNG.
        image = pymupdf.Pixmap(images_path / page_info["image"])  # Mở lại PNG, mọi phép đo sau đây dựa trên ảnh.
        hits = _find_line_hits(image, dpi, ink_threshold)  # Dò từng hàng từ trái tới mực đầu tiên có đủ độ rõ.
        page_info["hits"] = hits  # Giữ các điểm chạm để vẽ đúng trên ảnh của trang.
        page_info["line_count"] = len(hits)  # Ghi số dòng vừa nhận diện.
        for hit in hits:  # Gắn số trang với điểm chạm.
            hit["page"] = page_info["page"]  # Dùng số trang bắt đầu từ 1 trong JSON.
            all_hits.append(hit)  # Cập nhật danh sách điểm cần gom cụm.

    clusters = []  # Tạo các cụm tọa độ x từ trái sang phải.
    for hit in sorted(all_hits, key=lambda item: item["x_px"]):  # Gom cụm bằng pixel của điểm chạm.
        if not clusters or hit["x_px"] - clusters[-1][0]["x_px"] > tolerance:  # So với đầu cụm để không nối chuỗi vượt ngưỡng.
            clusters.append([])  # Mở cụm khi điểm mới ở ngoài ngưỡng.
        hit["level"] = len(clusters) - 1  # Gán mức thụt lề theo thứ tự từ trái.
        clusters[-1].append(hit)  # Thêm điểm chạm vào đúng cụm.
    levels = [round(sum(item["x_px"] for item in group) / len(group), 1) for group in clusters]  # Tính mốc trung bình của các cụm.

    root = {  # Ghi cây thụt lề cùng thông tin giúp đối chiếu ảnh.
        "level": -1, "indent_px": 0, "text": "ROOT", "children": [],  # Khởi tạo nút gốc tương thích với cấu trúc cũ.
        "dpi": dpi, "coordinate_unit": "px", "indent_levels_map": levels,  # Công bố đơn vị và mốc x.
        "line_count": len(all_hits),  # Đếm số điểm chạm mà phương pháp ảnh tìm thấy.
    }  # Kết thúc thông tin nút gốc.
    stack = [root]  # Giữ những nút có thể làm cha của dòng tiếp theo.
    for hit in all_hits:  # Dựng cây từ thứ tự dòng trên ảnh.
        level = hit["level"]  # Lấy mức đã gán trong bước gom cụm.
        while stack[-1]["level"] >= level:  # Bỏ các nút ngang cấp hoặc sâu hơn dòng mới.
            stack.pop()  # Tìm nút cha gần nhất có mức nhỏ hơn.
        node = {**hit, "indent_px": levels[level], "text": "", "children": []}  # Lưu tọa độ và cây, ảnh chưa được nhận dạng chữ.
        stack[-1]["children"].append(node)  # Gắn dòng vào đúng mức trong cây.
        stack.append(node)  # Cho phép dòng này nhận các dòng sâu hơn.

    with pymupdf.open() as marked_pdf:  # Tạo bản PDF mới từ các PNG đã vẽ.
        for page_info in pages:  # Vẽ vạch trên bản sao ảnh của từng trang.
            image = pymupdf.Pixmap(images_path / page_info["image"])  # Mở ảnh gốc để giữ nguyên bản PNG ban đầu.
            for hit in page_info["hits"]:  # Dùng đúng điểm mực đã xác định trước khi vẽ.
                x, y = hit["x_px"], hit["y_px"]  # Tọa độ pixel mực đầu tiên của dòng.
                image.set_rect(pymupdf.IRect(0, y, x, min(y + 2, image.height)), (255, 0, 0))  # Vẽ đỏ đến ngay trước pixel mực, giữ lại pixel chạm.
            marked_image = images_path / page_info["marked_image"]  # Xác định PNG đánh dấu của trang hiện tại.
            image.save(marked_image)  # Lưu ảnh có vạch để xem riêng từng trang.
            page = marked_pdf.new_page(width=page_info["width_pt"], height=page_info["height_pt"])  # Khôi phục kích thước hiển thị của trang.
            page.insert_image(page.rect, filename=marked_image, keep_proportion=False)  # Đưa PNG đánh dấu vào bản PDF kiểm tra.
            for hit in page_info["hits"]:  # Ghi thêm nhãn cụm vào lề của bản PDF kiểm tra.
                x_pt = hit["x_px"] * page.rect.width / image.width  # Đổi x từ pixel sang point PDF.
                y_pt = hit["y_px"] * page.rect.height / image.height  # Đổi y từ pixel sang point PDF.
                label = f"L{hit['level']} ({hit['x_px']} px)"  # Ghi số cụm cùng tọa độ chạm.
                label_x = x_pt - pymupdf.get_text_length(label, fontsize=6) - 2  # Căn nhãn trước điểm chạm.
                if label_x >= 2:  # Chỉ đặt nhãn nếu có đủ chỗ trước chữ.
                    page.insert_text((label_x, y_pt - 2), label, fontsize=6, color=(0, 0, 1))  # Thêm nhãn xanh phía trên vạch.
        marked_pdf.save(pdf_path, deflate=True)  # Lưu PDF tổng hợp các ảnh đã đánh dấu.

    root["pages"] = [{key: value for key, value in page_info.items() if key != "hits"} for page_info in pages]  # Lưu tên ảnh mỗi trang mà không lặp điểm chạm.
    with json_path.open("w", encoding="utf-8") as handle:  # Dùng UTF-8 cho dữ liệu xuất ra.
        json.dump(root, handle, ensure_ascii=False, indent=2)  # Ghi cây thụt lề dễ đọc.
        handle.write("\n")  # Kết thúc tệp bằng một dòng mới.
    return root  # Trả dữ liệu để bài test kiểm tra trực tiếp.


if __name__ == "__main__":  # Chỉ chạy lời gọi mẫu khi mở trực tiếp file Python.
    sys.stdout.reconfigure(encoding="utf-8")  # Giữ tiếng Việt khi chạy qua PowerShell.
    sys.stderr.reconfigure(encoding="utf-8")  # Giữ tiếng Việt trong thông báo lỗi.
    folder = Path(__file__).resolve().parent  # Lấy thư mục script để đặt tệp kết quả.
    filePath = folder.parent / "__USER_UPLOAD_PDF" / "2_page_LuatDoanhNghiep__U_1_20261215_13_10_10_055.pdf"  # Dùng trực tiếp PDF scan gốc.
    json_output = folder / "file_inden.json"  # Đặt tên JSON đầu ra.
    pdf_output = folder / "file_inden.pdf"  # Đặt tên PDF kiểm tra.
    images_output = folder / "file_inden_images"  # Đặt thư mục chứa PNG gốc và PNG đánh dấu.
    try:  # Chạy với các tham số truyền trực tiếp trong Python.
        result = process_pdf_indent(  # Gọi đúng hàm đang được kiểm tra.
            input_pdf=filePath,  # Truyền đường dẫn PDF gốc.
            output_json=json_output,  # Ghi cây và tọa độ vào JSON.
            output_pdf=pdf_output,  # Ghi PDF tổng hợp.
            tolerance=10,  # Gộp điểm chạm trong cụm rộng tối đa 10 pixel.
            output_images_dir=images_output,  # Lưu từng trang dưới hai dạng PNG.
            dpi=150,  # Render ảnh ở 150 DPI.
            ink_threshold=175,  # Xem vùng đủ tối là nét mực.
        )  # Kết thúc lời gọi hàm.
    except (OSError, ValueError, RuntimeError) as error:  # Báo lỗi đọc, xử lý hoặc ghi tệp.
        raise SystemExit(f"Lỗi: {error}") from None  # Kết thúc bằng thông báo ngắn cho PowerShell.
    print(f"Đã dò {result['line_count']} dòng trên {len(result['pages'])} trang.")  # In số vị trí dò được.
    print("Các mốc thụt lề (px):", result["indent_levels_map"])  # In mốc đã gom theo pixel.
    print(f"Ảnh từng trang: {images_output}")  # In thư mục ảnh gốc và ảnh đánh dấu.
    print(f"PDF đánh dấu: {pdf_output}")  # In đường dẫn bản PDF kiểm tra.
    print(f"JSON cây thụt lề: {json_output}")  # In đường dẫn dữ liệu tọa độ.
