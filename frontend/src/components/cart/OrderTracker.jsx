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
    <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
      <div className="flex items-center justify-between border-b border-slate-100 pb-3">
        <div className="flex items-center gap-2">
          <PackageCheck className="h-4 w-4 text-orange-500" />
          <h2 className="text-sm font-bold text-slate-900">Order Tracking</h2>
        </div>
        {activeOrder && (
          <button
            type="button"
            onClick={() => onRefresh(activeOrder.id)}
            className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-slate-600 hover:bg-slate-100 cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        )}
      </div>

      {error && (
        <div className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
          {error}
        </div>
      )}

      {!activeOrder ? (
        <p className="py-6 text-center text-xs text-slate-500">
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
              className="w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-700"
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
              <p className="font-bold text-slate-900">{activeOrder.id}</p>
              <p className="text-slate-500">{activeOrder.restaurant_name || activeOrder.restaurant_id}</p>
            </div>
            <span
              className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                isCancelled
                  ? "bg-rose-100 text-rose-700"
                  : activeOrder.status === "DELIVERED"
                  ? "bg-emerald-100 text-emerald-700"
                  : "bg-orange-100 text-orange-700"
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
                        done ? "bg-emerald-500" : "bg-slate-200"
                      }`}
                    />
                    <span className={done ? "font-medium text-slate-800" : "text-slate-400"}>
                      {step.replaceAll("_", " ")}
                    </span>
                  </div>
                );
              })}
            </div>
          )}

          <div className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600 space-y-1">
            <div className="flex justify-between">
              <span>Items ({activeOrder.items?.length || 0})</span>
              <span className="font-semibold text-slate-800">₹{activeOrder.total_amount}</span>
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
              className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl border border-rose-200 bg-rose-50 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-100 transition cursor-pointer"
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
