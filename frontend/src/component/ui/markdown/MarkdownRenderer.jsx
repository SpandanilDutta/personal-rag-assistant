import React, { useState } from "react";
import ReactMarkdown from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import remarkGfm from "remark-gfm";
import "highlight.js/styles/github-dark.css";
import { useTheme } from "../../../context/ThemeContext.jsx";

function extractPlainText(node) {
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(extractPlainText).join("");
  if (node && typeof node === "object" && node.props?.children !== undefined) {
    return extractPlainText(node.props.children);
  }
  return "";
}

function CodeBlock({ className, children, ...props }) {
  const { isDark } = useTheme();
  const [copied, setCopied] = useState(false);
  const match = /language-([^\s]+)/.exec(className || "");
  const isBlock = Boolean(match) || String(children).includes("\n");

  if (!isBlock) {
    return (
      <code
        {...props}
        className={`px-1.5 py-0.5 rounded font-mono text-[13px] ${
          isDark
            ? "bg-white/[0.08] text-emerald-300"
            : "bg-stone-200/80 text-emerald-800"
        }`}
      >
        {children}
      </code>
    );
  }

  const lang = match ? match[1] : "code";

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(extractPlainText(children).replace(/\n$/, ""));
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // ignore clipboard errors
    }
  }

  return (
    <div
      className={`my-3 rounded-xl border overflow-hidden ${
        isDark ? "border-white/[0.08] bg-[#0d0f12]" : "border-[#E7E5E4] bg-[#14161a] text-zinc-100"
      }`}
    >
      <div className="flex items-center justify-between px-3.5 py-2 bg-[#1A1C20] border-b border-white/[0.08] text-[11px] text-zinc-400">
        <span className="font-mono uppercase tracking-wider">{lang}</span>
        <button
          type="button"
          onClick={handleCopy}
          className="px-2 py-0.5 rounded-md bg-white/[0.07] hover:bg-white/[0.14] text-zinc-200 transition cursor-pointer"
        >
          {copied ? "Copied!" : "Copy"}
        </button>
      </div>
      <pre className="overflow-x-auto p-3.5 text-[13px] leading-relaxed m-0 whitespace-pre font-mono">
        <code {...props} className={`${className || ""} font-mono`}>
          {children}
        </code>
      </pre>
    </div>
  );
}

export function MarkdownRenderer({ content }) {
  const { isDark } = useTheme();
  const textPrimary = isDark ? "text-[#ECECF1]" : "text-[#18181B]";
  const textSecondary = isDark ? "text-zinc-300" : "text-zinc-700";
  const borderCol = isDark ? "border-white/[0.08]" : "border-[#E7E5E4]";

  return (
    <div className={`text-[15px] leading-7 space-y-3 ${textPrimary}`}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[rehypeHighlight]}
        components={{
          h1: ({ children }) => (
            <h1 className={`text-xl font-semibold mt-5 mb-2 border-b pb-1.5 ${borderCol} ${textPrimary}`}>
              {children}
            </h1>
          ),
          h2: ({ children }) => (
            <h2 className={`text-lg font-semibold mt-4 mb-2 ${textPrimary}`}>{children}</h2>
          ),
          h3: ({ children }) => (
            <h3 className={`text-base font-semibold mt-3 mb-1.5 ${textPrimary}`}>{children}</h3>
          ),
          h4: ({ children }) => (
            <h4 className={`text-sm font-semibold mt-2.5 mb-1 ${textPrimary}`}>{children}</h4>
          ),
          p: ({ children }) => <p className={`leading-7 ${textPrimary}`}>{children}</p>,
          ul: ({ children }) => (
            <ul className={`list-disc pl-6 space-y-1.5 ${textPrimary}`}>{children}</ul>
          ),
          ol: ({ children }) => (
            <ol className={`list-decimal pl-6 space-y-1.5 ${textPrimary}`}>{children}</ol>
          ),
          li: ({ children }) => <li className="leading-relaxed">{children}</li>,
          blockquote: ({ children }) => (
            <blockquote className={`border-l-2 border-emerald-500 pl-4 italic my-3 ${textSecondary}`}>
              {children}
            </blockquote>
          ),
          a: ({ href, children }) => (
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="text-emerald-500 hover:text-emerald-400 underline underline-offset-2"
            >
              {children}
            </a>
          ),
          hr: () => <hr className={`${borderCol} my-4`} />,
          pre: ({ children }) => <>{children}</>,
          code: CodeBlock,
          table: ({ children }) => (
            <div className={`my-3 overflow-x-auto rounded-xl border ${borderCol}`}>
              <table className="w-full border-collapse text-left text-sm">{children}</table>
            </div>
          ),
          thead: ({ children }) => (
            <thead
              className={`border-b ${borderCol} ${
                isDark ? "bg-white/[0.04] text-[#ECECF1]" : "bg-stone-100 text-[#18181B]"
              }`}
            >
              {children}
            </thead>
          ),
          th: ({ children }) => (
            <th className={`px-3.5 py-2.5 font-semibold border-r last:border-r-0 ${borderCol}`}>
              {children}
            </th>
          ),
          td: ({ children }) => (
            <td className={`px-3.5 py-2 border-t border-r last:border-r-0 align-top ${borderCol} ${textSecondary}`}>
              {children}
            </td>
          ),
        }}
      >
        {content || ""}
      </ReactMarkdown>
    </div>
  );
}
