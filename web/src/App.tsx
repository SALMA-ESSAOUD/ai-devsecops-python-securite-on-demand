import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import ChatWidget from "./components/ChatWidget";
import Connexion from "./pages/Connexion";
import Dashboard from "./pages/Dashboard";
import Inscription from "./pages/Inscription";
import MFA from "./pages/MFA";
import Profil from "./pages/Profil";
import Reinitialisation from "./pages/Reinitialisation";
import ReinitialisationConfirmer from "./pages/ReinitialisationConfirmer";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Navigate to="/connexion" replace />} />
        <Route path="/inscription" element={<Inscription />} />
        <Route path="/connexion" element={<Connexion />} />
        <Route path="/profil" element={<Profil />} />
        <Route path="/mfa" element={<MFA />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/reinitialisation" element={<Reinitialisation />} />
        <Route
          path="/reinitialisation/confirmer"
          element={<ReinitialisationConfirmer />}
        />
      </Routes>
      {localStorage.getItem("access_token") && <ChatWidget />}
    </BrowserRouter>
  );
}
