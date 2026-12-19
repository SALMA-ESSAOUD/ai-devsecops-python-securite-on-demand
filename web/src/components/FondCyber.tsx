/**
 * Fond animé en 3D : un globe-réseau qui tourne (Internet et les systèmes
 * des clients), des paquets qui circulent sur les liaisons, et des menaces
 * (points rouges) détectées puis neutralisées (elles passent au vert).
 * Un sol en grille défile en perspective, façon salle de supervision (SOC).
 *
 * Canvas 2D avec projection perspective maison : aucune dépendance ajoutée.
 * Décoratif uniquement (aria-hidden), en pause quand l'onglet est caché, et
 * figé si l'utilisateur a demandé à réduire les animations.
 */

import { useEffect, useRef } from "react";

interface Point3D {
  x: number;
  y: number;
  z: number;
}

interface Paquet {
  lien: number;
  t: number;
  vitesse: number;
}

interface Menace {
  noeud: number;
  age: number;
}

const NB_NOEUDS = 180;
const DISTANCE_LIEN = 0.42;
const NB_PAQUETS = 26;
const DUREE_MENACE = 260; // en images (~4 s à 60 i/s)

// Répartition régulière des points sur une sphère (spirale de Fibonacci).
function sphereFibonacci(n: number): Point3D[] {
  const points: Point3D[] = [];
  const angleOr = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < n; i++) {
    const y = 1 - (i / (n - 1)) * 2;
    const rayon = Math.sqrt(1 - y * y);
    const theta = angleOr * i;
    points.push({ x: Math.cos(theta) * rayon, y, z: Math.sin(theta) * rayon });
  }
  return points;
}

function liensProches(points: Point3D[]): [number, number][] {
  const liens: [number, number][] = [];
  for (let i = 0; i < points.length; i++) {
    for (let j = i + 1; j < points.length; j++) {
      const dx = points[i].x - points[j].x;
      const dy = points[i].y - points[j].y;
      const dz = points[i].z - points[j].z;
      if (dx * dx + dy * dy + dz * dz < DISTANCE_LIEN * DISTANCE_LIEN) {
        liens.push([i, j]);
      }
    }
  }
  return liens;
}

export default function FondCyber() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    const reduit = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const noeuds = sphereFibonacci(NB_NOEUDS);
    const liens = liensProches(noeuds);
    const paquets: Paquet[] = Array.from({ length: NB_PAQUETS }, () => ({
      lien: Math.floor(Math.random() * liens.length),
      t: Math.random(),
      vitesse: 0.004 + Math.random() * 0.01,
    }));
    const menaces: Menace[] = [];

    let largeur = 0;
    let hauteur = 0;
    let ratio = 1;
    let angleY = 0.6;
    const angleX = -0.35;
    let sourisX = 0;
    let sourisY = 0;
    let decalageGrille = 0;
    let image = 0;
    let animation = 0;

    function redimensionner() {
      ratio = Math.min(window.devicePixelRatio || 1, 2);
      largeur = window.innerWidth;
      hauteur = window.innerHeight;
      canvas!.width = Math.floor(largeur * ratio);
      canvas!.height = Math.floor(hauteur * ratio);
      canvas!.style.width = `${largeur}px`;
      canvas!.style.height = `${hauteur}px`;
      ctx!.setTransform(ratio, 0, 0, ratio, 0, 0);
    }

    function suivreSouris(e: PointerEvent) {
      sourisX = (e.clientX / largeur - 0.5) * 2;
      sourisY = (e.clientY / hauteur - 0.5) * 2;
    }

    // Rotation autour de Y puis de X, puis projection en perspective.
    function projeter(p: Point3D, cx: number, cy: number, rayon: number) {
      const cosY = Math.cos(angleY);
      const sinY = Math.sin(angleY);
      const cosX = Math.cos(angleX + sourisY * 0.15);
      const sinX = Math.sin(angleX + sourisY * 0.15);
      const x1 = p.x * cosY - p.z * sinY;
      const z1 = p.x * sinY + p.z * cosY;
      const y2 = p.y * cosX - z1 * sinX;
      const z2 = p.y * sinX + z1 * cosX;
      const distance = 2.6;
      const echelle = distance / (distance + z2);
      return {
        x: cx + x1 * rayon * echelle,
        y: cy + y2 * rayon * echelle,
        z: z2,
        echelle,
      };
    }

    function dessinerGrille() {
      // Sol en perspective qui défile vers l'observateur.
      const horizon = hauteur * 0.62;
      const fuiteX = largeur * 0.5 + sourisX * 40;
      ctx!.save();
      const degrade = ctx!.createLinearGradient(0, horizon, 0, hauteur);
      degrade.addColorStop(0, "rgba(34, 211, 238, 0)");
      degrade.addColorStop(1, "rgba(34, 211, 238, 0.22)");
      ctx!.strokeStyle = degrade;
      ctx!.lineWidth = 1;
      for (let i = -14; i <= 14; i++) {
        ctx!.beginPath();
        ctx!.moveTo(fuiteX, horizon);
        ctx!.lineTo(fuiteX + i * (largeur / 9), hauteur);
        ctx!.stroke();
      }
      for (let k = 0; k < 14; k++) {
        const t = ((k + decalageGrille) % 14) / 14;
        const y = horizon + (hauteur - horizon) * t * t;
        ctx!.globalAlpha = t * 0.9;
        ctx!.beginPath();
        ctx!.moveTo(0, y);
        ctx!.lineTo(largeur, y);
        ctx!.stroke();
      }
      ctx!.restore();
    }

    function dessiner() {
      ctx!.clearRect(0, 0, largeur, hauteur);
      dessinerGrille();

      const etroit = largeur < 900;
      const cx = etroit ? largeur * 0.5 : largeur * 0.74 + sourisX * 18;
      const cy = hauteur * (etroit ? 0.32 : 0.42) + sourisY * 12;
      const rayon = Math.min(largeur, hauteur) * (etroit ? 0.3 : 0.32);

      // Halo derrière le globe.
      const halo = ctx!.createRadialGradient(cx, cy, rayon * 0.2, cx, cy, rayon * 1.5);
      halo.addColorStop(0, "rgba(34, 211, 238, 0.10)");
      halo.addColorStop(1, "rgba(34, 211, 238, 0)");
      ctx!.fillStyle = halo;
      ctx!.beginPath();
      ctx!.arc(cx, cy, rayon * 1.5, 0, Math.PI * 2);
      ctx!.fill();

      const proj = noeuds.map((n) => projeter(n, cx, cy, rayon));

      // Liaisons : plus lumineuses à l'avant du globe.
      ctx!.lineWidth = 0.8;
      for (const [a, b] of liens) {
        const profondeur = (2 - (proj[a].z + proj[b].z)) / 4; // 0 (arrière) → 1 (avant)
        ctx!.strokeStyle = `rgba(56, 189, 248, ${0.04 + profondeur * 0.22})`;
        ctx!.beginPath();
        ctx!.moveTo(proj[a].x, proj[a].y);
        ctx!.lineTo(proj[b].x, proj[b].y);
        ctx!.stroke();
      }

      // Paquets de données qui circulent sur les liaisons.
      for (const p of paquets) {
        const [a, b] = liens[p.lien];
        const x = proj[a].x + (proj[b].x - proj[a].x) * p.t;
        const y = proj[a].y + (proj[b].y - proj[a].y) * p.t;
        const avant = (2 - (proj[a].z + proj[b].z)) / 4;
        ctx!.fillStyle = `rgba(52, 211, 153, ${0.35 + avant * 0.6})`;
        ctx!.beginPath();
        ctx!.arc(x, y, 1.6 + avant * 1.4, 0, Math.PI * 2);
        ctx!.fill();
      }

      // Nœuds du réseau.
      for (let i = 0; i < proj.length; i++) {
        const p = proj[i];
        const avant = (1 - p.z) / 2;
        ctx!.fillStyle = `rgba(165, 243, 252, ${0.25 + avant * 0.75})`;
        ctx!.beginPath();
        ctx!.arc(p.x, p.y, 0.8 + avant * 1.8 * p.echelle, 0, Math.PI * 2);
        ctx!.fill();
      }

      // Menaces : rouge qui pulse (détectée), puis vert (neutralisée).
      for (const m of menaces) {
        const p = proj[m.noeud];
        const progression = m.age / DUREE_MENACE;
        const neutralisee = progression > 0.55;
        const onde = (m.age % 50) / 50;
        const couleur = neutralisee ? "52, 211, 153" : "244, 63, 94";
        const opacite = neutralisee ? 1 - (progression - 0.55) / 0.45 : 1;
        ctx!.strokeStyle = `rgba(${couleur}, ${(1 - onde) * 0.8 * opacite})`;
        ctx!.lineWidth = 1.5;
        ctx!.beginPath();
        ctx!.arc(p.x, p.y, 4 + onde * 22, 0, Math.PI * 2);
        ctx!.stroke();
        ctx!.fillStyle = `rgba(${couleur}, ${opacite})`;
        ctx!.beginPath();
        ctx!.arc(p.x, p.y, 3.2, 0, Math.PI * 2);
        ctx!.fill();
      }
    }

    function avancer() {
      angleY += 0.0022 + sourisX * 0.0012;
      decalageGrille = (decalageGrille + 0.035) % 14;
      for (const p of paquets) {
        p.t += p.vitesse;
        if (p.t >= 1) {
          p.t = 0;
          p.lien = Math.floor(Math.random() * liens.length);
        }
      }
      for (const m of menaces) m.age += 1;
      while (menaces.length && menaces[0].age > DUREE_MENACE) menaces.shift();
      image += 1;
      if (image % 140 === 0 && menaces.length < 4) {
        menaces.push({ noeud: Math.floor(Math.random() * noeuds.length), age: 0 });
      }
    }

    function boucle() {
      avancer();
      dessiner();
      animation = requestAnimationFrame(boucle);
    }

    redimensionner();
    window.addEventListener("resize", redimensionner);
    if (reduit) {
      dessiner();
    } else {
      window.addEventListener("pointermove", suivreSouris);
      animation = requestAnimationFrame(boucle);
    }

    return () => {
      cancelAnimationFrame(animation);
      window.removeEventListener("resize", redimensionner);
      window.removeEventListener("pointermove", suivreSouris);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      style={{ position: "fixed", inset: 0, zIndex: -1, pointerEvents: "none" }}
    />
  );
}
