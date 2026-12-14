import React from "react";
import { ChatProvider } from "./context/ChatContext.jsx";
import { ThemeProvider } from "./context/ThemeContext.jsx";
import { ChatWorkspacePage } from "./pages/ChatWorkspacePage.jsx";

export default function App() {
  return (
    <ThemeProvider>
      <ChatProvider>
        <ChatWorkspacePage />
      </ChatProvider>
    </ThemeProvider>
  );
}
