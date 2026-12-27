# Ôn thi 12

Trang luyện trắc nghiệm và đúng/sai cuối học kì I lớp 12: Tiếng Anh, Địa lí, Lịch sử, Sinh học, Kinh tế và Pháp luật (343 câu).

**Chạy tại:** https://nongductoan.github.io/onthi/

- Luyện tập xem đáp án ngay, hoặc thi thử có bấm giờ, chấm thang điểm 10
- Tự lưu câu sai để ôn lại, lưu bài đang làm dở (trên trình duyệt)
- HTML/CSS/JS thuần, không cần build; mở `index.html` là chạy

## Cập nhật câu hỏi

Sửa các file `.docx` ở thư mục gốc (đáp án đúng **in đậm**; hình của môn Sinh học được xuất ra `assets/sinh`) hoặc file PDF Kinh tế và Pháp luật (đáp án **tô vàng**, đúng/sai ghi Đ/S ở lề), sửa số câu trong `EXPECTED` nếu thay đổi, tăng số `?v=` trong `index.html` để trình duyệt tải bản mới, rồi chạy:

```
python -m pip install python-docx pymupdf
python tools/build_data.py
```

Các file `.docx`, `.pdf` không được đưa lên git.
