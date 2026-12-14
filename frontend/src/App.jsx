import React from "react";
import { ChatProvider } from "./context/ChatContext.jsx";
import { ChatWorkspacePage } from "./pages/ChatWorkspacePage.jsx";

export default function App() {
  return (
    <ChatProvider>
      <ChatWorkspacePage />
    </ChatProvider>
  );
}
