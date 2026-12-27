import { Minus, Plus, Trash2 } from "lucide-react";

export default function CartItem({ item, onUpdateQuantity, onRemove, disabled = false }) {
  return (
    <div className="flex items-start justify-between gap-2 py-2.5 border-b border-slate-100 dark:border-slate-800 last:border-b-0">
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-1.5">
          <span
            className={`inline-block h-2.5 w-2.5 rounded-full ${
              item.veg_type === "veg"
                ? "bg-emerald-500"
                : item.veg_type === "egg"
                ? "bg-amber-500"
                : "bg-rose-500"
            }`}
            title={item.veg_type}
          />
          <p className="truncate text-sm font-medium text-slate-900 dark:text-slate-100">{item.dish_name}</p>
        </div>
        <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-500 dark:text-slate-400">
          <span>₹{item.unit_price} each</span>
          {item.jain_friendly && (
            <span className="rounded bg-emerald-50 dark:bg-emerald-950/60 px-1.5 py-0.5 text-emerald-700 dark:text-emerald-300 font-medium">
              Jain
            </span>
          )}
          {item.allergens?.length > 0 && (
            <span className="rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 text-slate-600 dark:text-slate-300">
              {item.allergens.join(", ")}
            </span>
          )}
        </div>
      </div>

      <div className="flex items-center gap-2 shrink-0">
        <div className="flex items-center rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800">
          <button
            type="button"
            disabled={disabled}
            onClick={() => onUpdateQuantity(item.dish_id, item.quantity - 1)}
            className="p-1 text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white disabled:opacity-40 cursor-pointer"
            aria-label="Decrease quantity"
          >
            <Minus className="h-3.5 w-3.5" />
          </button>
          <span className="w-6 text-center text-xs font-semibold text-slate-800 dark:text-slate-100">
            {item.quantity}
          </span>
          <button
            type="button"
            disabled={disabled}
            onClick={() => onUpdateQuantity(item.dish_id, item.quantity + 1)}
            className="p-1 text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white disabled:opacity-40 cursor-pointer"
            aria-label="Increase quantity"
          >
            <Plus className="h-3.5 w-3.5" />
          </button>
        </div>
        <span className="w-12 text-right text-xs font-semibold text-slate-800 dark:text-slate-100">
          ₹{item.line_total}
        </span>
        <button
          type="button"
          disabled={disabled}
          onClick={() => onRemove(item.dish_id)}
          className="p-1 text-slate-400 dark:text-slate-500 hover:text-rose-600 dark:hover:text-rose-400 disabled:opacity-40 cursor-pointer"
          aria-label="Remove item"
        >
          <Trash2 className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
}
