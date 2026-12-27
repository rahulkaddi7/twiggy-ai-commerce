const API_BASE = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(message, { status = 500, code = "API_ERROR", extra = null } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.extra = extra;
  }
}

export async function apiRequest(path, { method = "GET", body, token, signal } = {}) {
  const headers = {};
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
    signal,
  });

  const text = await res.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }

  if (!res.ok) {
    throw new ApiError(data?.detail || `Request failed (${res.status})`, {
      status: res.status,
      code: data?.code || "API_ERROR",
      extra: data?.extra || null,
    });
  }
  return data;
}

export async function streamSSE(path, { method = "GET", body, token, signal, onEvent }) {
  const headers = { Accept: "text/event-stream" };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
    signal,
  });

  if (!res.ok || !res.body) {
    const errText = await res.text().catch(() => "");
    let parsed = null;
    try {
      parsed = JSON.parse(errText);
    } catch {
      parsed = null;
    }
    throw new ApiError(parsed?.detail || `Stream failed (${res.status})`, {
      status: res.status,
      code: parsed?.code || "STREAM_ERROR",
    });
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  const dispatchBlock = (rawBlock) => {
    const lines = rawBlock.replace(/\r\n/g, "\n").split("\n");
    let eventName = "message";
    const dataLines = [];
    for (const line of lines) {
      if (!line || line.startsWith(":")) continue;
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trimStart());
      }
    }
    if (!dataLines.length) return;
    const rawData = dataLines.join("\n");
    let parsedData = rawData;
    try {
      parsedData = JSON.parse(rawData);
    } catch {
      parsedData = rawData;
    }
    onEvent?.({ event: eventName, data: parsedData });
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const normalized = buffer.replace(/\r\n/g, "\n");
    const parts = normalized.split("\n\n");
    buffer = parts.pop() ?? "";
    for (const block of parts) {
      if (block.trim()) dispatchBlock(block);
    }
  }

  if (buffer.trim()) {
    dispatchBlock(buffer);
  }
}

export const authApi = {
  signup: (payload) => apiRequest("/api/auth/signup", { method: "POST", body: payload }),
  login: (payload) => apiRequest("/api/auth/login", { method: "POST", body: payload }),
  getMe: (token) => apiRequest("/api/users/me", { token }),
  updateProfile: (token, payload) =>
    apiRequest("/api/users/me", { method: "PATCH", body: payload, token }),
};

export const cartApi = {
  getCart: (token) => apiRequest("/api/carts/me", { token }),
  updateItem: (token, dishId, quantity) =>
    apiRequest(`/api/carts/me/items/${dishId}`, {
      method: "PATCH",
      body: { quantity },
      token,
    }),
  removeItem: (token, dishId) =>
    apiRequest(`/api/carts/me/items/${dishId}`, { method: "DELETE", token }),
  clearCart: (token) => apiRequest("/api/carts/me", { method: "DELETE", token }),
};

export const orderApi = {
  preview: (token, payload = {}) =>
    apiRequest("/api/orders/preview", { method: "POST", body: payload, token }),
  place: (token, payload) =>
    apiRequest("/api/orders", { method: "POST", body: payload, token }),
  list: (token) => apiRequest("/api/orders", { token }),
  get: (token, orderId) => apiRequest(`/api/orders/${orderId}`, { token }),
  cancel: (token, orderId) =>
    apiRequest(`/api/orders/${orderId}/cancel`, { method: "POST", token }),
};

export const chatApi = {
  getMemory: (token) => apiRequest("/api/chat/memory", { token }),
};
