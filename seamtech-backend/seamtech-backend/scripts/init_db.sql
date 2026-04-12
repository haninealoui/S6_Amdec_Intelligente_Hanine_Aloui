-- ============================================================
-- SEAMTECH AMDEC — Initialisation PostgreSQL
-- Exécuter en tant que superuser postgres
-- ============================================================

-- 1. Créer l'utilisateur
CREATE USER seamtech_user WITH PASSWORD 'seamtech_pass_2025';

-- 2. Créer la base de données
CREATE DATABASE seamtech_amdec OWNER seamtech_user;

-- 3. Accorder les droits
GRANT ALL PRIVILEGES ON DATABASE seamtech_amdec TO seamtech_user;

-- Se connecter à la base
\c seamtech_amdec

-- Accorder les droits sur le schéma public
GRANT ALL ON SCHEMA public TO seamtech_user;

-- ============================================================
-- Les tables sont créées automatiquement par SQLAlchemy
-- au démarrage de l'application (create_tables()).
-- Ce script crée uniquement l'utilisateur et la base.
-- ============================================================

-- Vérification
SELECT 'Base seamtech_amdec créée avec succès' AS message;
