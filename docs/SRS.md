# SRS — Hệ thống giám sát hành vi & mức độ tập trung trong lớp học (AI)

**Phiên bản:** 0.1 · **Người thực hiện:** Hoàng Đình Hiếu · **Ngày:** 21/12/2026

---

## 1. Mục tiêu & phạm vi
- Phát hiện theo thời gian thực 3 hành vi của sinh viên từ camera lớp học: **ngủ gật**, **quay ngang/dọc (mất tập trung)**, **nói chuyện riêng**.
- Cảnh báo tức thời cho giảng viên trên web, tính **chỉ số tập trung (Attention Score)** theo phút và xuất báo cáo sau buổi học.
- Phạm vi phiên bản 1.0: 1 phòng học, 1 camera (webcam/RTSP/file video), tối đa ~20 người trong khung hình.
- Ngoài phạm vi: nhận diện danh tính khuôn mặt, điểm danh, lưu trữ video.

## 2. Tác nhân
| Tác nhân | Mô tả |
|---|---|
| Admin | Quản lý tài khoản, phòng học, camera, cấu hình hệ thống |
| Giảng viên | Xem trực tiếp, nhận cảnh báo, xem thống kê, xuất báo cáo buổi học của mình |
| AI Worker | Tiến trình phân tích video, gửi sự kiện về Backend |

## 3. Định nghĩa hành vi (ngưỡng ban đầu — sẽ tinh chỉnh ở Bước 3/8)

**Tín hiệu đo:**
- **EAR** (Eye Aspect Ratio): độ mở mắt, ~0.25–0.35 khi mở, < 0.2 khi nhắm.
- **Yaw** (quay trái/phải), **Pitch** (cúi/ngửa), **Roll** (nghiêng) của đầu — đơn vị độ.
- Khoảng cách và hướng giữa các **Tracking ID** liền kề.

| Mã | Hành vi | Điều kiện | Thời gian duy trì | Trường hợp KHÔNG tính (chống báo động giả) |
|---|---|---|---|---|
| `sleeping` | Ngủ gật | (EAR < 0.18 khi \|Yaw\| < 30°) **hoặc** Pitch > +40° (gục) và đầu gần như bất động (độ lệch chuẩn góc < 3° trong cửa sổ) **hoặc** mất khuôn mặt khi đầu gục xuống bàn | > 5 s | Cúi ghi chép: Pitch ≈ +27°, EAR ≈ 0.24 (mắt vẫn mở), đầu dao động nhẹ |
| `looking_away` | Quay ngang/dọc | \|Yaw\| > 30° **hoặc** Pitch < −20° (ngửa) | > 4 s | Quay nhanh nhặt đồ, liếc < 4 s |
| `talking` | Nói chuyện riêng | 2 người kề nhau, Yaw hướng vào nhau (> 25°), khoảng cách tâm đầu < 1,5 × bề rộng vai | > 6 s | Chỉ 1 người quay, người kia nhìn thẳng |
| `focused` | Tập trung | Không thuộc các trường hợp trên | — | — |

**Số liệu hiệu chỉnh thực tế (webcam laptop, 21/12/2026):**

| Tư thế | EAR | Yaw | Pitch | Roll |
|---|---|---|---|---|
| Nhìn thẳng, mắt mở | 0.30 | +2 | +4 | −1 |
| Nhắm mắt | 0.07 | +1 | +2 | +1 |
| Quay trái | 0.28 | +31 | −5 | −10 |
| Quay phải (~50°) | 0.62 ⚠️ | −52 | −18 | +28 |
| Cúi ghi chép | 0.24 | −1 | +27 | 0 |

Kết luận: **quay trái → Yaw dương, quay phải → Yaw âm; cúi xuống → Pitch dương**. EAR sai lệch mạnh khi \|Yaw\| lớn → chỉ dùng EAR khi \|Yaw\| < 30°.
Camera lớp học đặt cao nên Pitch "nhìn thẳng" của mỗi người sẽ lệch → Bước 3 dùng **baseline riêng từng người** (trung vị Yaw/Pitch/EAR trong ~10 s đầu) và so độ lệch với baseline.

**Máy trạng thái mỗi người:** `focused → suspect → violation → recovering → focused`
(chỉ sinh sự kiện cảnh báo khi chuyển sang `violation`).

## 4. Yêu cầu chức năng (Use case)
| ID | Chức năng | Tác nhân |
|---|---|---|
| UC01 | Đăng nhập / đăng xuất | Admin, Giảng viên |
| UC02 | Quản lý phòng học, camera, buổi học | Admin |
| UC03 | Bắt đầu / kết thúc buổi giám sát | Giảng viên |
| UC04 | Xem trực tiếp camera có khung & nhãn hành vi | Giảng viên |
| UC05 | Nhận cảnh báo real-time (Xanh / Vàng / Đỏ) | Giảng viên |
| UC06 | Cấu hình ngưỡng thời gian, ngưỡng góc | Admin, Giảng viên |
| UC07 | Vẽ vùng giám sát (ROI) | Admin, Giảng viên |
| UC08 | Xem thống kê Attention Score theo phút, tỷ lệ hành vi | Giảng viên |
| UC09 | Xem lịch sử buổi học, lọc sự kiện | Giảng viên |
| UC10 | Xuất báo cáo Excel/PDF | Giảng viên |

## 5. Yêu cầu phi chức năng
| Loại | Yêu cầu |
|---|---|
| Hiệu năng | ≥ 10 FPS trên CPU laptop (đo thực tế: 15 FPS với YOLOv8n-Pose, 640px) |
| Độ trễ | Cảnh báo hiển thị trên web < 2 s kể từ khi đủ điều kiện |
| Quyền riêng tư | Không lưu video; chỉ lưu metadata sự kiện + snapshot đã làm mờ khuôn mặt |
| Bảo mật | Đăng nhập JWT, phân quyền theo vai trò |
| Khả dụng | Chạy được bằng Docker Compose trên 1 máy |

## 6. Chỉ số đánh giá
- **Precision, Recall, F1** cho từng hành vi, so với nhãn thủ công (`data/labels/labels.csv`).
- **Tỷ lệ báo động giả** trước và sau khi áp dụng lọc theo thời gian.
- FPS và độ trễ cảnh báo trung bình.

## 7. Dữ liệu sự kiện (dự kiến)
```json
{
  "session_id": 1,
  "track_id": 3,
  "behavior": "sleeping",
  "start_ts": "2026-12-21T09:15:02",
  "end_ts": null,
  "duration_s": 5.4,
  "confidence": 0.82,
  "snapshot": "media/2026-12-21/evt_0001.jpg"
}
```
