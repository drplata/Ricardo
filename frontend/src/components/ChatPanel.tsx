"use client";

import {
  useState,
  useEffect,
  useRef,
  useCallback,
  type KeyboardEvent,
  type ChangeEvent,
  Fragment,
} from "react";
import { usePathname } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  X,
  Trash,
  Plus,
  PaperPlaneTilt,
  CircleNotch,
  Robot,
  User,
  Clock,
  ArrowLeft,
  ChatCircleDots,
} from "@phosphor-icons/react";
import { toast } from "sonner";
import {
  chatApi,
  type ChatMessage,
  type ChatConversationSummary,
} from "@/lib/api";

// ── Helpers ──────────────────────────────────────────────────────────────────

/** Escape HTML entities to prevent XSS when rendering via dangerouslySetInnerHTML. */
function escapeHtml(str: string): string {
  return str
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/**
 * Very small markdown-ish → HTML converter (bold, italic, inline code, code blocks, lists).
 *
 * Security: Input is HTML-escaped FIRST to prevent XSS, then safe markdown
 * patterns are applied. Only whitelisted tags are produced.
 */
function miniMarkdown(text: string): string {
  // 1. Extract code blocks before escaping (preserve their content)
  const codeBlocks: string[] = [];
  let withPlaceholders = text.replace(
    /```(\w*)\n([\s\S]*?)```/g,
    (_match, _lang, code) => {
      codeBlocks.push(escapeHtml(code));
      return `%%CODEBLOCK_${codeBlocks.length - 1}%%`;
    },
  );

  // 2. Extract inline code before escaping
  const inlineCode: string[] = [];
  withPlaceholders = withPlaceholders.replace(/`([^`]+)`/g, (_match, code) => {
    inlineCode.push(escapeHtml(code));
    return `%%INLINECODE_${inlineCode.length - 1}%%`;
  });

  // 3. Escape all remaining HTML to prevent XSS
  let html = escapeHtml(withPlaceholders);

  // 4. Apply markdown transforms on the escaped text
  html = html
    // bold
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    // italic
    .replace(/\*(.+?)\*/g, "<em>$1</em>")
    // unordered list items
    .replace(/^[-•] (.+)$/gm, '<li class="ml-4 list-disc">$1</li>')
    // ordered list items
    .replace(/^\d+\.\s(.+)$/gm, '<li class="ml-4 list-decimal">$1</li>')
    // line breaks
    .replace(/\n/g, "<br/>");

  // 5. Restore code blocks and inline code (already escaped)
  for (let i = 0; i < codeBlocks.length; i++) {
    html = html.replace(
      `%%CODEBLOCK_${i}%%`,
      `<pre class="bg-muted rounded p-2 text-xs overflow-x-auto my-1"><code>${codeBlocks[i]}</code></pre>`,
    );
  }
  for (let i = 0; i < inlineCode.length; i++) {
    html = html.replace(
      `%%INLINECODE_${i}%%`,
      `<code class="bg-muted px-1 rounded text-xs">${inlineCode[i]}</code>`,
    );
  }

  return html;
}

/** Human-friendly "time ago" string. */
function timeAgo(dateStr: string): string {
  const diff = Date.now() - new Date(dateStr).getTime();
  const mins = Math.floor(diff / 60_000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  return `${days}d ago`;
}

// ── Context-aware suggested prompts ─────────────────────────────────────────

const SUGGESTED_PROMPTS: Record<string, string[]> = {
  "/analysis": [
    "Explain this stock's valuation",
    "Compare to competitors",
    "Is this a good buy right now?",
  ],
  "/portfolios": [
    "Why did my portfolio drop?",
    "Summarize my sector exposure",
    "What should I rebalance?",
  ],
  "/strategy-explorer": [
    "Which strategy fits my goals?",
    "Explain this strategy's approach",
    "Compare growth vs value strategies",
  ],
  default: [
    "What should I invest in?",
    "Explain P/E ratio",
    "How do I diversify?",
  ],
};

function getSuggestedPrompts(pathname: string): string[] {
  for (const [key, prompts] of Object.entries(SUGGESTED_PROMPTS)) {
    if (key !== "default" && pathname.startsWith(key)) return prompts;
  }
  return SUGGESTED_PROMPTS.default ?? [];
}

// ── Types for streaming ─────────────────────────────────────────────────────

interface DisplayMessage {
  id: number | string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
}

// ── Component ───────────────────────────────────────────────────────────────

interface ChatPanelProps {
  isOpen: boolean;
  onClose: () => void;
}

export function ChatPanel({ isOpen, onClose }: ChatPanelProps) {
  const pathname = usePathname();
  const queryClient = useQueryClient();

  // ── State ────────────────────────────────────────────────────────────────
  const [view, setView] = useState<"list" | "chat">("list");
  const [activeConversationId, setActiveConversationId] = useState<
    number | null
  >(null);
  const [messages, setMessages] = useState<DisplayMessage[]>([]);
  const [input, setInput] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // ── Queries ──────────────────────────────────────────────────────────────

  const {
    data: conversationsData,
    isLoading: conversationsLoading,
  } = useQuery({
    queryKey: ["chat-conversations"],
    queryFn: chatApi.listConversations,
    enabled: isOpen,
    refetchInterval: 30_000,
  });

  const conversations: ChatConversationSummary[] =
    conversationsData?.conversations ?? [];

  // ── Scroll helpers ───────────────────────────────────────────────────────

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages, scrollToBottom]);

  // ── Load a conversation ──────────────────────────────────────────────────

  const loadConversation = useCallback(async (id: number) => {
    try {
      const data = await chatApi.getConversation(id);
      setMessages(
        data.conversation.messages.map((m: ChatMessage) => ({
          id: m.id,
          role: m.role,
          content: m.content,
          created_at: m.created_at,
        })),
      );
      setActiveConversationId(id);
      setView("chat");
    } catch {
      toast.error("Failed to load conversation");
    }
  }, []);

  // ── New chat ─────────────────────────────────────────────────────────────

  const startNewChat = useCallback(() => {
    setActiveConversationId(null);
    setMessages([]);
    setInput("");
    setView("chat");
  }, []);

  // ── Delete conversation ──────────────────────────────────────────────────

  const deleteConversation = useCallback(
    async (id: number, e: React.MouseEvent) => {
      e.stopPropagation();
      try {
        await chatApi.deleteConversation(id);
        queryClient.invalidateQueries({ queryKey: ["chat-conversations"] });
        if (activeConversationId === id) {
          setActiveConversationId(null);
          setMessages([]);
          setView("list");
        }
        toast.success("Conversation deleted");
      } catch {
        toast.error("Failed to delete conversation");
      }
    },
    [activeConversationId, queryClient],
  );

  // ── SSE streaming send ───────────────────────────────────────────────────

  const sendMessage = useCallback(async () => {
    const trimmed = input.trim();
    if (!trimmed || isStreaming) return;

    const userMsg: DisplayMessage = {
      id: `user-${Date.now()}`,
      role: "user",
      content: trimmed,
      created_at: new Date().toISOString(),
    };

    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setIsStreaming(true);

    // Reset textarea height
    if (textareaRef.current) textareaRef.current.style.height = "auto";

    const assistantId = `assistant-${Date.now()}`;
    const assistantMsg: DisplayMessage = {
      id: assistantId,
      role: "assistant",
      content: "",
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, assistantMsg]);

    try {
      const response = await chatApi.sendMessage(trimmed, activeConversationId ?? undefined, {
        page: pathname,
      });

      const reader = response.body?.getReader();
      if (!reader) throw new Error("No response stream");

      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split("\n\n");
        buffer = parts.pop() ?? "";

        for (const part of parts) {
          const lines = part.split("\n");
          let eventType = "";
          let data = "";

          for (const line of lines) {
            if (line.startsWith("event: ")) eventType = line.slice(7).trim();
            else if (line.startsWith("data: ")) data = line.slice(6);
          }

          if (eventType === "delta" && data) {
            try {
              const parsed = JSON.parse(data);
              const content = parsed.content ?? parsed.delta ?? data;
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId
                    ? { ...m, content: m.content + content }
                    : m,
                ),
              );
            } catch {
              // Plain text delta
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId
                    ? { ...m, content: m.content + data }
                    : m,
                ),
              );
            }
          } else if (eventType === "complete" && data) {
            try {
              const parsed = JSON.parse(data);
              if (parsed.conversation_id) {
                setActiveConversationId(parsed.conversation_id);
              }
              if (parsed.content) {
                setMessages((prev) =>
                  prev.map((m) =>
                    m.id === assistantId
                      ? { ...m, content: parsed.content }
                      : m,
                  ),
                );
              }
            } catch {
              // ignore
            }
            queryClient.invalidateQueries({
              queryKey: ["chat-conversations"],
            });
          } else if (eventType === "error") {
            toast.error(data || "An error occurred");
          }
        }
      }
    } catch (err) {
      const errorMsg =
        err instanceof Error ? err.message : "Failed to send message";
      toast.error(errorMsg);
      // Remove the empty assistant message on failure
      setMessages((prev) => prev.filter((m) => m.id !== assistantId));
    } finally {
      setIsStreaming(false);
    }
  }, [input, isStreaming, activeConversationId, pathname, queryClient]);

  // ── Keyboard handling ────────────────────────────────────────────────────

  const handleKeyDown = useCallback(
    (e: KeyboardEvent<HTMLTextAreaElement>) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
      }
    },
    [sendMessage],
  );

  // ── Auto-resize textarea ─────────────────────────────────────────────────

  const handleInputChange = useCallback(
    (e: ChangeEvent<HTMLTextAreaElement>) => {
      setInput(e.target.value);
      const ta = e.target;
      ta.style.height = "auto";
      ta.style.height = `${Math.min(ta.scrollHeight, 120)}px`;
    },
    [],
  );

  // ── Suggested prompt click ───────────────────────────────────────────────

  const handleSuggestedPrompt = useCallback(
    (prompt: string) => {
      setInput(prompt);
      // Focus then send on next tick so message appears
      setTimeout(() => {
        setInput(prompt);
        const fakeEvent = {
          trim: () => prompt,
        };
        // Just set input; user can press send or we auto-send
        if (textareaRef.current) {
          textareaRef.current.focus();
        }
      }, 0);
    },
    [],
  );

  // ── Close on Escape ──────────────────────────────────────────────────────

  useEffect(() => {
    const handler = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Escape" && isOpen) onClose();
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [isOpen, onClose]);

  // ── Render ───────────────────────────────────────────────────────────────

  const suggestedPrompts = getSuggestedPrompts(pathname);

  return (
    <Fragment>
      {/* Backdrop */}
      <div
        className={`fixed inset-0 bg-black/40 z-40 transition-opacity duration-300 ${
          isOpen ? "opacity-100" : "opacity-0 pointer-events-none"
        }`}
        onClick={onClose}
        aria-hidden="true"
      />

      {/* Panel */}
      <div
        className={`fixed top-0 right-0 h-full w-full sm:w-[400px] bg-card border-l border-border z-50 flex flex-col shadow-2xl transition-transform duration-300 ease-in-out ${
          isOpen ? "translate-x-0" : "translate-x-full"
        }`}
      >
        {/* ── Header ─────────────────────────────────────────────── */}
        <div className="flex items-center justify-between px-4 py-3 border-b border-border bg-card">
          {view === "chat" && (
            <button
              onClick={() => setView("list")}
              className="p-1 rounded hover:bg-muted text-muted-foreground hover:text-foreground transition-colors"
              title="Back to conversations"
            >
              <ArrowLeft size={20} />
            </button>
          )}
          <h2 className="text-foreground font-semibold text-sm flex items-center gap-2">
            <Robot size={18} className="text-primary" />
            {view === "list" ? "Conversations" : "AI Assistant"}
          </h2>
          <div className="flex items-center gap-1">
            {view === "list" && (
              <button
                onClick={startNewChat}
                className="p-1.5 rounded hover:bg-muted text-muted-foreground hover:text-foreground transition-colors"
                title="New chat"
              >
                <Plus size={18} />
              </button>
            )}
            <button
              onClick={onClose}
              className="p-1.5 rounded hover:bg-muted text-muted-foreground hover:text-foreground transition-colors"
              title="Close"
            >
              <X size={18} />
            </button>
          </div>
        </div>

        {/* ── Conversation List View ─────────────────────────────── */}
        {view === "list" && (
          <div className="flex-1 overflow-y-auto">
            {conversationsLoading ? (
              <div className="flex items-center justify-center h-32 text-muted-foreground">
                <CircleNotch size={24} className="animate-spin" />
              </div>
            ) : conversations.length === 0 ? (
              <div className="flex flex-col items-center justify-center h-64 text-muted-foreground gap-3 px-6">
                <ChatCircleDots size={40} />
                <p className="text-sm text-center">
                  No conversations yet. Start a new chat!
                </p>
                <button
                  onClick={startNewChat}
                  className="mt-2 px-4 py-2 bg-primary hover:bg-secondary text-primary-foreground text-sm rounded-lg transition-colors"
                >
                  New Chat
                </button>
              </div>
            ) : (
              <div className="divide-y divide-border">
                {conversations.map((c) => (
                  <button
                    key={c.id}
                    onClick={() => loadConversation(c.id)}
                    className="w-full flex items-start gap-3 px-4 py-3 hover:bg-muted transition-colors text-left group"
                  >
                    <ChatCircleDots
                      size={18}
                      className="text-muted-foreground mt-0.5 shrink-0"
                    />
                    <div className="flex-1 min-w-0">
                      <p className="text-sm text-foreground truncate font-medium">
                        {c.title || "Untitled"}
                      </p>
                      <div className="flex items-center gap-2 mt-1 text-xs text-muted-foreground">
                        <Clock size={12} />
                        <span>{timeAgo(c.updated_at)}</span>
                        <span>·</span>
                        <span>
                          {c.message_count} msg{c.message_count !== 1 && "s"}
                        </span>
                      </div>
                    </div>
                    <button
                      onClick={(e) => deleteConversation(c.id, e)}
                      className="p-1 rounded opacity-0 group-hover:opacity-100 hover:bg-destructive/10 text-muted-foreground hover:text-destructive transition-all"
                      title="Delete conversation"
                    >
                      <Trash size={16} />
                    </button>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {/* ── Active Chat View ───────────────────────────────────── */}
        {view === "chat" && (
          <>
            {/* Messages */}
            <div className="flex-1 overflow-y-auto px-4 py-3 space-y-3">
              {messages.length === 0 && !isStreaming && (
                <div className="flex flex-col items-center justify-center h-full text-muted-foreground gap-3">
                  <Robot size={36} className="text-primary/60" />
                  <p className="text-sm text-center">
                    Ask me anything about your investments, strategies, or
                    markets.
                  </p>
                </div>
              )}

              {messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
                >
                  <div
                    className={`max-w-[85%] rounded-lg px-3 py-2 text-sm ${
                      msg.role === "user"
                        ? "bg-primary text-primary-foreground"
                        : "bg-muted text-foreground"
                    }`}
                  >
                    {msg.role === "user" ? (
                      <p className="whitespace-pre-wrap">{msg.content}</p>
                    ) : msg.content ? (
                      <div
                        className="prose prose-invert prose-sm max-w-none break-words"
                        dangerouslySetInnerHTML={{
                          __html: miniMarkdown(msg.content),
                        }}
                      />
                    ) : (
                      <CircleNotch
                        size={16}
                        className="animate-spin text-muted-foreground"
                      />
                    )}
                  </div>
                </div>
              ))}
              <div ref={messagesEndRef} />
            </div>

            {/* Suggested prompts (show only when empty) */}
            {messages.length === 0 && !isStreaming && (
              <div className="px-4 pb-2 flex flex-wrap gap-2">
                {suggestedPrompts.map((prompt) => (
                  <button
                    key={prompt}
                    onClick={() => handleSuggestedPrompt(prompt)}
                    className="text-xs px-3 py-1.5 rounded-full bg-muted border border-border text-muted-foreground hover:bg-accent hover:text-accent-foreground transition-colors"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            )}

            {/* Input area */}
            <div className="border-t border-border px-3 py-3">
              <div className="flex items-end gap-2">
                <textarea
                  ref={textareaRef}
                  value={input}
                  onChange={handleInputChange}
                  onKeyDown={handleKeyDown}
                  placeholder="Ask about your investments..."
                  disabled={isStreaming}
                  rows={1}
                  className="flex-1 resize-none rounded-lg bg-muted border border-border px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary disabled:opacity-50"
                />
                <button
                  onClick={sendMessage}
                  disabled={isStreaming || !input.trim()}
                  className="p-2 rounded-lg bg-primary hover:bg-secondary text-primary-foreground disabled:opacity-40 disabled:cursor-not-allowed transition-colors shrink-0"
                  title="Send message"
                >
                  {isStreaming ? (
                    <CircleNotch size={18} className="animate-spin" />
                  ) : (
                    <PaperPlaneTilt size={18} />
                  )}
                </button>
              </div>
              <p className="text-[10px] text-muted-foreground/60 mt-1.5 text-center">
                Shift+Enter for new line · AI can make mistakes
              </p>
            </div>
          </>
        )}
      </div>
    </Fragment>
  );
}

export default ChatPanel;
