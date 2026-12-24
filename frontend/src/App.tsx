import { useEffect, useState } from "react";
import {
  Badge,
  Button,
  Card,
  Col,
  Form,
  Image,
  Input,
  Layout,
  Modal,
  Row,
  Select,
  Space,
  Table,
  Tabs,
  Tag,
  Typography,
  message,
  notification,
} from "antd";
import { api, BehaviorEvent, Room, StudySession, UserInfo } from "./api";
import ConfigPanel from "./ConfigPanel";

const { Header, Content } = Layout;
const { Title, Text } = Typography;

const BEHAVIOR_TAG: Record<string, { color: string; label: string }> = {
  sleeping: { color: "red", label: "NGỦ GẬT" },
  looking_away: { color: "gold", label: "QUAY NGANG" },
  talking: { color: "orange", label: "NÓI CHUYỆN" },
};

export default function App() {
  const [user, setUser] = useState<UserInfo | null>(() => {
    const raw = localStorage.getItem("cm_user");
    return raw ? JSON.parse(raw) : null;
  });

  if (!user) {
    return (
      <LoginPage
        onSuccess={(u) => {
          localStorage.setItem("cm_user", JSON.stringify(u));
          setUser(u);
        }}
      />
    );
  }

  return (
    <Dashboard
      user={user}
      onLogout={() => {
        localStorage.removeItem("cm_user");
        setUser(null);
      }}
    />
  );
}

function LoginPage({ onSuccess }: { onSuccess: (u: UserInfo) => void }) {
  const [loading, setLoading] = useState(false);

  const onFinish = async (vals: { username: string; password: string }) => {
    setLoading(true);
    try {
      const u = await api.login(vals.username, vals.password);
      onSuccess(u);
    } catch (e: unknown) {
      message.error(e instanceof Error ? e.message : "Đăng nhập thất bại");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ minHeight: "100vh", display: "grid", placeItems: "center", padding: 16 }}>
      <Card style={{ width: 380 }} title="Classroom Monitor — Đăng nhập">
        <Form layout="vertical" onFinish={onFinish} initialValues={{ username: "teacher", password: "" }}>
          <Form.Item name="username" label="Tên đăng nhập" rules={[{ required: true }]}>
            <Input placeholder="teacher hoặc admin" />
          </Form.Item>
          <Form.Item name="password" label="Mật khẩu" rules={[{ required: true }]}>
            <Input.Password placeholder="teacher123" />
          </Form.Item>
          <Button type="primary" htmlType="submit" block loading={loading}>
            Đăng nhập
          </Button>
        </Form>
        <Text type="secondary" style={{ display: "block", marginTop: 12, fontSize: 12 }}>
          Tài khoản mẫu: teacher / teacher123
        </Text>
      </Card>
    </div>
  );
}

function Dashboard({ user, onLogout }: { user: UserInfo; onLogout: () => void }) {
  const [rooms, setRooms] = useState<Room[]>([]);
  const [sessions, setSessions] = useState<StudySession[]>([]);
  const [sessionId, setSessionId] = useState<number | undefined>();
  const [events, setEvents] = useState<BehaviorEvent[]>([]);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [streamError, setStreamError] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);
  const [newModal, setNewModal] = useState(false);
  const [form] = Form.useForm();

  const loadBase = async () => {
    try {
      const [r, s] = await Promise.all([
        api.getRooms(user.access_token),
        api.getSessions(user.access_token),
      ]);
      setRooms(r);
      setSessions(s);
      if (!sessionId && s.length > 0) setSessionId(s[0].id);
    } catch {
      onLogout();
    }
  };

  useEffect(() => {
    loadBase();
  }, []);

  // Tải danh sách ban đầu + nhận cảnh báo real-time qua WebSocket
  useEffect(() => {
    api.getEvents(sessionId).then(setEvents).catch(() => {});

    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${window.location.host}/ws/events`);
    ws.onopen = () => setWsConnected(true);
    ws.onclose = () => setWsConnected(false);
    ws.onmessage = (e) => {
      const ev: BehaviorEvent = JSON.parse(e.data);
      if (sessionId && ev.session_id !== sessionId) return;
      setEvents((prev) => [ev, ...prev].slice(0, 100));
      if (ev.event_type === "start") {
        const info = BEHAVIOR_TAG[ev.behavior] || { label: ev.behavior };
        notification.warning({
          message: `Cảnh báo: ${info.label}`,
          description: `Sinh viên #${ev.track_id} lúc ${new Date(ev.created_at).toLocaleTimeString("vi-VN")}`,
          duration: 3,
        });
      }
    };
    return () => ws.close();
  }, [sessionId]);

  const handleCreateSession = async (vals: { room_id: number; subject: string }) => {
    const created = await api.createSession(user.access_token, vals.room_id, vals.subject, user.full_name);
    message.success(`Đã tạo buổi học #${created.id}`);
    setNewModal(false);
    form.resetFields();
    setSessionId(created.id);
    loadBase();
  };

  const columns = [
    {
      title: "Thời gian",
      dataIndex: "created_at",
      width: 90,
      render: (v: string) => new Date(v).toLocaleTimeString("vi-VN"),
    },
    {
      title: "ID",
      dataIndex: "track_id",
      width: 55,
      render: (id: number) => `#${id}`,
    },
    {
      title: "Hành vi",
      dataIndex: "behavior",
      render: (b: string, row: BehaviorEvent) => {
        const info = BEHAVIOR_TAG[b] || { color: "default", label: b };
        return (
          <Space size={4}>
            <Tag color={info.color}>{info.label}</Tag>
            <Text type="secondary" style={{ fontSize: 12 }}>
              {row.event_type === "end" && row.duration ? `(${row.duration.toFixed(1)}s)` : "bắt đầu"}
            </Text>
          </Space>
        );
      },
    },
    {
      title: "Ảnh",
      dataIndex: "snapshot_path",
      width: 75,
      render: (url: string | null) =>
        url ? (
          <Button size="small" onClick={() => setPreviewUrl(url)}>
            Xem
          </Button>
        ) : (
          "—"
        ),
    },
  ];

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Header
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          background: "#001529",
          padding: "0 24px",
        }}
      >
        <Title level={4} style={{ color: "#fff", margin: 0 }}>
          Classroom Monitor — Giám sát lớp học AI
        </Title>
        <Space>
          <Text style={{ color: "#d9d9d9" }}>{user.full_name}</Text>
          <Button size="small" onClick={onLogout}>
            Đăng xuất
          </Button>
        </Space>
      </Header>

      <Content style={{ padding: 20 }}>
        <Card size="small" style={{ marginBottom: 16 }}>
          <Space wrap>
            <Text strong>Buổi học:</Text>
            <Select
              style={{ width: 280 }}
              placeholder="Tất cả sự kiện (hoặc chọn buổi học)"
              allowClear
              value={sessionId}
              onChange={(v) => setSessionId(v)}
              options={sessions.map((s) => ({
                value: s.id,
                label: `#${s.id} · ${s.subject} (${s.status === "active" ? "Đang học" : "Đã kết thúc"})`,
              }))}
            />
            <Button type="primary" onClick={() => setNewModal(true)}>
              + Tạo buổi học mới
            </Button>
            {sessionId && (
              <Button
                onClick={async () => {
                  await api.endSession(user.access_token, sessionId);
                  message.success("Đã kết thúc buổi học");
                  loadBase();
                }}
              >
                Kết thúc buổi học
              </Button>
            )}
          </Space>
        </Card>

        <Tabs
          items={[
            {
              key: "live",
              label: "Giám sát trực tiếp",
              children: (
                <Row gutter={16}>
                  <Col xs={24} lg={14}>
                    <Card title="Live View — Camera lớp học">
                      {streamError ? (
                        <div style={{ padding: 48, textAlign: "center", background: "#111", color: "#ccc" }}>
                          Chưa có luồng video. Hãy chạy <code>ai-worker/src/run_worker.py</code> rồi tải lại trang.
                        </div>
                      ) : (
                        <img
                          src="/api/stream"
                          alt="Live Stream"
                          style={{ width: "100%", borderRadius: 6, background: "#000" }}
                          onError={() => setStreamError(true)}
                        />
                      )}
                    </Card>
                  </Col>

                  <Col xs={24} lg={10}>
                    <Card
                      title={`Nhật ký cảnh báo (${events.length})`}
                      extra={
                        <Badge
                          status={wsConnected ? "success" : "error"}
                          text={wsConnected ? "Real-time" : "Mất kết nối"}
                        />
                      }
                    >
                      <Table
                        size="small"
                        rowKey="id"
                        dataSource={events}
                        columns={columns}
                        pagination={{ pageSize: 8 }}
                      />
                    </Card>
                  </Col>
                </Row>
              ),
            },
            {
              key: "config",
              label: "Cấu hình ngưỡng & Vùng ROI",
              children: <ConfigPanel token={user.access_token} rooms={rooms} />,
            },
          ]}
        />
      </Content>

      <Modal
        open={newModal}
        title="Tạo buổi học mới"
        onCancel={() => setNewModal(false)}
        onOk={() => form.submit()}
      >
        <Form form={form} layout="vertical" onFinish={handleCreateSession}>
          <Form.Item name="room_id" label="Phòng học" rules={[{ required: true }]} initialValue={rooms[0]?.id}>
            <Select options={rooms.map((r) => ({ value: r.id, label: r.name }))} />
          </Form.Item>
          <Form.Item name="subject" label="Môn học" rules={[{ required: true }]}>
            <Input placeholder="Ví dụ: Công nghệ phần mềm" />
          </Form.Item>
        </Form>
      </Modal>

      <Modal open={!!previewUrl} footer={null} title="Ảnh minh chứng (đã làm mờ mặt)" onCancel={() => setPreviewUrl(null)}>
        {previewUrl && <Image src={previewUrl} width="100%" />}
      </Modal>
    </Layout>
  );
}
