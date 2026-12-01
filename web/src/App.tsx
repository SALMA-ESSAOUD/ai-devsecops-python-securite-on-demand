import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import Connexion from "./pages/Connexion";
import Inscription from "./pages/Inscription";
import Profil from "./pages/Profil";
import Reinitialisation from "./pages/Reinitialisation";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Navigate to="/connexion" replace />} />
        <Route path="/inscription" element={<Inscription />} />
        <Route path="/connexion" element={<Connexion />} />
        <Route path="/profil" element={<Profil />} />
        <Route path="/reinitialisation" element={<Reinitialisation />} />
      </Routes>
    </BrowserRouter>
  );
}
