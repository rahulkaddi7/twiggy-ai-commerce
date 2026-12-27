import { useEffect, useMemo, useState } from "react";
import CartPanel from "../components/cart/CartPanel";
import OrderTracker from "../components/cart/OrderTracker";
import ChatInput from "../components/chat/ChatInput";
import ChatWindow from "../components/chat/ChatWindow";
import Navbar from "../components/common/Navbar";
import { useAuth } from "../context/AuthContext";
import { useCart } from "../hooks/useCart";
import { useChatStream } from "../hooks/useChatStream";
import { useOrderTracking } from "../hooks/useOrderTracking";
import { chatApi } from "../services/api";

export default function Genie() {
  const { token, user } = useAuth();
  const [memory, setMemory] = useState(null);

  const {
    cart,
    setCart,
    loading: cartLoading,
    error: cartError,
    updateQuantity,
    removeItem,
    clearCart,
    refreshCart,
  } = useCart(token);

  const {
    orders,
    activeOrder,
    setActiveOrder,
    upsertOrder,
    isRefreshing: orderRefreshing,
    isLive: orderLive,
    lastUpdatedAt: orderUpdatedAt,
    error: orderError,
    refreshSingleOrder,
    cancelOrder,
  } = useOrderTracking(token);

  const ordersById = useMemo(
    () => Object.fromEntries(orders.map((order) => [order.id, order])),
    [orders]
  );

  const {
    messages,
    isStreaming,
    error: chatError,
    activePreview,
    setActivePreview,
    sendMessage,
    stopStreaming,
    resetChat,
  } = useChatStream({
    token,
    userId: user?.id,
    onCartUpdate: (nextCart) => {
      if (nextCart) {
        setCart(nextCart);
      } else {
        refreshCart();
      }
    },
    onOrderUpdate: (order) => {
      upsertOrder(order);
      refreshCart();
    },
  });

  useEffect(() => {
    if (!token) return;
    chatApi
      .getMemory(token)
      .then(setMemory)
      .catch(() => setMemory(null));
  }, [token, orders.length]);

  const handleApprovePreview = (preview) => {
    if (preview?.requires_high_value_reconfirm) {
      sendMessage(`Yes, I confirm placing this ₹${preview.total_amount} order.`);
    } else {
      sendMessage("yes");
    }
  };

  const handleRejectPreview = () => {
    setActivePreview(null);
    sendMessage("No, don't place the order yet. Let's change it.");
  };

  return (
    <div className="flex h-[100dvh] flex-col overflow-hidden bg-slate-100 dark:bg-slate-950">
      <Navbar />

      <main className="mx-auto grid w-full max-w-7xl flex-1 min-h-0 overflow-hidden grid-cols-1 grid-rows-[minmax(0,1.4fr)_minmax(0,1fr)] gap-4 p-4 lg:grid-cols-12 lg:grid-rows-1">
        <div className="flex h-full min-h-0 flex-col overflow-hidden lg:col-span-8">
          <ChatWindow
            messages={messages}
            ordersById={ordersById}
            isStreaming={isStreaming}
            error={chatError}
            memory={memory}
            activePreviewId={activePreview?.confirmation_id}
            onSuggestionClick={sendMessage}
            onApprovePreview={handleApprovePreview}
            onRejectPreview={handleRejectPreview}
            onResetChat={resetChat}
          />
          <ChatInput onSend={sendMessage} onStop={stopStreaming} isStreaming={isStreaming} />
        </div>

        <aside className="h-full min-h-0 overflow-y-auto space-y-4 pr-0.5 lg:col-span-4">
          <CartPanel
            cart={cart}
            loading={cartLoading}
            error={cartError}
            onUpdateQuantity={updateQuantity}
            onRemoveItem={removeItem}
            onClearCart={clearCart}
            onPreviewCheckout={() => sendMessage("Please preview my order")}
            disabled={isStreaming}
          />

          <OrderTracker
            orders={orders}
            activeOrder={activeOrder}
            onSelectOrder={setActiveOrder}
            onRefresh={refreshSingleOrder}
            onCancel={cancelOrder}
            isRefreshing={orderRefreshing}
            isLive={orderLive}
            lastUpdatedAt={orderUpdatedAt}
            error={orderError}
          />
        </aside>
      </main>
    </div>
  );
}
