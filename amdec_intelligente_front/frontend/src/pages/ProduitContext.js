/**
 * ProduitContext — Contexte global de sélection produit
 *
 * Le produit est choisi UNE SEULE FOIS dans Agent 1.
 * Il est automatiquement propagé à tous les autres agents.
 * Chaque agent lit le produit actif depuis ce contexte.
 *
 * Usage dans un composant :
 *   const { produitActif, setProduitActif } = useProduit();
 *
 * Structure de produitActif :
 *   {
 *     id: number,
 *     numero_affichage: number,
 *     nom_produit: string,
 *     famille: string,
 *     statut: string,
 *     amdec_importee: boolean,
 *     has_amdec_config: boolean,
 *     modele: object,        // modèle complet Agent 1
 *     amdec_config: object,  // config AMDEC du produit
 *   }
 */

import React, { createContext, useContext, useState, useEffect } from "react";

const ProduitContext = createContext(null);

const STORAGE_KEY = "amdec_produit_actif_id";

export function ProduitProvider({ children }) {
  const [produitActif, setProduitActifState] = useState(null);
  const [chargement,   setChargement]         = useState(false);

  const API = process.env.REACT_APP_API_URL || "http://localhost:8000";

  // Restaurer le produit actif depuis sessionStorage au rechargement
  useEffect(() => {
    const savedId = sessionStorage.getItem(STORAGE_KEY);
    if (savedId) {
      chargerProduit(parseInt(savedId));
    }
  }, []);

  const chargerProduit = async (id) => {
    if (!id) return;
    setChargement(true);
    try {
      const data = await fetch(`${API}/api/agent1/${id}`).then(r => r.json());
      if (data && data.id) {
        const produit = {
          id:               data.id,
          numero_affichage: data.numero_affichage || data.id,
          nom_produit:      data.nom_produit,
          famille:          data.famille,
          statut:           data.statut,
          source:           data.source,
          amdec_importee:   data.modele?.amdec_importee || false,
          has_amdec_config: !!(data.amdec_config?.parametres?.length && data.amdec_config?.formule),
          modele:           data.modele || {},
          amdec_config:     data.amdec_config || {},
        };
        setProduitActifState(produit);
        sessionStorage.setItem(STORAGE_KEY, String(id));
      }
    } catch (e) {
      console.error("Erreur chargement produit:", e);
    } finally {
      setChargement(false);
    }
  };

  const setProduitActif = (produitOuId) => {
    if (!produitOuId) {
      setProduitActifState(null);
      sessionStorage.removeItem(STORAGE_KEY);
      return;
    }
    if (typeof produitOuId === "number" || typeof produitOuId === "string") {
      chargerProduit(parseInt(produitOuId));
    } else {
      // Objet produit direct
      setProduitActifState(produitOuId);
      if (produitOuId.id) sessionStorage.setItem(STORAGE_KEY, String(produitOuId.id));
    }
  };

  const clearProduit = () => {
    setProduitActifState(null);
    sessionStorage.removeItem(STORAGE_KEY);
  };

  return (
    <ProduitContext.Provider value={{ produitActif, setProduitActif, clearProduit, chargement }}>
      {children}
    </ProduitContext.Provider>
  );
}

export function useProduit() {
  const ctx = useContext(ProduitContext);
  if (!ctx) throw new Error("useProduit doit être utilisé dans ProduitProvider");
  return ctx;
}

export default ProduitContext;
