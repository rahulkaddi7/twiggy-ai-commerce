import { useCallback, useEffect, useRef, useState } from "react";
import { orderApi, streamSSE } from "../services/api";

const TERMINAL_STATUSES = new Set(["DELIVERED", "CANCELLED"]);

export function useOrderTracking(token) {
  const [orders, setOrders] = useState([]);
  const [activeOrder, setActiveOrder] = useState(null);
  const [loading, setLoading] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [isLive, setIsLive] = useState(false);
  const [lastUpdatedAt, setLastUpdatedAt] = useState(null);
  const [error, setError] = useState("");
  const streamAbortRef = useRef(null);

  const upsertOrder = useCallback((order) => {
    if (!order?.id) return;
    setActiveOrder(order);
    setOrders((prev) => {
      const exists = prev.some((o) => o.id === order.id);
      if (exists) return prev.map((o) => (o.id === order.id ? order : o));
      return [order, ...prev];
    });
    setLastUpdatedAt(order.status_updated_at || new Date().toISOString());
  }, []);

  const refreshOrders = useCallback(async () => {
    if (!token) {
      setOrders([]);
      setActiveOrder(null);
      setIsLive(false);
      setLastUpdatedAt(null);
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
      setLastUpdatedAt(new Date().toISOString());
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

  const refreshSingleOrder = useCallback(
    async (orderId) => {
      if (!token || !orderId) return null;
      setIsRefreshing(true);
      setError("");
      try {
        const fresh = await orderApi.get(token, orderId);
        upsertOrder(fresh);
        return fresh;
      } catch (err) {
        setError(err.message || "Could not refresh order");
        return null;
      } finally {
        setIsRefreshing(false);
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
      setIsLive(false);
      return undefined;
    }

    const controller = new AbortController();
    streamAbortRef.current = controller;
    let pollTimer = null;
    let disposed = false;

    setIsLive(true);

    const startPollingFallback = () => {
      if (disposed || pollTimer) return;
      pollTimer = setInterval(async () => {
        if (disposed) return;
        try {
          const fresh = await orderApi.get(token, activeOrder.id);
          if (!disposed && fresh?.id) {
            upsertOrder(fresh);
            if (TERMINAL_STATUSES.has(fresh.status)) {
              setIsLive(false);
              clearInterval(pollTimer);
              pollTimer = null;
            }
          }
        } catch {
          // Keep retry active; manual refresh remains available
        }
      }, 6000);
    };

    streamSSE(`/api/orders/${activeOrder.id}/stream`, {
      token,
      signal: controller.signal,
      onEvent: ({ event, data }) => {
        if (event === "status" && data?.id) {
          upsertOrder(data);
          if (TERMINAL_STATUSES.has(data.status)) {
            setIsLive(false);
          }
        }
      },
    })
      .then(() => {
        if (!disposed && !controller.signal.aborted) {
          startPollingFallback();
        }
      })
      .catch((err) => {
        if (!disposed && err?.name !== "AbortError") {
          startPollingFallback();
        }
      });

    return () => {
      disposed = true;
      setIsLive(false);
      controller.abort();
      if (pollTimer) clearInterval(pollTimer);
    };
  }, [token, activeOrder?.id, activeOrder?.status, upsertOrder]);

  return {
    orders,
    activeOrder,
    setActiveOrder,
    upsertOrder,
    loading,
    isRefreshing,
    isLive,
    lastUpdatedAt,
    error,
    refreshOrders,
    refreshSingleOrder,
    cancelOrder,
  };
}
