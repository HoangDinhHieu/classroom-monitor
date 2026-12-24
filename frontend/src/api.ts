export interface UserInfo {
  access_token: string;
  role: string;
  full_name: string;
}

export interface Room {
  id: number;
  name: string;
  camera_source: string;
}

export interface StudySession {
  id: number;
  room_id: number;
  subject: string;
  teacher_name: string;
  started_at: string;
  ended_at: string | null;
  status: string;
}

export interface BehaviorEvent {
  id: number;
  session_id: number;
  track_id: number;
  behavior: "sleeping" | "looking_away" | "talking" | string;
  event_type: "start" | "end" | string;
  video_t: number;
  duration: number | null;
  snapshot_path: string | null;
  created_at: string;
}

async function request<T>(url: string, options: RequestInit = {}, token?: string): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(url, { ...options, headers });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Lỗi HTTP ${res.status}`);
  }
  return res.json();
}

export const api = {
  login: (username: string, password: string) =>
    request<UserInfo>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  getRooms: (token: string) => request<Room[]>("/api/rooms", {}, token),
  getSessions: (token: string) => request<StudySession[]>("/api/sessions", {}, token),
  createSession: (token: string, room_id: number, subject: string, teacher_name: string) =>
    request<StudySession>(
      "/api/sessions",
      { method: "POST", body: JSON.stringify({ room_id, subject, teacher_name }) },
      token
    ),
  endSession: (token: string, id: number) =>
    request<StudySession>(`/api/sessions/${id}/end`, { method: "POST" }, token),
  getEvents: (sessionId?: number) =>
    request<BehaviorEvent[]>(
      sessionId ? `/api/events?session_id=${sessionId}&limit=50` : "/api/events?limit=50"
    ),
  getSettings: () => request<Record<string, number>>("/api/settings"),
  updateSettings: (token: string, data: Record<string, number>) =>
    request<Record<string, number>>(
      "/api/settings",
      { method: "PUT", body: JSON.stringify(data) },
      token
    ),
  getRoomRoi: (roomId: number) =>
    request<{ room_id: number; points: number[][] }>(`/api/rooms/${roomId}/roi`),
  updateRoomRoi: (token: string, roomId: number, points: number[][]) =>
    request<{ room_id: number; points: number[][] }>(
      `/api/rooms/${room_id_param(roomId)}/roi`,
      { method: "PUT", body: JSON.stringify({ points }) },
      token
    ),
};

function room_id_param(id: number) {
  return id;
}
