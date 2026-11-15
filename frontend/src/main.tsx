import { StrictMode } from "react"
import { createRoot } from "react-dom/client"

import "./index.css"
import App from "./App.tsx"
import { ThemeProvider } from "@/components/theme-provider.tsx"
import { keycloak } from "@/lib/auth"

// checkLoginIframe off: the session-check iframe needs third-party cookies, which browsers block.
keycloak
  .init({ onLoad: "login-required", pkceMethod: "S256", checkLoginIframe: false })
  .then(() =>
    createRoot(document.getElementById("root")!).render(
      <StrictMode>
        <ThemeProvider defaultTheme="dark">
          <App />
        </ThemeProvider>
      </StrictMode>
    )
  )
