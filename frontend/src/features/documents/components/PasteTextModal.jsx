import React, { useState } from "react";
import { Button } from "../../../component/ui/button/Button.jsx";
import { TextInput } from "../../../component/ui/form/TextInput.jsx";
import { Modal } from "../../../component/ui/modal/Modal.jsx";
import { validatePastePayload } from "../../../schemas/validators.js";

export function PasteTextModal({ open, uploading, onClose, onSave }) {
  const [filename, setFilename] = useState("notes.md");
  const [content, setContent] = useState("");
  const [validationError, setValidationError] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    const err = validatePastePayload(filename, content);
    if (err) {
      setValidationError(err);
      return;
    }
    setValidationError("");
    const ok = await onSave(filename.trim(), content);
    if (ok) {
      setContent("");
      onClose();
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="Paste Writing / Notes / Code">
      <form onSubmit={handleSubmit} className="space-y-3">
        {validationError && <p className="text-xs text-rose-400">{validationError}</p>}
        <TextInput
          value={filename}
          onChange={(e) => setFilename(e.target.value)}
          placeholder="Filename (e.g. notes.md or Service.java)"
          className="w-full"
        />
        <textarea
          value={content}
          onChange={(e) => setContent(e.target.value)}
          rows={8}
          placeholder="Paste content to index into this chat..."
          className="w-full rounded bg-slate-950 border border-slate-700 p-3 text-xs font-mono text-slate-100"
        />
        <div className="flex justify-end gap-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" disabled={uploading}>
            {uploading ? "Indexing..." : "Save & Index"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
