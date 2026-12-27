import { useState } from "react";
import { AlertCircle, CheckCircle2, ChevronDown, ChevronRight, Loader2, Wrench } from "lucide-react";

export default function ToolTrace({ tools = [] }) {
  const [expandedMap, setExpandedMap] = useState({});

  if (!tools.length) return null;

  const toggle = (id) => {
    setExpandedMap((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  return (
    <div className="mb-3 space-y-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/80 dark:bg-slate-900/70 p-2.5">
      <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
        <Wrench className="h-3.5 w-3.5" />
        <span>Genie Tool Trace ({tools.length})</span>
      </div>
      <div className="space-y-1">
        {tools.map((t, idx) => {
          const key = t.id || `${t.tool}-${idx}`;
          const expanded = Boolean(expandedMap[key]);
          return (
            <div key={key} className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs">
              <button
                type="button"
                onClick={() => toggle(key)}
                className="flex w-full items-center justify-between px-2.5 py-1.5 text-left hover:bg-slate-50 dark:hover:bg-slate-700/60 cursor-pointer"
              >
                <span className="flex items-center gap-2 font-medium text-slate-700 dark:text-slate-200">
                  {t.status === "running" && (
                    <Loader2 className="h-3.5 w-3.5 animate-spin text-orange-500" />
                  )}
                  {t.status === "ok" && (
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                  )}
                  {t.status === "error" && (
                    <AlertCircle className="h-3.5 w-3.5 text-rose-600 dark:text-rose-400" />
                  )}
                  <span>{t.label || t.tool}</span>
                  <code className="rounded bg-slate-100 dark:bg-slate-900 px-1.5 py-0.5 text-[11px] text-slate-600 dark:text-slate-300">
                    {t.tool}
                  </code>
                </span>
                <span className="flex items-center gap-2 text-slate-400 dark:text-slate-500">
                  {t.duration_ms != null && <span>{Math.round(t.duration_ms)} ms</span>}
                  {expanded ? (
                    <ChevronDown className="h-3.5 w-3.5" />
                  ) : (
                    <ChevronRight className="h-3.5 w-3.5" />
                  )}
                </span>
              </button>

              {expanded && (
                <div className="border-t border-slate-100 dark:border-slate-700 bg-slate-50 dark:bg-slate-900/70 px-2.5 py-2 space-y-2 overflow-x-auto">
                  <div>
                    <div className="font-semibold text-slate-500 dark:text-slate-400 mb-0.5">Arguments</div>
                    <pre className="text-[11px] text-slate-700 dark:text-slate-300 whitespace-pre-wrap">
                      {JSON.stringify(t.args || {}, null, 2)}
                    </pre>
                  </div>
                  {t.result !== null && t.result !== undefined && (
                    <div>
                      <div className="font-semibold text-slate-500 dark:text-slate-400 mb-0.5">Result</div>
                      <pre className="max-h-40 overflow-y-auto text-[11px] text-slate-700 dark:text-slate-300 whitespace-pre-wrap">
                        {JSON.stringify(t.result, null, 2)}
                      </pre>
                    </div>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
