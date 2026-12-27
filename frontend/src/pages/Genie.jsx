import { useEffect, useState } from "react";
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
    error: orderError,
    refreshSingleOrder,
    cancelOrder,
  } = useOrderTracking(token);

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
    <div className="flex min-h-screen flex-col bg-slate-100 dark:bg-slate-950">
      <Navbar />

      <main className="mx-auto grid w-full max-w-7xl flex-1 grid-cols-1 gap-4 p-4 lg:grid-cols-12">
        <div className="flex h-[calc(100vh-6rem)] flex-col lg:col-span-8">
          <ChatWindow
            messages={messages}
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

        <aside className="space-y-4 lg:col-span-4">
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
            error={orderError}
          />
        </aside>
      </main>
    </div>
  );
}
