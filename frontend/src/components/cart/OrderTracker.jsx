import { PackageCheck, RefreshCw, XCircle } from "lucide-react";
import { ORDER_STEPS } from "../../services/constants";

const CANCELLABLE = new Set(["PLACED", "ACCEPTED", "PREPARING"]);

export default function OrderTracker({
  orders = [],
  activeOrder,
  onSelectOrder,
  onRefresh,
  onCancel,
  error,
}) {
  const isCancelled = activeOrder?.status === "CANCELLED";
  const currentStepIdx = activeOrder ? ORDER_STEPS.indexOf(activeOrder.status) : -1;

  return (
    <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-xs">
      <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
        <div className="flex items-center gap-2">
          <PackageCheck className="h-4 w-4 text-orange-500" />
          <h2 className="text-sm font-bold text-slate-900 dark:text-slate-100">Order Tracking</h2>
        </div>
        {activeOrder && (
          <button
            type="button"
            onClick={() => onRefresh(activeOrder.id)}
            className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" />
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
              value={activeOrder.id}
              onChange={(e) => {
                const chosen = orders.find((o) => o.id === e.target.value);
                if (chosen) onSelectOrder(chosen);
              }}
              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-1.5 text-xs text-slate-700 dark:text-slate-200"
            >
              {orders.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.id} — {o.status} (₹{o.total_amount})
                </option>
              ))}
            </select>
          )}

          <div className="flex items-center justify-between text-xs">
            <div>
              <p className="font-bold text-slate-900 dark:text-slate-100">{activeOrder.id}</p>
              <p className="text-slate-500 dark:text-slate-400">{activeOrder.restaurant_name || activeOrder.restaurant_id}</p>
            </div>
            <span
              className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                isCancelled
                  ? "bg-rose-100 dark:bg-rose-950/70 text-rose-700 dark:text-rose-300"
                  : activeOrder.status === "DELIVERED"
                  ? "bg-emerald-100 dark:bg-emerald-950/70 text-emerald-700 dark:text-emerald-300"
                  : "bg-orange-100 dark:bg-orange-950/70 text-orange-700 dark:text-orange-300"
              }`}
            >
              {activeOrder.status}
            </span>
          </div>

          {!isCancelled && (
            <div className="space-y-1.5">
              {ORDER_STEPS.map((step, idx) => {
                const done = idx <= currentStepIdx;
                return (
                  <div key={step} className="flex items-center gap-2 text-xs">
                    <span
                      className={`h-2.5 w-2.5 rounded-full ${
                        done ? "bg-emerald-500" : "bg-slate-200 dark:bg-slate-700"
                      }`}
                    />
                    <span className={done ? "font-medium text-slate-800 dark:text-slate-200" : "text-slate-400 dark:text-slate-500"}>
                      {step.replaceAll("_", " ")}
                    </span>
                  </div>
                );
              })}
            </div>
          )}

          <div className="rounded-lg bg-slate-50 dark:bg-slate-800/80 px-3 py-2 text-xs text-slate-600 dark:text-slate-400 space-y-1">
            <div className="flex justify-between">
              <span>Items ({activeOrder.items?.length || 0})</span>
              <span className="font-semibold text-slate-800 dark:text-slate-100">₹{activeOrder.total_amount}</span>
            </div>
            <div className="flex justify-between">
              <span>ETA</span>
              <span>{activeOrder.estimated_eta_minutes} min</span>
            </div>
          </div>

          {CANCELLABLE.has(activeOrder.status) && (
            <button
              type="button"
              onClick={() => onCancel(activeOrder.id)}
              className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl border border-rose-200 dark:border-rose-800/70 bg-rose-50 dark:bg-rose-950/60 py-1.5 text-xs font-semibold text-rose-700 dark:text-rose-300 hover:bg-rose-100 dark:hover:bg-rose-900/60 transition cursor-pointer"
            >
              <XCircle className="h-3.5 w-3.5" />
              Cancel Order
            </button>
          )}
        </div>
      )}
    </section>
  );
}
