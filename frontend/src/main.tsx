import { StrictMode } from "react"
import { createRoot } from "react-dom/client"

import "./index.css"
import App from "./App.tsx"
import { ThemeProvider } from "@/components/theme-provider.tsx"
import { keycloak } from "@/lib/auth"

const root = createRoot(document.getElementById("root")!)

// Login redirects to Keycloak; if it is unreachable the browser would only show its own
// error page, so check first (no-cors: only "reachable or not" is needed).
// checkLoginIframe off: the session-check iframe needs third-party cookies, which browsers block.
const realmUrl = `${import.meta.env.VITE_KEYCLOAK_URL}/realms/${import.meta.env.VITE_KEYCLOAK_REALM}`
fetch(realmUrl, { mode: "no-cors" })
  .then(() =>
    keycloak.init({
      onLoad: "login-required",
      pkceMethod: "S256",
      checkLoginIframe: false,
    })
  )
  .then(() =>
    root.render(
      <StrictMode>
        <ThemeProvider defaultTheme="dark">
          <App />
        </ThemeProvider>
      </StrictMode>
    )
  )
  .catch(() =>
    root.render(
      <ThemeProvider defaultTheme="dark">
        <div className="flex h-svh flex-col items-center justify-center gap-2 p-4 text-center text-sm">
          <p className="font-medium">Cannot reach the login server.</p>
          <p className="text-muted-foreground">
            Check that Keycloak is running at{" "}
            {import.meta.env.VITE_KEYCLOAK_URL} and that the browser can reach
            it, then reload.
          </p>
        </div>
      </ThemeProvider>
    )
  )
