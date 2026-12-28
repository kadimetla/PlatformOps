import { StrictMode, useCallback, useState } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import ConfirmLogin from "./components/ConfirmLogin";

// The emailed link opens /login#token=...; everything else is the app.
function Root() {
  const [showApp, setShowApp] = useState(() => window.location.pathname !== "/login");
  const onSignedIn = useCallback(() => {
    window.history.replaceState(null, "", "/");
    setShowApp(true);
  }, []);
  return showApp ? <App /> : <ConfirmLogin onSignedIn={onSignedIn} />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Root />
  </StrictMode>
);
