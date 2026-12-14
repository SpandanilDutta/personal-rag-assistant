import React, { useState } from "react";
import { Button } from "../component/ui/button/Button.jsx";
import { Sidebar } from "../component/ui/sidebar/Sidebar.jsx";
import { Topbar } from "../component/ui/topbar/Topbar.jsx";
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
  const { activeChatId, files, messages, error, setError } = useChatContext();
  const { busy, createNewChat, removeChat, sendQuestion } = useChatWorkspace();
  const { uploading, uploadFiles, ingestText, removeFile, openFile } = useDocumentActions();

  const [showPasteModal, setShowPasteModal] = useState(false);
  const [activeCitation, setActiveCitation] = useState(null);

  const sidebar = (
    <Sidebar>
      <Topbar
        title="Personal RAG"
        action={<Button onClick={createNewChat}>+ New Chat</Button>}
      />
      <ChatList onDeleteChat={removeChat} />
      <div className="flex-1 flex flex-col min-h-0 p-3">
        <div className="flex items-center justify-between mb-2">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Chat Files ({files.length})
          </span>
          {activeChatId && (
            <button
              onClick={() => setShowPasteModal(true)}
              className="text-xs text-indigo-400 hover:text-indigo-300 cursor-pointer"
            >
              + Paste Text/Code
            </button>
          )}
        </div>
        {activeChatId && <FileDropzone uploading={uploading} onFiles={uploadFiles} />}
        <FileList files={files} onOpen={openFile} onDelete={removeFile} />
      </div>
    </Sidebar>
  );

  return (
    <MainLayout sidebar={sidebar} error={error} onDismissError={() => setError("")}>
      <MessageThread
        activeChatId={activeChatId}
        messages={messages}
        busy={busy}
        onSelectCitation={setActiveCitation}
      />
      {activeChatId && <AskForm busy={busy} onSubmit={sendQuestion} />}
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
