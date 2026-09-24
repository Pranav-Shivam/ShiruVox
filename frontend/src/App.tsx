import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { AuthProvider } from "./auth/AuthContext";
import { LlmSessionProvider } from "./llm/LlmSessionContext";
import { ProtectedRoute } from "./auth/ProtectedRoute";
import { AudioLibrary } from "./pages/AudioLibrary";
import { Eval } from "./pages/Eval";
import { Home } from "./pages/Home";
import { Login } from "./pages/Login";
import { MarkdownToPdf } from "./pages/MarkdownToPdf";
import { PrReview } from "./pages/PrReview";
import { Search } from "./pages/Search";
import { Sources } from "./pages/Sources";
import { VideoCall } from "./pages/VideoCall";
import { VoiceAssistant } from "./pages/VoiceAssistant";
import { Workspace } from "./pages/Workspace";
import { ToastProvider } from "./components/ToastContext";
import { ThemeProvider } from "./theme/ThemeContext";

export default function App() {
  return (
    <ThemeProvider>
      <ToastProvider>
        <BrowserRouter>
          <AuthProvider>
            <LlmSessionProvider>
              <Routes>
                <Route path="/login" element={<Login />} />
                <Route
                  path="/home"
                  element={
                    <ProtectedRoute>
                      <Home />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/sources"
                  element={
                    <ProtectedRoute>
                      <Sources />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/sources/:type/:id"
                  element={
                    <ProtectedRoute>
                      <Workspace />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/search"
                  element={
                    <ProtectedRoute>
                      <Search />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/audio"
                  element={
                    <ProtectedRoute>
                      <AudioLibrary />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/videocall"
                  element={
                    <ProtectedRoute>
                      <VideoCall />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/pr-review"
                  element={
                    <ProtectedRoute>
                      <PrReview />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/eval"
                  element={
                    <ProtectedRoute>
                      <Eval />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/voice"
                  element={
                    <ProtectedRoute>
                      <VoiceAssistant />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/markdown-to-pdf"
                  element={
                    <ProtectedRoute>
                      <MarkdownToPdf />
                    </ProtectedRoute>
                  }
                />
                <Route path="*" element={<Navigate to="/sources" replace />} />
              </Routes>
            </LlmSessionProvider>
          </AuthProvider>
        </BrowserRouter>
      </ToastProvider>
    </ThemeProvider>
  );
}
