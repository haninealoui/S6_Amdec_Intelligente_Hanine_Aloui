/**
 * ProduitSelector — Barre de sélection produit affichée dans tous les agents.
 * Le produit est choisi UNE SEULE FOIS et propagé à tous les agents.
 */

import React, { useState, useEffect } from "react";
import { useProduit } from "./ProduitContext";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";

export default function ProduitSelector({ agentNom = "" }) {
  const { produitActif, setProduitActif, clearProduit, chargement } = useProduit();
  const [liste, setListe] = useState([]);
  const [ouvert, setOuvert] = useState(false);

  useEffect(() => {
    chargerListe();
  }, []);

  const chargerListe = async () => {
    try {
      const data = await fetch(`${API}/api/agent1/`).then(r => r.json());
      setListe(Array.isArray(data) ? data : []);
    } catch {}
  };

  if (liste.length === 0 && !produitActif) return null;

  return (
    <div style={{
      display: "flex", alignItems: "center", gap: 10,
      padding: "8px 14px",
      background: produitActif ? "#eaf2fb" : "#fef9e7",
      borderBottom: `2px solid ${produitActif ? "var(--primary-light, #2980b9)" : "#f1c40f"}`,
      fontSize: 13,
    }}>

      {/* Label */}
      <span style={{ color: "var(--text-light)", fontWeight: 500, whiteSpace: "nowrap" }}>
        Produit actif :
      </span>

      {/* Produit affiché ou sélecteur */}
      {produitActif ? (
        <>
          <span style={{ fontWeight: 700, color: "var(--primary)" }}>
            {produitActif.nom_produit}
          </span>
          <span style={{ color: "var(--text-light)", fontSize: 11 }}>
            (Produit {produitActif.numero_affichage || produitActif.id})
          </span>
          {produitActif.amdec_importee && (
            <span className="badge badge-orange" style={{ fontSize: 10 }}>AMDEC importée</span>
          )}
          {produitActif.has_amdec_config && (
            <span className="badge badge-blue" style={{ fontSize: 10 }}>
              Config: {produitActif.amdec_config?.formule}
            </span>
          )}
          {/* Bouton changer */}
          <button
            className="btn btn-outline btn-sm"
            style={{ marginLeft: "auto", fontSize: 11, padding: "2px 10px" }}
            onClick={() => setOuvert(o => !o)}
          >
            Changer
          </button>
          <button
            className="btn btn-sm"
            style={{ background: "#fde8e8", color: "var(--danger)", fontSize: 11, padding: "2px 8px" }}
            onClick={clearProduit}
          >
            x
          </button>
        </>
      ) : (
        <>
          <span style={{ color: "#b7950b", fontSize: 12 }}>
            Aucun produit sélectionné — choisissez le produit à analyser
          </span>
          <button
            className="btn btn-sm"
            style={{ background: "#f1c40f", color: "#333", fontWeight: 600, fontSize: 11, padding: "3px 12px" }}
            onClick={() => setOuvert(o => !o)}
          >
            Choisir le produit
          </button>
        </>
      )}

      {/* Dropdown sélection */}
      {ouvert && (
        <div style={{
          position: "absolute", top: "100%", left: 0, right: 0,
          background: "white", zIndex: 1000,
          boxShadow: "0 4px 20px rgba(0,0,0,0.15)",
          borderTop: "2px solid var(--primary)",
          maxHeight: 400, overflowY: "auto",
        }}>
          <div style={{ padding: "8px 14px", background: "#f8f9fa", borderBottom: "1px solid var(--border)", fontSize: 12, color: "var(--text-light)" }}>
            Sélectionnez le produit — il sera actif dans tous les agents
          </div>
          {chargement ? (
            <div style={{ padding: 16, textAlign: "center", color: "var(--text-light)" }}>Chargement...</div>
          ) : liste.length === 0 ? (
            <div style={{ padding: 16, textAlign: "center", color: "var(--text-light)" }}>
              Aucun produit disponible — créez d'abord un produit dans Agent 1.
            </div>
          ) : (
            liste.map(pp => (
              <div
                key={pp.id}
                onClick={() => { setProduitActif(pp.id); setOuvert(false); chargerListe(); }}
                style={{
                  padding: "10px 16px",
                  cursor: "pointer",
                  borderBottom: "1px solid var(--border)",
                  background: produitActif?.id === pp.id ? "#eaf2fb" : "white",
                  display: "flex", alignItems: "center", gap: 10,
                }}
                onMouseEnter={e => e.currentTarget.style.background = "#f0f7ff"}
                onMouseLeave={e => e.currentTarget.style.background = produitActif?.id === pp.id ? "#eaf2fb" : "white"}
              >
                <span style={{ fontWeight: 600, color: "#1a2e3b", minWidth: 90, fontSize: 12 }}>
                  Produit {pp.numero_affichage || pp.id}
                </span>
                <span style={{ fontWeight: 700, color: "var(--primary)", flex: 1 }}>
                  {pp.nom_produit}
                </span>
                {pp.famille && <span style={{ fontSize: 11, color: "var(--text-light)" }}>{pp.famille}</span>}
                <div style={{ display: "flex", gap: 4, alignItems: "center" }}>
                  {pp.amdec_importee && (
                    <span className="badge badge-orange" style={{ fontSize: 9 }}>AMDEC</span>
                  )}
                  {pp.has_amdec_config ? (
                    <span className="badge badge-blue" style={{ fontSize: 9 }}>Config</span>
                  ) : (
                    <span style={{ fontSize: 9, color: "#b7950b" }}>Sans config</span>
                  )}
                  <span style={{ fontSize: 10, color: "var(--text-light)" }}>
                    {pp.nb_operations} ops | {pp.nb_ctq} CTQ
                  </span>
                </div>
                {produitActif?.id === pp.id && (
                  <span style={{ fontSize: 10, color: "var(--primary)", fontWeight: 700 }}>Actif</span>
                )}
              </div>
            ))
          )}
          <div style={{ padding: "8px 14px" }}>
            <button className="btn btn-outline btn-sm" style={{ fontSize: 11 }}
              onClick={() => { clearProduit(); setOuvert(false); }}>
              Désélectionner
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
