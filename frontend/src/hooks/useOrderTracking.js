import { useCallback, useEffect, useRef, useState } from "react";
import { orderApi, streamSSE } from "../services/api";

const TERMINAL_STATUSES = new Set(["DELIVERED", "CANCELLED"]);

export function useOrderTracking(token) {
  const [orders, setOrders] = useState([]);
  const [activeOrder, setActiveOrder] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const streamAbortRef = useRef(null);

  const refreshOrders = useCallback(async () => {
    if (!token) {
      setOrders([]);
      setActiveOrder(null);
      return [];
    }
    setLoading(true);
    setError("");
    try {
      const res = await orderApi.list(token);
      const list = res?.items || [];
      setOrders(list);
      setActiveOrder((prev) => {
        if (prev) {
          const updated = list.find((o) => o.id === prev.id);
          if (updated) return updated;
        }
        return list[0] || null;
      });
      return list;
    } catch (err) {
      setError(err.message || "Failed to load orders");
      return [];
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    refreshOrders();
  }, [refreshOrders]);

  const upsertOrder = useCallback((order) => {
    if (!order?.id) return;
    setActiveOrder(order);
    setOrders((prev) => {
      const exists = prev.some((o) => o.id === order.id);
      if (exists) return prev.map((o) => (o.id === order.id ? order : o));
      return [order, ...prev];
    });
  }, []);

  const refreshSingleOrder = useCallback(
    async (orderId) => {
      if (!token || !orderId) return null;
      setError("");
      try {
        const fresh = await orderApi.get(token, orderId);
        upsertOrder(fresh);
        return fresh;
      } catch (err) {
        setError(err.message || "Could not refresh order");
        return null;
      }
    },
    [token, upsertOrder]
  );

  const cancelOrder = useCallback(
    async (orderId) => {
      if (!token || !orderId) return null;
      setError("");
      try {
        const cancelled = await orderApi.cancel(token, orderId);
        upsertOrder(cancelled);
        return cancelled;
      } catch (err) {
        setError(err.message || "Could not cancel order");
        throw err;
      }
    },
    [token, upsertOrder]
  );

  useEffect(() => {
    if (streamAbortRef.current) {
      streamAbortRef.current.abort();
      streamAbortRef.current = null;
    }
    if (!token || !activeOrder?.id || TERMINAL_STATUSES.has(activeOrder.status)) {
      return undefined;
    }

    const controller = new AbortController();
    streamAbortRef.current = controller;

    streamSSE(`/api/orders/${activeOrder.id}/stream`, {
      token,
      signal: controller.signal,
      onEvent: ({ event, data }) => {
        if (event === "status" && data?.id) {
          upsertOrder(data);
        }
      },
    }).catch((err) => {
      if (err?.name !== "AbortError") {
        // Silent fallback: manual refresh button remains available
      }
    });

    return () => {
      controller.abort();
    };
  }, [token, activeOrder?.id, activeOrder?.status, upsertOrder]);

  return {
    orders,
    activeOrder,
    setActiveOrder,
    upsertOrder,
    loading,
    error,
    refreshOrders,
    refreshSingleOrder,
    cancelOrder,
  };
}
