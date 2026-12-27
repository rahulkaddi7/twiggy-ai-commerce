import { AlertTriangle, Clock, ShoppingBag, Trash2 } from "lucide-react";
import CartItem from "./CartItem";

export default function CartPanel({
  cart,
  loading,
  error,
  onUpdateQuantity,
  onRemoveItem,
  onClearCart,
  onPreviewCheckout,
  disabled = false,
}) {
  const items = cart?.items || [];

  return (
    <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-xs">
      <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
        <div className="flex items-center gap-2">
          <ShoppingBag className="h-4 w-4 text-orange-500" />
          <h2 className="text-sm font-bold text-slate-900 dark:text-slate-100">Live Cart</h2>
        </div>
        {items.length > 0 && (
          <button
            type="button"
            disabled={disabled}
            onClick={onClearCart}
            className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 dark:text-slate-400 hover:text-rose-600 dark:hover:text-rose-400 cursor-pointer"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Clear
          </button>
        )}
      </div>

      {error && (
        <div className="mt-3 rounded-lg border border-rose-200 dark:border-rose-800/70 bg-rose-50 dark:bg-rose-950/60 px-3 py-2 text-xs text-rose-700 dark:text-rose-300">
          {error}
        </div>
      )}

      {loading && !cart ? (
        <p className="py-6 text-center text-xs text-slate-400 dark:text-slate-500">Loading cart...</p>
      ) : items.length === 0 ? (
        <div className="py-6 text-center">
          <p className="text-xs text-slate-500 dark:text-slate-400">Your cart is empty.</p>
          <p className="mt-1 text-[11px] text-slate-400 dark:text-slate-500">
            Ask Genie to find dishes and add them here.
          </p>
        </div>
      ) : (
        <div className="mt-3">
          {cart.restaurant_name && (
            <div className="mb-2 flex items-center justify-between text-xs">
              <span className="font-semibold text-slate-700 dark:text-slate-200">{cart.restaurant_name}</span>
              {cart.estimated_eta_minutes != null && (
                <span className="inline-flex items-center gap-1 text-slate-500 dark:text-slate-400">
                  <Clock className="h-3.5 w-3.5 text-orange-500" />
                  ~{cart.estimated_eta_minutes} min
                </span>
              )}
            </div>
          )}

          <div>
            {items.map((item) => (
              <CartItem
                key={item.id || item.dish_id}
                item={item}
                onUpdateQuantity={onUpdateQuantity}
                onRemove={onRemoveItem}
                disabled={disabled}
              />
            ))}
          </div>

          {cart.budget_warning && (
            <div className="mt-3 flex items-start gap-2 rounded-lg border border-amber-200 dark:border-amber-800/70 bg-amber-50 dark:bg-amber-950/50 px-2.5 py-2 text-xs text-amber-800 dark:text-amber-300">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
              <span>{cart.budget_warning}</span>
            </div>
          )}

          <div className="mt-3 space-y-1 border-t border-slate-100 dark:border-slate-800 pt-3 text-xs text-slate-600 dark:text-slate-400">
            <div className="flex justify-between">
              <span>Subtotal</span>
              <span>₹{cart.subtotal}</span>
            </div>
            <div className="flex justify-between">
              <span>Delivery fee</span>
              <span>{cart.delivery_fee === 0 ? "Free" : `₹${cart.delivery_fee}`}</span>
            </div>
            <div className="flex justify-between text-sm font-bold text-slate-900 dark:text-slate-100 pt-1">
              <span>Total</span>
              <span>₹{cart.total_amount}</span>
            </div>
          </div>

          {onPreviewCheckout && (
            <button
              type="button"
              disabled={disabled}
              onClick={onPreviewCheckout}
              className="mt-3 w-full rounded-xl bg-orange-500 py-2 text-xs font-semibold text-white hover:bg-orange-600 disabled:opacity-50 transition cursor-pointer"
            >
              Preview & Place Order
            </button>
          )}
        </div>
      )}
    </section>
  );
}
