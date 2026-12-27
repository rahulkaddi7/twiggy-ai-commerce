import { Fragment } from "react";

const INLINE_TOKEN_RE = /(\*\*[^*\n]+?\*\*|`[^`\n]+?`|\*[^*\n]+?\*)/g;

function renderInline(text, isStreaming = false) {
  let cleaned = text;
  if (isStreaming) {
    cleaned = cleaned.replace(/\*\*([^*\n]*)$/, "$1");
  }
  const parts = cleaned.split(INLINE_TOKEN_RE);
  return parts.map((part, idx) => {
    if (!part) return null;
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-slate-900 dark:text-slate-100">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code
          key={idx}
          className="rounded bg-slate-100 dark:bg-slate-900 px-1.5 py-0.5 font-mono text-[12px] text-slate-800 dark:text-slate-200"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith("*") && part.endsWith("*") && part.length > 2) {
      return (
        <em key={idx} className="italic">
          {part.slice(1, -1)}
        </em>
      );
    }
    return <Fragment key={idx}>{part}</Fragment>;
  });
}

export default function MarkdownText({ content, isStreaming = false }) {
  if (!content) return null;

  const lines = content.replace(/\r\n/g, "\n").split("\n");
  const blocks = [];
  let idx = 0;

  while (idx < lines.length) {
    const rawLine = lines[idx];
    const trimmed = rawLine.trim();

    if (!trimmed) {
      idx += 1;
      continue;
    }

    const headingMatch = trimmed.match(/^#{1,6}\s+(.*)$/);
    if (headingMatch) {
      blocks.push({ type: "heading", text: headingMatch[1] });
      idx += 1;
      continue;
    }

    if (/^(\d+)\.\s+/.test(trimmed) || /^[-*•]\s+/.test(trimmed)) {
      const items = [];
      while (idx < lines.length) {
        const line = lines[idx];
        const t = line.trim();
        if (!t) {
          // Peek ahead: keep list grouped if next non-empty line continues the list
          const next = lines[idx + 1]?.trim() || "";
          if (/^(\d+)\.\s+/.test(next) || /^[-*•]\s+/.test(next)) {
            idx += 1;
            continue;
          }
          break;
        }
        const numMatch = t.match(/^(\d+)\.\s+(.*)$/);
        const bulletMatch = t.match(/^[-*•]\s+(.*)$/);
        const leadingSpaces = line.length - line.trimStart().length;

        if (numMatch) {
          items.push({ kind: "ol", marker: numMatch[1], text: numMatch[2], subItems: [] });
          idx += 1;
        } else if (bulletMatch) {
          if (leadingSpaces >= 2 && items.length > 0 && items[items.length - 1].kind === "ol") {
            items[items.length - 1].subItems.push(bulletMatch[1]);
          } else {
            items.push({ kind: "ul", text: bulletMatch[1], subItems: [] });
          }
          idx += 1;
        } else {
          break;
        }
      }
      blocks.push({ type: "list", items });
      continue;
    }

    const paraLines = [];
    while (idx < lines.length) {
      const t = lines[idx].trim();
      if (!t || /^#{1,6}\s+/.test(t) || /^(\d+)\.\s+/.test(t) || /^[-*•]\s+/.test(t)) {
        break;
      }
      paraLines.push(t);
      idx += 1;
    }
    blocks.push({ type: "paragraph", text: paraLines.join(" ") });
  }

  return (
    <div className="space-y-2 text-sm leading-relaxed text-slate-800 dark:text-slate-200">
      {blocks.map((block, bIdx) => {
        if (block.type === "heading") {
          return (
            <h4 key={bIdx} className="pt-1 text-sm font-bold text-slate-900 dark:text-slate-100">
              {renderInline(block.text, isStreaming)}
            </h4>
          );
        }

        if (block.type === "list") {
          return (
            <div key={bIdx} className="space-y-2">
              {block.items.map((item, iIdx) => (
                <div key={iIdx} className="space-y-1">
                  <div className="flex items-start gap-2">
                    <span className="shrink-0 font-semibold text-slate-500 dark:text-slate-400">
                      {item.kind === "ol" ? `${item.marker}.` : "•"}
                    </span>
                    <div className="min-w-0 flex-1">
                      {renderInline(item.text, isStreaming)}
                    </div>
                  </div>
                  {item.subItems.length > 0 && (
                    <ul className="ml-5 space-y-0.5 border-l-2 border-slate-200 dark:border-slate-700 pl-3 text-[13px] text-slate-600 dark:text-slate-400">
                      {item.subItems.map((sub, sIdx) => (
                        <li key={sIdx}>{renderInline(sub, isStreaming)}</li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>
          );
        }

        return <p key={bIdx}>{renderInline(block.text, isStreaming)}</p>;
      })}
    </div>
  );
}
