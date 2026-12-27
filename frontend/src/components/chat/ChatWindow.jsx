import { useEffect, useRef } from "react";
import { RotateCcw, Sparkles } from "lucide-react";
import ChatMessage from "./ChatMessage";

const SAMPLE_PROMPTS = [
  "Order something spicy under ₹300 that arrives in 30 minutes",
  "Get me a light lunch under ₹250",
  "Order my usual",
  "Where's my food?",
];

export default function ChatWindow({
  messages,
  ordersById = {},
  isStreaming,
  error,
  memory,
  activePreviewId,
  onSuggestionClick,
  onApprovePreview,
  onRejectPreview,
  onResetChat,
}) {
  const scrollRef = useRef(null);
  const stickToBottomRef = useRef(true);
  const lastUserMsgIdRef = useRef(null);
  const initializedRef = useRef(false);

  const handleScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    stickToBottomRef.current = distanceFromBottom <= 64;
  };

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;

    if (messages.length === 0) {
      initializedRef.current = false;
      lastUserMsgIdRef.current = null;
      stickToBottomRef.current = true;
      return;
    }

    const latestUserMsg = [...messages].reverse().find((m) => m.role === "user");
    const newUserTurn = Boolean(
      latestUserMsg?.id && latestUserMsg.id !== lastUserMsgIdRef.current
    );

    if (latestUserMsg?.id) {
      lastUserMsgIdRef.current = latestUserMsg.id;
    }

    if (!initializedRef.current || newUserTurn) {
      initializedRef.current = true;
      stickToBottomRef.current = true;
      el.scrollTop = el.scrollHeight;
      return;
    }

    if (stickToBottomRef.current) {
      el.scrollTop = el.scrollHeight;
    }
  }, [messages, isStreaming]);

  const latestPreviewMsgId = [...messages].reverse().find((m) => m.preview)?.id;

  return (
    <div className="flex flex-1 min-h-0 flex-col overflow-hidden rounded-2xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900">
      <div className="shrink-0 flex items-center justify-between border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 px-4 py-2.5">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-orange-500" />
          <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">Genie Assistant</span>
          <span className="text-xs text-slate-400 dark:text-slate-500">Powered by Twiggy MCP</span>
        </div>
        <button
          type="button"
          onClick={onResetChat}
          className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-medium text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer"
        >
          <RotateCcw className="h-3.5 w-3.5" />
          New Chat
        </button>
      </div>

      {memory?.top_dishes?.length > 0 && messages.length === 0 && (
        <div className="shrink-0 mx-4 mt-4 flex items-center justify-between gap-3 rounded-xl border border-orange-200 dark:border-orange-800/70 bg-orange-50 dark:bg-orange-950/50 px-3.5 py-2.5 text-xs text-orange-900 dark:text-orange-200">
          <span>
            <strong>Your usual:</strong> {memory.top_dishes[0].dish_name} from{" "}
            {memory.top_dishes[0].restaurant_name}
          </span>
          <button
            type="button"
            onClick={() => onSuggestionClick("Order my usual")}
            className="shrink-0 rounded-lg bg-orange-500 px-2.5 py-1 font-semibold text-white hover:bg-orange-600 cursor-pointer"
          >
            Reorder Usual
          </button>
        </div>
      )}

      <div
        ref={scrollRef}
        onScroll={handleScroll}
        className="flex-1 min-h-0 overflow-y-auto p-4 space-y-4"
      >
        {messages.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center text-center py-8">
            <div className="rounded-2xl bg-orange-100 dark:bg-orange-950/70 p-3 text-orange-600 dark:text-orange-400 mb-3">
              <Sparkles className="h-6 w-6" />
            </div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              What are you craving today?
            </h2>
            <p className="mt-1 max-w-md text-xs text-slate-500 dark:text-slate-400">
              Tell Genie your spice level, budget, or delivery time — your diet and allergen
              guardrails are always enforced automatically.
            </p>
            <div className="mt-5 flex flex-wrap justify-center gap-2 max-w-xl">
              {SAMPLE_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => onSuggestionClick(prompt)}
                  className="rounded-full border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3.5 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-200 hover:border-orange-300 dark:hover:border-orange-500/70 hover:bg-orange-50 dark:hover:bg-orange-950/40 transition cursor-pointer"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => (
            <ChatMessage
              key={msg.id}
              message={msg}
              ordersById={ordersById}
              isLatestPreview={Boolean(activePreviewId && msg.id === latestPreviewMsgId)}
              isStreaming={isStreaming}
              onApprovePreview={onApprovePreview}
              onRejectPreview={onRejectPreview}
            />
          ))
        )}

        {error && (
          <div className="rounded-xl border border-rose-200 dark:border-rose-800/70 bg-rose-50 dark:bg-rose-950/60 px-3.5 py-2.5 text-xs text-rose-700 dark:text-rose-300">
            {error}
          </div>
        )}
      </div>
    </div>
  );
}
