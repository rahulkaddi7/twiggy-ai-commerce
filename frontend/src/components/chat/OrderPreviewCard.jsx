import { AlertTriangle, Check, Clock, MapPin, X } from "lucide-react";

export default function OrderPreviewCard({ preview, onApprove, onReject, disabled = false }) {
  if (!preview) return null;

  return (
    <div className="mt-3 rounded-xl border border-orange-200 dark:border-orange-800/70 bg-orange-50/60 dark:bg-orange-950/35 p-3.5 text-sm">
      <div className="flex items-center justify-between gap-2">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-orange-700 dark:text-orange-300">
            Order Preview — Awaiting Your Approval
          </p>
          <p className="font-semibold text-slate-900 dark:text-slate-100 mt-0.5">{preview.restaurant_name}</p>
        </div>
        <span className="inline-flex items-center gap-1 rounded-full bg-white dark:bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-700 dark:text-slate-200 border border-orange-200 dark:border-orange-800/70">
          <Clock className="h-3.5 w-3.5 text-orange-500" />
          {preview.estimated_eta_minutes} min
        </span>
      </div>

      <ul className="mt-2.5 divide-y divide-orange-100 dark:divide-slate-800 rounded-lg bg-white dark:bg-slate-900 px-3 py-1 border border-orange-100 dark:border-slate-700">
        {(preview.items || []).map((item) => (
          <li key={item.id || item.dish_id} className="flex justify-between py-1.5 text-xs text-slate-700 dark:text-slate-200">
            <span>
              {item.quantity} × {item.dish_name}
            </span>
            <span className="font-medium">₹{item.line_total}</span>
          </li>
        ))}
      </ul>

      <div className="mt-2.5 flex items-center justify-between text-xs text-slate-600 dark:text-slate-400">
        <span className="flex items-center gap-1">
          <MapPin className="h-3.5 w-3.5 text-slate-400 dark:text-slate-500" />
          {preview.delivery_address}
        </span>
        <span className="text-sm font-bold text-slate-900 dark:text-slate-100">Total: ₹{preview.total_amount}</span>
      </div>

      {(preview.budget_warning || preview.requires_high_value_reconfirm) && (
        <div className="mt-2.5 flex items-start gap-2 rounded-lg border border-amber-300 dark:border-amber-800/70 bg-amber-50 dark:bg-amber-950/50 px-2.5 py-2 text-xs text-amber-800 dark:text-amber-300">
          <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
          <span>
            {preview.budget_warning ||
              "Order exceeds ₹2,000 and requires your explicit approval to place."}
          </span>
        </div>
      )}

      {(onApprove || onReject) && (
        <div className="mt-3 flex flex-wrap gap-2">
          {onApprove && (
            <button
              type="button"
              disabled={disabled}
              onClick={() => onApprove(preview)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50 transition cursor-pointer"
            >
              <Check className="h-3.5 w-3.5" />
              {preview.requires_high_value_reconfirm
                ? "Yes, Confirm High-Value Order"
                : "Yes, Place Order"}
            </button>
          )}
          {onReject && (
            <button
              type="button"
              disabled={disabled}
              onClick={() => onReject(preview)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3.5 py-1.5 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-700 disabled:opacity-50 transition cursor-pointer"
            >
              <X className="h-3.5 w-3.5" />
              No, Change It
            </button>
          )}
        </div>
      )}
    </div>
  );
}
