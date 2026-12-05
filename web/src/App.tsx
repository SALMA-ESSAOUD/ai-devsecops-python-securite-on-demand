import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import ChatWidget from "./components/ChatWidget";
import Connexion from "./pages/Connexion";
import Dashboard from "./pages/Dashboard";
import Inscription from "./pages/Inscription";
import MFA from "./pages/MFA";
import Profil from "./pages/Profil";
import Reinitialisation from "./pages/Reinitialisation";
import ReinitialisationConfirmer from "./pages/ReinitialisationConfirmer";
import AdminMission from "./missions/pages/AdminMission";
import AdminMissions from "./missions/pages/AdminMissions";
import Catalogue from "./missions/pages/Catalogue";
import Commander from "./missions/pages/Commander";
import MesMissions from "./missions/pages/MesMissions";
import SuiviMission from "./missions/pages/SuiviMission";
import PaiementPage from "./payments/PaiementPage";
import MesRecus from "./payments/MesRecus";
import DetailRecu from "./payments/DetailRecu";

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
        {/* Module catalogue, missions et rapports (P3) */}
        <Route path="/catalogue" element={<Catalogue />} />
        <Route path="/commander/:offreId" element={<Commander />} />
        <Route path="/missions" element={<MesMissions />} />
        <Route path="/missions/:id" element={<SuiviMission />} />
        <Route path="/admin/missions" element={<AdminMissions />} />
        <Route path="/admin/missions/:id" element={<AdminMission />} />
        {/* Module paiements (P2) */}
        <Route path="/paiement/:commandeId" element={<PaiementPage />} />
        <Route path="/recus" element={<MesRecus />} />
        <Route path="/recus/:id" element={<DetailRecu />} />
      </Routes>
      {localStorage.getItem("access") && <ChatWidget />}
    </BrowserRouter>
  );
}
