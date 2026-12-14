import React, { useState } from "react";
import { Button } from "../../../component/ui/button/Button.jsx";
import { TextInput } from "../../../component/ui/form/TextInput.jsx";

export function AskForm({ busy, onSubmit }) {
  const [question, setQuestion] = useState("");
  const [pastedCode, setPastedCode] = useState("");
  const [showCodeInput, setShowCodeInput] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    const ok = await onSubmit(question, showCodeInput ? pastedCode : "");
    if (ok) {
      setQuestion("");
      setPastedCode("");
    }
  }

  return (
    <form onSubmit={handleSubmit} className="p-4 border-t border-slate-800 bg-slate-900/40">
      <div className="max-w-3xl mx-auto space-y-2">
        {showCodeInput && (
          <textarea
            value={pastedCode}
            onChange={(e) => setPastedCode(e.target.value)}
            rows={4}
            placeholder="Paste code snippet here..."
            className="w-full rounded-lg bg-slate-950 border border-slate-700 p-2.5 text-xs font-mono text-slate-200 focus:outline-none focus:border-indigo-500"
          />
        )}
        <div className="flex gap-2">
          <Button
            type="button"
            variant="outline"
            onClick={() => setShowCodeInput((v) => !v)}
          >
            {showCodeInput ? "Hide Code" : "+ Code"}
          </Button>
          <TextInput
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask about your documents, code, or technical concepts..."
            className="flex-1"
          />
          <Button type="submit" disabled={busy} className="px-4 py-2 text-sm">
            {busy ? "Thinking..." : "Send"}
          </Button>
        </div>
      </div>
    </form>
  );
}
