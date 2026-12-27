import { Bot, CheckCircle2, User as UserIcon, XCircle } from "lucide-react";
import MarkdownText from "./MarkdownText";
import OrderPreviewCard from "./OrderPreviewCard";
import ToolTrace from "./ToolTrace";

export default function ChatMessage({
  message,
  ordersById = {},
  isLatestPreview,
  isStreaming,
  onApprovePreview,
  onRejectPreview,
}) {
  const isUser = message.role === "user";
  const liveOrder = message.order?.id
    ? ordersById[message.order.id] || message.order
    : message.order;
  const orderCancelled = liveOrder?.status === "CANCELLED";

  if (isUser) {
    return (
      <div className="flex justify-end gap-2.5">
        <div className="max-w-[80%] rounded-2xl rounded-tr-sm bg-slate-900 dark:bg-orange-600 px-4 py-2.5 text-sm text-white shadow-xs whitespace-pre-wrap">
          {message.content}
        </div>
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
          <UserIcon className="h-4 w-4" />
        </span>
      </div>
    );
  }

  return (
    <div className="flex items-start gap-2.5">
      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-orange-500 text-white">
        <Bot className="h-4 w-4" />
      </span>
      <div className="min-w-0 flex-1 rounded-2xl rounded-tl-sm border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-800/80 p-4 shadow-xs">
        <ToolTrace tools={message.tools || []} />

        <div>
          {message.content ? (
            <MarkdownText
              content={message.content}
              isStreaming={message.status === "streaming"}
            />
          ) : (
            <p className="text-sm text-slate-400 dark:text-slate-500">
              {message.status === "streaming" ? "Thinking..." : ""}
            </p>
          )}
          {message.status === "streaming" && message.content && (
            <span className="inline-block mt-1 h-4 w-1.5 animate-pulse bg-orange-500 align-middle" />
          )}
        </div>

        {message.preview && isLatestPreview && (
          <OrderPreviewCard
            preview={message.preview}
            onApprove={onApprovePreview}
            onReject={onRejectPreview}
            disabled={isStreaming}
          />
        )}

        {liveOrder && (
          <div
            className={`mt-3 flex items-center justify-between rounded-xl border px-3.5 py-2.5 text-xs ${
              orderCancelled
                ? "border-rose-200 dark:border-rose-800/70 bg-rose-50 dark:bg-rose-950/50 text-rose-900 dark:text-rose-200"
                : "border-emerald-200 dark:border-emerald-800/70 bg-emerald-50 dark:bg-emerald-950/50 text-emerald-900 dark:text-emerald-200"
            }`}
          >
            <span className="flex items-center gap-2 font-medium">
              {orderCancelled ? (
                <XCircle className="h-4 w-4 text-rose-600 dark:text-rose-400" />
              ) : (
                <CheckCircle2 className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
              )}
              Order {liveOrder.id} — Status: <strong>{liveOrder.status}</strong>
            </span>
            <span className="font-semibold">₹{liveOrder.total_amount}</span>
          </div>
        )}
      </div>
    </div>
  );
}
