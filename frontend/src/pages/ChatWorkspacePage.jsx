import React, { useCallback, useEffect, useState } from "react";
import { usageApi } from "../api/usageApi.js";
import { Button } from "../component/ui/button/Button.jsx";
import { Sidebar } from "../component/ui/sidebar/Sidebar.jsx";
import { Topbar } from "../component/ui/topbar/Topbar.jsx";
import { UsageMeter } from "../component/ui/topbar/UsageMeter.jsx";
import { useChatContext } from "../context/ChatContext.jsx";
import { AskForm } from "../features/chat/components/AskForm.jsx";
import { ChatList } from "../features/chat/components/ChatList.jsx";
import { MessageThread } from "../features/chat/components/MessageThread.jsx";
import { useChatWorkspace } from "../features/chat/hooks/useChatWorkspace.js";
import { CitationDrawer } from "../features/citations/components/CitationDrawer.jsx";
import { FileDropzone } from "../features/documents/components/FileDropzone.jsx";
import { FileList } from "../features/documents/components/FileList.jsx";
import { PasteTextModal } from "../features/documents/components/PasteTextModal.jsx";
import { useDocumentActions } from "../features/documents/hooks/useDocumentActions.js";
import { MainLayout } from "../layouts/MainLayout.jsx";

export function ChatWorkspacePage() {
  const { chats, activeChatId, files, messages, error, setError } = useChatContext();
  const [usage, setUsage] = useState(null);

  const refreshUsage = useCallback(async () => {
    try {
      const res = await usageApi.getUsage();
      setUsage(res);
    } catch {
      // ignore usage poll failures
    }
  }, []);

  useEffect(() => {
    refreshUsage();
  }, [refreshUsage]);

  const { busy, createNewChat, renameChat, removeChat, sendQuestion, stopStreaming } =
    useChatWorkspace({ onAfterAsk: refreshUsage });
  const { uploading, uploadFiles, ingestText, removeFile, openFile } = useDocumentActions();

  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [showPasteModal, setShowPasteModal] = useState(false);
  const [activeCitation, setActiveCitation] = useState(null);

  const activeChat = chats.find((c) => c.id === activeChatId);

  const sidebar = (
    <Sidebar collapsed={sidebarCollapsed}>
      <Topbar
        title="Personal RAG"
        action={<Button onClick={createNewChat}>+ New Chat</Button>}
      />
      <ChatList onRenameChat={renameChat} onDeleteChat={removeChat} />
      <div className="flex-1 flex flex-col min-h-0 p-3">
        <div className="flex items-center justify-between mb-2">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
            Documents ({files.length})
          </span>
          {activeChatId && (
            <button
              type="button"
              onClick={() => setShowPasteModal(true)}
              className="text-xs font-medium text-emerald-500 hover:text-emerald-400 cursor-pointer"
            >
              + Paste Text / Code
            </button>
          )}
        </div>
        {activeChatId && <FileDropzone uploading={uploading} onFiles={uploadFiles} />}
        <FileList files={files} onOpen={openFile} onDelete={removeFile} />
      </div>
    </Sidebar>
  );

  return (
    <MainLayout
      sidebar={sidebar}
      sidebarCollapsed={sidebarCollapsed}
      onToggleSidebar={() => setSidebarCollapsed((v) => !v)}
      activeChatTitle={activeChat?.title || ""}
      fileCount={files.length}
      rightActions={<UsageMeter usage={usage} />}
      error={error}
      onDismissError={() => setError("")}
    >
      <MessageThread
        activeChatId={activeChatId}
        messages={messages}
        busy={busy}
        onSelectCitation={setActiveCitation}
        onSelectStarter={(prompt) => sendQuestion(prompt, "", false)}
      />
      {activeChatId && (
        <AskForm
          busy={busy}
          uploading={uploading}
          onSubmit={sendQuestion}
          onStop={stopStreaming}
          onUploadFiles={uploadFiles}
        />
      )}
      <PasteTextModal
        open={showPasteModal}
        uploading={uploading}
        onClose={() => setShowPasteModal(false)}
        onSave={ingestText}
      />
      <CitationDrawer citation={activeCitation} onClose={() => setActiveCitation(null)} />
    </MainLayout>
  );
}
