import { useState } from "react";
import { Check, Clock, PackageCheck, Radio, RefreshCw, X, XCircle } from "lucide-react";
import { ORDER_STEPS } from "../../services/constants";

const CANCELLABLE = new Set(["PLACED", "ACCEPTED", "PREPARING"]);

const STEP_META = {
  PLACED: { label: "Order Placed" },
  ACCEPTED: { label: "Accepted" },
  PREPARING: { label: "Preparing" },
  OUT_FOR_DELIVERY: { label: "Out for Delivery" },
  DELIVERED: { label: "Delivered" },
};

function formatTime(iso) {
  if (!iso) return null;
  try {
    return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  } catch {
    return null;
  }
}

export default function OrderTracker({
  orders = [],
  activeOrder,
  onSelectOrder,
  onRefresh,
  onCancel,
  isRefreshing = false,
  isLive = false,
  lastUpdatedAt = null,
  error,
}) {
  const [cancelling, setCancelling] = useState(false);

  const isCancelled = activeOrder?.status === "CANCELLED";
  const isDelivered = activeOrder?.status === "DELIVERED";
  const currentStepIdx = activeOrder ? ORDER_STEPS.indexOf(activeOrder.status) : -1;
  const currentMeta = activeOrder ? STEP_META[activeOrder.status] : null;
  const updatedTime = formatTime(activeOrder?.status_updated_at || lastUpdatedAt);
  const cancelledTime = formatTime(activeOrder?.cancelled_at || activeOrder?.status_updated_at);

  const handleCancel = async () => {
    if (!activeOrder || !onCancel || cancelling) return;
    setCancelling(true);
    try {
      await onCancel(activeOrder.id);
    } finally {
      setCancelling(false);
    }
  };

  return (
    <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-xs">
      <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
        <div className="flex items-center gap-2">
          <PackageCheck className="h-4 w-4 text-orange-500" />
          <h2 className="text-sm font-bold text-slate-900 dark:text-slate-100">Order Tracking</h2>
          {activeOrder && isLive && (
            <span className="inline-flex items-center gap-1 rounded-full bg-orange-50 dark:bg-orange-950/60 px-1.5 py-0.5 text-[10px] font-medium text-orange-600 dark:text-orange-300">
              <Radio className="h-2.5 w-2.5 animate-pulse" />
              Live
            </span>
          )}
        </div>
        {activeOrder && (
          <button
            type="button"
            disabled={isRefreshing}
            onClick={() => onRefresh(activeOrder.id)}
            className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-50 transition cursor-pointer"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isRefreshing ? "animate-spin text-orange-500" : ""}`} />
            Refresh
          </button>
        )}
      </div>

      {error && (
        <div className="mt-3 rounded-lg border border-rose-200 dark:border-rose-800/70 bg-rose-50 dark:bg-rose-950/60 px-3 py-2 text-xs text-rose-700 dark:text-rose-300">
          {error}
        </div>
      )}

      {!activeOrder ? (
        <p className="py-6 text-center text-xs text-slate-500 dark:text-slate-400">
          No orders yet. Confirm a cart preview to track delivery live.
        </p>
      ) : (
        <div className="mt-3 space-y-3">
          {orders.length > 1 && (
            <select
              aria-label="Select order to track"
              value={activeOrder.id}
              onChange={(e) => {
                const chosen = orders.find((o) => o.id === e.target.value);
                if (chosen) onSelectOrder(chosen);
              }}
              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-1.5 text-xs text-slate-700 dark:text-slate-200 focus:border-orange-500 focus:outline-none"
            >
              {orders.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.id} — {o.restaurant_name || o.restaurant_id} — {o.status.replaceAll("_", " ")} (₹{o.total_amount})
                </option>
              ))}
            </select>
          )}

          {/* Order ID, Restaurant, Current Status & Estimated Delivery */}
          <div className="flex items-start justify-between gap-3 text-xs">
            <div className="min-w-0">
              <p className="font-bold text-slate-900 dark:text-slate-100">{activeOrder.id}</p>
              <p className="truncate text-slate-500 dark:text-slate-400">
                {activeOrder.restaurant_name || activeOrder.restaurant_id}
              </p>
            </div>
            <div className="shrink-0 text-right">
              <p
                className={`font-semibold ${
                  isCancelled
                    ? "text-rose-600 dark:text-rose-400"
                    : isDelivered
                    ? "text-emerald-600 dark:text-emerald-400"
                    : "text-orange-600 dark:text-orange-400"
                }`}
              >
                {isCancelled ? "Cancelled" : currentMeta?.label || activeOrder.status}
              </p>
              <p className="mt-0.5 inline-flex items-center justify-end gap-1 text-[11px] text-slate-500 dark:text-slate-400">
                <Clock className="h-3 w-3 text-orange-500" />
                {isCancelled
                  ? cancelledTime || "Cancelled"
                  : isDelivered
                  ? updatedTime || "Delivered"
                  : `~${activeOrder.estimated_eta_minutes} min`}
              </p>
            </div>
          </div>

          {/* Minimal Vertical Visual Order Lifecycle Timeline */}
          {isCancelled ? (
            <div className="rounded-xl border border-rose-200/70 dark:border-rose-900/50 bg-rose-50/50 dark:bg-rose-950/25 px-3 py-2.5">
              <div className="relative flex items-center gap-2.5 pb-2.5">
                <span className="absolute top-3.5 left-[6.5px] h-[calc(100%-10px)] w-px bg-rose-300 dark:bg-rose-800" />
                <span className="relative z-10 flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-full border border-emerald-500/70 bg-emerald-500/15 text-emerald-500">
                  <Check className="h-2.5 w-2.5 stroke-[2.5]" />
                </span>
                <span className="text-xs text-slate-700 dark:text-slate-300">Order Placed</span>
              </div>
              <div className="relative flex items-center gap-2.5">
                <span className="relative z-10 flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-full border border-rose-500/80 bg-rose-500/20 text-rose-500">
                  <X className="h-2.5 w-2.5 stroke-[2.5]" />
                </span>
                <span className="text-xs font-medium text-rose-700 dark:text-rose-300">
                  Cancelled
                </span>
                {cancelledTime && (
                  <span className="ml-auto text-[11px] text-rose-500/80 dark:text-rose-400/80">
                    {cancelledTime}
                  </span>
                )}
              </div>
            </div>
          ) : (
            <div className="rounded-xl border border-slate-100 dark:border-slate-800/90 bg-slate-50/60 dark:bg-slate-800/35 px-3 py-2.5">
              {ORDER_STEPS.map((step, idx) => {
                const isDone = isDelivered || idx < currentStepIdx;
                const isCurrent = !isDelivered && idx === currentStepIdx;
                const isLast = idx === ORDER_STEPS.length - 1;

                return (
                  <div key={step} className="relative flex items-center gap-2.5 pb-2.5 last:pb-0">
                    {!isLast && (
                      <span
                        className={`absolute top-3.5 left-[6.5px] h-[calc(100%-10px)] w-px transition-colors ${
                          isDone ? "bg-emerald-500/70" : "bg-slate-200 dark:bg-slate-700"
                        }`}
                      />
                    )}

                    <span
                      className={`relative z-10 flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-full transition ${
                        isDone
                          ? "border border-emerald-500/80 bg-emerald-500/15 text-emerald-500"
                          : isCurrent
                          ? "border border-orange-500 bg-orange-500/20 ring-2 ring-orange-500/20"
                          : "border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900"
                      }`}
                    >
                      {isDone ? (
                        <Check className="h-2.5 w-2.5 stroke-[2.5]" />
                      ) : isCurrent ? (
                        <span className="h-1.5 w-1.5 rounded-full bg-orange-500 animate-pulse" />
                      ) : null}
                    </span>

                    <span
                      className={`text-xs ${
                        isCurrent
                          ? "font-semibold text-orange-600 dark:text-orange-400"
                          : isDone
                          ? "text-slate-700 dark:text-slate-200"
                          : "text-slate-400 dark:text-slate-500"
                      }`}
                    >
                      {STEP_META[step]?.label || step.replaceAll("_", " ")}
                    </span>

                    {isDelivered && isLast && updatedTime && (
                      <span className="ml-auto text-[11px] text-emerald-600 dark:text-emerald-400">
                        {updatedTime}
                      </span>
                    )}
                    {isCurrent && updatedTime && (
                      <span className="ml-auto text-[11px] text-slate-400 dark:text-slate-500">
                        {updatedTime}
                      </span>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          <div className="flex items-center justify-between rounded-lg bg-slate-50 dark:bg-slate-800/70 px-3 py-2 text-xs text-slate-600 dark:text-slate-400">
            <span>
              {activeOrder.items?.length || 0} item{(activeOrder.items?.length || 0) === 1 ? "" : "s"}
            </span>
            <span className="font-semibold text-slate-800 dark:text-slate-100">
              Total ₹{activeOrder.total_amount}
            </span>
          </div>

          {CANCELLABLE.has(activeOrder.status) && (
            <button
              type="button"
              disabled={cancelling}
              onClick={handleCancel}
              className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl border border-rose-200 dark:border-rose-800/70 bg-rose-50 dark:bg-rose-950/60 py-1.5 text-xs font-semibold text-rose-700 dark:text-rose-300 hover:bg-rose-100 dark:hover:bg-rose-900/60 disabled:opacity-50 transition cursor-pointer"
            >
              <XCircle className="h-3.5 w-3.5" />
              {cancelling ? "Cancelling..." : "Cancel Order"}
            </button>
          )}
        </div>
      )}
    </section>
  );
}
