import { useCallback, useEffect, useRef, useState } from "react";
import { streamSSE } from "../services/api";
import { TOOL_LABELS } from "../services/constants";

function makeSessionId() {
  return `web-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
}

export function useChatStream({ token, userId, onCartUpdate, onOrderUpdate }) {
  const storageKey = userId ? `twiggy_chat_${userId}` : null;

  const [sessionId, setSessionId] = useState(() => makeSessionId());
  const [messages, setMessages] = useState([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [error, setError] = useState("");
  const [activePreview, setActivePreview] = useState(null);
  const abortRef = useRef(null);

  useEffect(() => {
    if (!storageKey) {
      setMessages([]);
      setActivePreview(null);
      return;
    }
    try {
      const saved = localStorage.getItem(storageKey);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed.messages)) setMessages(parsed.messages);
        if (parsed.sessionId) setSessionId(parsed.sessionId);
      } else {
        setMessages([]);
      }
    } catch {
      setMessages([]);
    }
  }, [storageKey]);

  useEffect(() => {
    if (!storageKey) return;
    try {
      localStorage.setItem(storageKey, JSON.stringify({ sessionId, messages }));
    } catch {
      // Ignore quota errors
    }
  }, [storageKey, sessionId, messages]);

  const stopStreaming = useCallback(() => {
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }
  }, []);

  const resetChat = useCallback(() => {
    stopStreaming();
    const nextId = makeSessionId();
    setSessionId(nextId);
    setMessages([]);
    setActivePreview(null);
    setError("");
  }, [stopStreaming]);

  const sendMessage = useCallback(
    async (rawText) => {
      const text = rawText.trim();
      if (!text || !token || isStreaming) return;

      setError("");
      const userMsg = {
        id: `u_${Date.now()}`,
        role: "user",
        content: text,
        status: "complete",
      };
      const assistantId = `a_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
      const assistantMsg = {
        id: assistantId,
        role: "assistant",
        content: "",
        status: "streaming",
        tools: [],
        constraints: null,
        preview: null,
        order: null,
      };

      setMessages((prev) => [...prev, userMsg, assistantMsg]);
      setIsStreaming(true);

      const controller = new AbortController();
      abortRef.current = controller;

      const patchAssistant = (updater) => {
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantId ? updater(m) : m))
        );
      };

      try {
        await streamSSE("/api/chat/stream", {
          method: "POST",
          token,
          body: { message: text, session_id: sessionId },
          signal: controller.signal,
          onEvent: ({ event, data }) => {
            if (event === "constraints") {
              patchAssistant((m) => ({ ...m, constraints: data }));
            } else if (event === "tool_start") {
              const toolEntry = {
                id: `t_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
                tool: data.tool,
                label: TOOL_LABELS[data.tool] || data.tool,
                args: data.args || {},
                status: "running",
                duration_ms: null,
                result: null,
              };
              patchAssistant((m) => ({ ...m, tools: [...(m.tools || []), toolEntry] }));
            } else if (event === "tool_end") {
              patchAssistant((m) => {
                const updatedTools = [...(m.tools || [])];
                const idx = updatedTools.findIndex(
                  (t) => t.tool === data.tool && t.status === "running"
                );
                const finished = {
                  id: idx >= 0 ? updatedTools[idx].id : `t_${Date.now()}`,
                  tool: data.tool,
                  label: TOOL_LABELS[data.tool] || data.tool,
                  args: data.args || (idx >= 0 ? updatedTools[idx].args : {}),
                  status: data.is_error ? "error" : "ok",
                  duration_ms: data.duration_ms ?? null,
                  result: data.result ?? null,
                };
                if (idx >= 0) {
                  updatedTools[idx] = finished;
                } else {
                  updatedTools.push(finished);
                }

                let nextPreview = m.preview;
                let nextOrder = m.order;
                if (data.tool === "preview_order" && !data.is_error && data.result) {
                  nextPreview = data.result;
                  setActivePreview(data.result);
                } else if (
                  ["place_order", "track_order", "cancel_order"].includes(data.tool) &&
                  !data.is_error &&
                  data.result
                ) {
                  nextOrder = data.result;
                  onOrderUpdate?.(data.result);
                  if (data.tool === "place_order" || data.tool === "cancel_order") {
                    setActivePreview(null);
                  }
                }

                return {
                  ...m,
                  tools: updatedTools,
                  preview: nextPreview,
                  order: nextOrder,
                };
              });
            } else if (event === "cart") {
              onCartUpdate?.(data);
            } else if (event === "token") {
              const piece = data?.content || "";
              if (piece) {
                patchAssistant((m) => ({ ...m, content: `${m.content}${piece}` }));
              }
            } else if (event === "done") {
              if (data?.last_cart !== undefined) {
                onCartUpdate?.(data.last_cart);
              }
              patchAssistant((m) => ({
                ...m,
                content: m.content || data?.reply || "",
                status: "complete",
              }));
            } else if (event === "error") {
              const errMsg = data?.detail || "Genie encountered an error.";
              setError(errMsg);
              patchAssistant((m) => ({
                ...m,
                content: m.content || `Sorry — ${errMsg}`,
                status: "error",
              }));
            }
          },
        });

        patchAssistant((m) => (m.status === "streaming" ? { ...m, status: "complete" } : m));
      } catch (err) {
        if (err?.name === "AbortError") {
          patchAssistant((m) => ({
            ...m,
            content: m.content || "Stopped generating.",
            status: "aborted",
          }));
        } else {
          const errMsg = err?.message || "Connection interrupted while streaming response.";
          setError(errMsg);
          patchAssistant((m) => ({
            ...m,
            content: m.content
              ? `${m.content}\n\n[Connection interrupted: ${errMsg}]`
              : `Connection interrupted: ${errMsg}`,
            status: "error",
          }));
        }
      } finally {
        abortRef.current = null;
        setIsStreaming(false);
      }
    },
    [token, isStreaming, sessionId, onCartUpdate, onOrderUpdate]
  );

  return {
    messages,
    isStreaming,
    error,
    setError,
    sessionId,
    activePreview,
    setActivePreview,
    sendMessage,
    stopStreaming,
    resetChat,
  };
}
