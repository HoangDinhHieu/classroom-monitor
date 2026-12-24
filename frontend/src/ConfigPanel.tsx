import { useEffect, useRef, useState } from "react";
import { Button, Card, Col, Form, InputNumber, Row, Select, Space, Typography, message } from "antd";
import { api, Room } from "./api";

const { Text } = Typography;

export default function ConfigPanel({ token, rooms }: { token: string; rooms: Room[] }) {
  const [form] = Form.useForm();
  const [roomId, setRoomId] = useState<number>(rooms[0]?.id ?? 1);
  const [points, setPoints] = useState<number[][]>([]);
  const [snapVer, setSnapVer] = useState(0);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const imgRef = useRef<HTMLImageElement | null>(null);

  useEffect(() => {
    api.getSettings().then((s) => form.setFieldsValue(s)).catch(() => {});
  }, [form]);

  useEffect(() => {
    if (!roomId) return;
    api.getRoomRoi(roomId).then((r) => setPoints(r.points || [])).catch(() => {});
  }, [roomId]);

  // Vẽ lại đa giác ROI lên canvas mỗi khi danh sách điểm hoặc ảnh nền thay đổi
  const redraw = () => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (imgRef.current && imgRef.current.complete && imgRef.current.naturalWidth > 0) {
      ctx.drawImage(imgRef.current, 0, 0, canvas.width, canvas.height);
    } else {
      ctx.fillStyle = "#1f1f1f";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.fillStyle = "#aaa";
      ctx.font = "14px sans-serif";
      ctx.fillText("Chưa có ảnh camera (vẫn có thể chấm điểm ROI mẫu)", 20, 40);
    }

    if (points.length === 0) return;
    ctx.strokeStyle = "#00e5ff";
    ctx.lineWidth = 2;
    ctx.fillStyle = "rgba(0, 229, 255, 0.2)";
    ctx.beginPath();
    points.forEach(([nx, ny], idx) => {
      const x = nx * canvas.width;
      const y = ny * canvas.height;
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    if (points.length >= 3) {
      ctx.closePath();
      ctx.fill();
    }
    ctx.stroke();

    ctx.fillStyle = "#ff4d4f";
    points.forEach(([nx, ny]) => {
      ctx.beginPath();
      ctx.arc(nx * canvas.width, ny * canvas.height, 5, 0, Math.PI * 2);
      ctx.fill();
    });
  };

  useEffect(() => {
    redraw();
  }, [points, snapVer]);

  const handleCanvasClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const nx = (e.clientX - rect.left) / rect.width;
    const ny = (e.clientY - rect.top) / rect.height;
    setPoints((prev) => [...prev, [Number(nx.toFixed(4)), Number(ny.toFixed(4))]]);
  };

  const saveSettings = async (vals: Record<string, number>) => {
    await api.updateSettings(token, vals);
    message.success("Đã lưu ngưỡng cảnh báo (AI Worker sẽ áp dụng sau tối đa 5 giây)");
  };

  const saveRoi = async () => {
    await api.updateRoomRoi(token, roomId, points);
    message.success(points.length >= 3 ? "Đã lưu vùng giám sát ROI" : "Đã xóa ROI (giám sát toàn khung hình)");
  };

  return (
    <Row gutter={16}>
      <Col xs={24} lg={10}>
        <Card title="Cấu hình ngưỡng nhận diện">
          <Form form={form} layout="vertical" onFinish={saveSettings}>
            <Form.Item name="sleep_seconds" label="Thời gian báo Ngủ gật (giây)">
              <InputNumber min={1} max={60} step={0.5} style={{ width: "100%" }} />
            </Form.Item>
            <Form.Item name="away_seconds" label="Thời gian báo Quay ngang (giây)">
              <InputNumber min={1} max={60} step={0.5} style={{ width: "100%" }} />
            </Form.Item>
            <Form.Item name="talk_seconds" label="Thời gian báo Nói chuyện (giây)">
              <InputNumber min={1} max={60} step={0.5} style={{ width: "100%" }} />
            </Form.Item>
            <Form.Item name="ear_closed" label="Ngưỡng nhắm mắt (EAR)">
              <InputNumber min={0.05} max={0.35} step={0.01} style={{ width: "100%" }} />
            </Form.Item>
            <Form.Item name="yaw_away" label="Ngưỡng quay đầu ngang (độ)">
              <InputNumber min={10} max={70} step={1} style={{ width: "100%" }} />
            </Form.Item>
            <Form.Item name="pitch_head_down" label="Ngưỡng gục đầu (độ)">
              <InputNumber min={15} max={70} step={1} style={{ width: "100%" }} />
            </Form.Item>
            <Button type="primary" htmlType="submit" block>
              Lưu ngưỡng
            </Button>
          </Form>
        </Card>
      </Col>

      <Col xs={24} lg={14}>
        <Card
          title="Vẽ vùng giám sát (ROI)"
          extra={
            <Select
              style={{ width: 160 }}
              value={roomId}
              onChange={setRoomId}
              options={rooms.map((r) => ({ value: r.id, label: r.name }))}
            />
          }
        >
          <Text type="secondary" style={{ display: "block", marginBottom: 8 }}>
            Click chuột lên ảnh để chấm các đỉnh bao quanh khu vực bàn học (từ 3 điểm trở lên). Để trống nếu muốn giám sát toàn bộ khung hình.
          </Text>
          <img
            ref={imgRef}
            src={`/api/stream/snapshot?v=${snapVer}`}
            alt=""
            style={{ display: "none" }}
            onLoad={redraw}
            onError={redraw}
          />
          <canvas
            ref={canvasRef}
            width={640}
            height={480}
            onClick={handleCanvasClick}
            style={{ width: "100%", borderRadius: 6, cursor: "crosshair", border: "1px solid #d9d9d9" }}
          />
          <Space style={{ marginTop: 12 }}>
            <Button onClick={() => setSnapVer((v) => v + 1)}>Lấy lại ảnh camera</Button>
            <Button onClick={() => setPoints([])}>Xóa vẽ lại</Button>
            <Button type="primary" onClick={saveRoi}>
              Lưu vùng ROI ({points.length} điểm)
            </Button>
          </Space>
        </Card>
      </Col>
    </Row>
  );
}
