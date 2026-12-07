import { useEffect, useState, type ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { getStoredToken, TOKEN_CHANGED_EVENT } from "./api/client";
import { setStoredUser } from "./lib/auth";
import { IngestPage } from "./pages/IngestPage";
import { LandingAuthPage } from "./pages/LandingAuthPage";
import { OAuthCallbackPage } from "./pages/OAuthCallbackPage";
import { WorkspacePage } from "./pages/WorkspacePage";

function ProtectedRoute({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => getStoredToken());

  useEffect(() => {
    const syncToken = () => {
      const current = getStoredToken();
      setToken(current);
      if (!current) setStoredUser(null);
    };
    window.addEventListener(TOKEN_CHANGED_EVENT, syncToken);
    return () => window.removeEventListener(TOKEN_CHANGED_EVENT, syncToken);
  }, []);

  if (!token) {
    return <Navigate to="/" replace />;
  }
  return <>{children}</>;
}

export function App() {
  return (
    <Routes>
      <Route path="/" element={<LandingAuthPage />} />
      <Route path="/oauth/callback" element={<OAuthCallbackPage />} />
      <Route
        path="/ingest"
        element={
          <ProtectedRoute>
            <IngestPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/workspace/:repoId"
        element={
          <ProtectedRoute>
            <WorkspacePage />
          </ProtectedRoute>
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default App;
