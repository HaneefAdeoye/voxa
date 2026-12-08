import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { App } from "./App";
import { ToastProvider } from "./components/Toasts";
import { Home } from "./pages/Home";
import { Voices } from "./pages/Voices";
import { Studio } from "./pages/Studio";
import { History } from "./pages/History";
import { Settings } from "./pages/Settings";
import "./styles.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <ToastProvider>
        <Routes>
          <Route element={<App />}>
            <Route index element={<Home />} />
            <Route path="voices" element={<Voices />} />
            <Route path="studio" element={<Studio />} />
            <Route path="history" element={<History />} />
            <Route path="settings" element={<Settings />} />
            <Route path="*" element={<Home />} />
          </Route>
        </Routes>
      </ToastProvider>
    </BrowserRouter>
  </StrictMode>,
);
