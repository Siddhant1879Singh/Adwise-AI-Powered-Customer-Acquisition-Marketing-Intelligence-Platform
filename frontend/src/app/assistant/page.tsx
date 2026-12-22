"use client";

import React, { useEffect, useState } from "react";
import { Bot, Send, Wrench } from "lucide-react";
import { AuthGate } from "@/components/AuthGate";
import { AppShell } from "@/components/AppShell";
import { useApp } from "@/components/AppProvider";
import { apiFetch } from "@/lib/api";

const SUGGESTED_QUESTIONS = [
  "Which campaign should I stop?",
  "Why is my highest CAC channel expensive and how can I reduce acquisition costs?",
  "What happens if I increase my budget by 20%?",
  "Which channel generated the highest revenue?",
  "Summarize my marketing performance and forecasts.",
];

export default function AssistantPage() {
  const { activeWorkspace, activeDataset } = useApp();
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<any[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);

  useEffect(() => {
    if (!activeWorkspace) return;
    apiFetch(`/ai/conversations?workspace_id=${activeWorkspace.id}`).then((res) => {
      const latest = res.conversations?.[0];
      if (latest) {
        setConversationId(latest.id);
        setMessages(latest.messages || []);
      } else {
        setConversationId(null);
        setMessages([]);
      }
    });
  }, [activeWorkspace]);

  const sendMessage = async (text: string) => {
    if (!activeWorkspace || !text.trim() || sending) return;
    const trimmed = text.trim();
    setInput("");
    setMessages((prev) => [...prev, { id: `tmp-${Date.now()}`, role: "user", content: trimmed }]);
    setSending(true);

    try {
      const res = await apiFetch("/ai/chat", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: activeWorkspace.id,
          dataset_id: activeDataset?.id,
          conversation_id: conversationId,
          message: trimmed,
        }),
      });
      setConversationId(res.conversation_id);
      setMessages((prev) => [...prev, res.message]);
    } catch (err: any) {
      setMessages((prev) => [
        ...prev,
        { id: `err-${Date.now()}`, role: "assistant", content: `Error: ${err.message}` },
      ]);
    } finally {
      setSending(false);
    }
  };

  return (
    <AuthGate>
      <AppShell>
        <div className="flex flex-col h-[calc(100vh-8.5rem)] max-w-4xl mx-auto">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h1 className="text-2xl font-bold tracking-tight">AI Marketing Assistant</h1>
              <p className="text-sm text-muted-foreground">
                Ask questions grounded directly in your workspace dataset, analytics engine, ML forecasts, and optimizer.
              </p>
            </div>
            <button
              onClick={() => {
                setConversationId(null);
                setMessages([]);
              }}
              className="px-3 py-1.5 rounded-lg border border-border text-xs font-medium hover:bg-muted"
            >
              New Chat
            </button>
          </div>

          <div className="flex-1 bg-card border border-border rounded-xl p-4 overflow-y-auto space-y-4">
            {messages.length === 0 && (
              <div className="py-10 text-center space-y-4">
                <Bot className="w-10 h-10 text-primary mx-auto" />
                <p className="text-sm text-muted-foreground max-w-md mx-auto">
                  Every answer calls verified Python analytics and simulation tools. Try one of these questions:
                </p>
                <div className="flex flex-wrap justify-center gap-2">
                  {SUGGESTED_QUESTIONS.map((q) => (
                    <button
                      key={q}
                      onClick={() => sendMessage(q)}
                      className="px-3 py-1.5 rounded-full border border-border bg-background hover:bg-muted text-xs"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((m) => (
              <div key={m.id} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
                <div
                  className={`max-w-[82%] rounded-xl px-4 py-3 text-sm whitespace-pre-wrap ${
                    m.role === "user"
                      ? "bg-primary text-primary-foreground"
                      : "bg-muted/70 border border-border text-foreground"
                  }`}
                >
                  <div>{m.content}</div>
                  {m.tool_calls?.length > 0 && (
                    <div className="mt-2 pt-2 border-t border-border/60 flex flex-wrap gap-1.5">
                      {m.tool_calls.map((tc: any, idx: number) => (
                        <span
                          key={idx}
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-background/80 text-[10px] text-muted-foreground"
                        >
                          <Wrench className="w-2.5 h-2.5" /> {tc.tool}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}
            {sending && (
              <div className="text-xs text-muted-foreground italic">Querying analytics & tools...</div>
            )}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage(input);
            }}
            className="mt-3 flex gap-2"
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about CAC, ROAS, budget changes, forecasts, or underperforming campaigns..."
              className="flex-1 rounded-xl border border-input bg-card px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="px-4 py-2.5 rounded-xl bg-primary text-primary-foreground text-sm font-medium flex items-center gap-2 disabled:opacity-50"
            >
              <Send className="w-4 h-4" /> Send
            </button>
          </form>
        </div>
      </AppShell>
    </AuthGate>
  );
}
