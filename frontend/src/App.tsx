import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { LanguageProvider } from "./i18n/i18n";
import { PadPage } from "./pages/PadPage";
import { TwinPage } from "./pages/TwinPage";

export default function App() {
  return (
    <LanguageProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Navigate to="/twin" replace />} />
          <Route path="/twin" element={<TwinPage />} />
          <Route path="/pad" element={<PadPage />} />
        </Routes>
      </BrowserRouter>
    </LanguageProvider>
  );
}
