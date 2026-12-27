import { useState } from "react";
import { Send, Square } from "lucide-react";

export default function ChatInput({ onSend, onStop, isStreaming }) {
  const [text, setText] = useState("");

  const submit = () => {
    const trimmed = text.trim();
    if (!trimmed || isStreaming) return;
    setText("");
    onSend(trimmed);
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  };

  return (
    <div className="mt-3 shrink-0 flex items-end gap-2 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-2 shadow-xs">
      <textarea
        rows={1}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={handleKeyDown}
        placeholder="Ask Genie to order food, edit your cart, or track delivery..."
        disabled={isStreaming}
        className="max-h-32 flex-1 resize-none bg-transparent px-2.5 py-2 text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:outline-none disabled:opacity-60"
      />
      {isStreaming ? (
        <button
          type="button"
          onClick={onStop}
          className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-slate-800 dark:bg-slate-700 px-3.5 text-xs font-semibold text-white hover:bg-slate-900 dark:hover:bg-slate-600 transition cursor-pointer"
        >
          <Square className="h-3.5 w-3.5" />
          Stop
        </button>
      ) : (
        <button
          type="button"
          onClick={submit}
          disabled={!text.trim()}
          className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-orange-500 px-4 text-xs font-semibold text-white hover:bg-orange-600 disabled:opacity-50 transition cursor-pointer"
        >
          <Send className="h-3.5 w-3.5" />
          Send
        </button>
      )}
    </div>
  );
}
