import { useState } from "react";
import { fileApi } from "../../../api/fileApi.js";
import { useChatContext } from "../../../context/ChatContext.jsx";

export function useDocumentActions() {
  const { activeChatId, loadChat, setError } = useChatContext();
  const [uploading, setUploading] = useState(false);

  async function uploadFiles(fileList) {
    if (!activeChatId || !fileList?.length) return;
    setError("");
    setUploading(true);
    try {
      await fileApi.uploadFiles(activeChatId, fileList);
      await loadChat(activeChatId);
    } catch (e) {
      setError(e.message);
    } finally {
      setUploading(false);
    }
  }

  async function ingestText(filename, content) {
    if (!activeChatId) return false;
    setError("");
    setUploading(true);
    try {
      await fileApi.ingestText(activeChatId, filename, content);
      await loadChat(activeChatId);
      return true;
    } catch (e) {
      setError(e.message);
      return false;
    } finally {
      setUploading(false);
    }
  }

  async function removeFile(fileId) {
    if (!activeChatId) return;
    setError("");
    try {
      await fileApi.deleteFile(activeChatId, fileId);
      await loadChat(activeChatId);
    } catch (e) {
      setError(e.message);
    }
  }

  async function openFile(fileId) {
    if (!activeChatId) return;
    setError("");
    try {
      const res = await fileApi.getFileUrl(activeChatId, fileId);
      window.open(res.url, "_blank", "noopener,noreferrer");
    } catch (e) {
      setError(e.message);
    }
  }

  return { uploading, uploadFiles, ingestText, removeFile, openFile };
}
