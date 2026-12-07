import { useEffect } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { setStoredToken } from "../api/client";
import { setOAuthError, setStoredUser } from "../lib/auth";

export function OAuthCallbackPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const token = params.get("token");
  const username = params.get("username");
  const email = params.get("email");
  const oauthError = params.get("error");

  useEffect(() => {
    if (oauthError) {
      setOAuthError(oauthError);
      navigate("/", { replace: true });
      return;
    }
    if (token) {
      setStoredToken(token);
      setStoredUser(username || email || "oauth-user");
      setOAuthError(null);
      navigate("/ingest", { replace: true });
      return;
    }
    setOAuthError("OAuth sign-in returned no token.");
    navigate("/", { replace: true });
  }, [token, username, email, oauthError, navigate]);

  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-3 bg-app text-ink">
      <Loader2 size={24} className="animate-spin text-brand" />
      <p className="text-sm text-muted">Completing sign-in...</p>
    </div>
  );
}
