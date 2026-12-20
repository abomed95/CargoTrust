# Résultats de l'évaluation — données SYNTHÉTIQUES

> **Avertissement.** Tous les chiffres ci-dessous sont obtenus sur un jeu de données **entièrement synthétique**, généré par nos propres scripts (graine fixe). Ils mesurent la cohérence du prototype avec les scénarios que nous avons simulés, **pas** sa performance en conditions réelles. Un générateur et un détecteur écrits par la même équipe partagent les mêmes hypothèses : ces résultats sont donc optimistes par construction.

*Fichier généré automatiquement par `eval/run_eval.py` le 2026-12-19T18:32:00.*

## Jeu de données

- 70 documents : 35 authentiques, 35 falsifiés (7 types de falsification).
- Types : factures, connaissements (B/L), déclarations VGM, bons à délivrer (e-DO), avec ou sans e-mail `.eml`.
- Bruit réaliste dans les authentiques : fournisseur nouveau (absent du registre), visa ajouté par mise à jour incrémentale, document numérisé (image), fournisseur sans DKIM/DMARC, envoi via une plateforme (Return-Path différent).

## Matrice de confusion (seuil d'alerte : score ≥ 30, soit niveau « moyen » ou « élevé »)

| | Signalé | Non signalé |
|---|---|---|
| **Falsifié** | 32 (vrais positifs) | 3 (manqués) |
| **Authentique** | 0 (faux positifs) | 35 (vrais négatifs) |

- Taux de détection : **91 %**
- Taux de faux positifs : **0 %**
- Précision : 100 %
- Temps moyen d'analyse : 5.7 ms par document

## Détection par type de falsification

| Type | n | Détectés | Taux | Score moyen | Signaux principaux |
|---|---|---|---|---|---|
| Compte bancaire modifié dans le PDF | 5 | 5 | 100 % | 85.7 | `OVERLAY_PATCH_WITH_TEXT`, `BANK_ACCOUNT_CHANGED`, `LANG_BEC_PATTERN` |
| Document entièrement recréé proprement | 5 | 3 | 60 % | 29.2 | `BANK_ACCOUNT_CHANGED`, `EMAIL_RETURNPATH_MISMATCH`, `EMAIL_WEAK_AUTH` |
| Totaux incohérents | 5 | 4 | 80 % | 41.0 | `INVOICE_TOTAL_MISMATCH`, `INVOICE_LINE_MISMATCH`, `INVOICE_TAX_MISMATCH` |
| Révision incrémentale ajoutée après coup | 5 | 5 | 100 % | 52.2 | `META_MODIFIED_AFTER_CREATION`, `PDF_INCREMENTAL_UPDATE`, `META_EDITOR_TOOL` |
| Clé de conteneur ISO 6346 invalide | 5 | 5 | 100 % | 45.0 | `ISO6346_BAD_CHECK_DIGIT` |
| E-mail depuis un domaine sosie, DMARC en échec | 5 | 5 | 100 % | 98.9 | `DOMAIN_LOOKALIKE`, `EMAIL_DMARC_FAIL`, `LANG_BEC_PATTERN` |
| Rectangle blanc et montant remplacé | 5 | 5 | 100 % | 93.8 | `OVERLAY_HIDDEN_TEXT`, `INVOICE_TOTAL_MISMATCH`, `OVERLAY_PATCH_WITH_TEXT` |

Détail par sous-type :

- **Compte bancaire modifié dans le PDF** — basic : 3/3; sophisticated : 2/2
- **Document entièrement recréé proprement** — 7a_new_iban : 3/3; 7b_consistent_inflation : 0/2
- **Totaux incohérents** — line : 2/2; tax : 0/1; total : 2/2
- **Révision incrémentale ajoutée après coup** — editor_visible : 3/3; no_editor_trace : 2/2
- **Clé de conteneur ISO 6346 invalide** — bl : 2/2; edo : 1/1; invoice : 1/1; vgm : 1/1
- **E-mail depuis un domaine sosie, DMARC en échec** — hyphen_removed : 1/1; idn_homoglyph : 1/1; letter_dropped : 1/1; rn_for_m : 1/1; tld_swap : 1/1
- **Rectangle blanc et montant remplacé** — helv : 4/4; tiro : 1/1

## Contribution de chaque famille de contrôles (ablation)

On recalcule le score en ne gardant que les constats d'une famille de modules.

| Famille | Compte bancaire modifié dans le PDF | Document entièrement recréé proprement | Totaux incohérents | Révision incrémentale ajoutée après coup | Clé de conteneur ISO 6346 invalide | E-mail depuis un domaine sosie, DMARC en échec | Rectangle blanc et montant remplacé | Détection | Faux positifs |
|---|---|---|---|---|---|---|---|---|---|
| forensique PDF seule | 5/5 | 0/5 | 0/5 | 5/5 | 0/5 | 0/5 | 5/5 | 43 % | 0 % |
| contrôles métier seuls (validateurs + registre) | 5/5 | 3/5 | 4/5 | 0/5 | 5/5 | 5/5 | 5/5 | 77 % | 0 % |
| e-mail seul (en-têtes + langage) | 3/5 | 0/5 | 0/5 | 0/5 | 0/5 | 5/5 | 0/5 | 23 % | 0 % |
| tous les modules | 5/5 | 3/5 | 4/5 | 5/5 | 5/5 | 5/5 | 5/5 | 91 % | 0 % |

Lecture : la forensique PDF seule ne voit pas un document **entièrement recréé** ; seuls les contrôles métier (registre fournisseurs, validateurs) peuvent le détecter, et seulement s'il contient une incohérence métier (nouvel IBAN, total faux…).

## Analyse du seuil

| Seuil | Détection | Faux positifs | Précision | F1 |
|---|---|---|---|---|
| 0 | 100 % | 100 % | 50 % | 0.667 |
| 10 | 94 % | 23 % | 80 % | 0.869 |
| 20 | 94 % | 0 % | 100 % | 0.971 |
| 30 | 91 % | 0 % | 100 % | 0.955 |
| 40 | 91 % | 0 % | 100 % | 0.955 |
| 50 | 57 % | 0 % | 100 % | 0.727 |
| 60 | 43 % | 0 % | 100 % | 0.6 |
| 70 | 40 % | 0 % | 100 % | 0.571 |
| 80 | 40 % | 0 % | 100 % | 0.571 |
| 90 | 34 % | 0 % | 100 % | 0.511 |
| 100 | 0 % | 0 % | n/a | 0.0 |

## Échecs documentés

### Falsifications non signalées

- `SYNTHETIQUE_F5_inconsistent_totals_03_invoice` (score 25.0) — Taxe gonflée, total recalculé (SYNTHÉTIQUE) — signaux : `INVOICE_TAX_MISMATCH`
- `SYNTHETIQUE_F7_clean_recreation_04_invoice` (score 0.0) — Facture recréée avec des quantités gonflées, arithmétique cohérente, coordonnées inchangées (SYNTHÉTIQUE) — signaux : aucun signal
- `SYNTHETIQUE_F7_clean_recreation_05_invoice` (score 0.0) — Facture recréée avec des quantités gonflées, arithmétique cohérente, coordonnées inchangées (SYNTHÉTIQUE) — signaux : aucun signal

Aucun faux positif au seuil retenu **sur ce jeu synthétique** — ce chiffre ne doit pas être extrapolé : de vrais documents présenteront des gabarits, des outils et des pratiques bien plus variés.

### Authentiques présentant des signaux faibles (sous le seuil)

- `SYNTHETIQUE_G003_invoice_sabeen` (legit_incremental_stamp, score 19.0) — META_MODIFIED_AFTER_CREATION, PDF_INCREMENTAL_ANNOTATION
- `SYNTHETIQUE_G006_invoice_qorrax` (esp_return_path, score 10.0) — EMAIL_RETURNPATH_MISMATCH
- `SYNTHETIQUE_G014_invoice_qorrax` (esp_return_path, score 10.0) — EMAIL_RETURNPATH_MISMATCH
- `SYNTHETIQUE_G018_invoice_tessaly` (new_supplier_not_in_registry, score 10.0) — SUPPLIER_UNKNOWN
- `SYNTHETIQUE_G019_invoice_tessaly` (new_supplier_not_in_registry, score 10.0) — SUPPLIER_UNKNOWN
- `SYNTHETIQUE_G020_invoice_tessaly` (new_supplier_not_in_registry, score 10.0) — SUPPLIER_UNKNOWN
- `SYNTHETIQUE_G022_bl_varenko` (legit_incremental_stamp, score 19.0) — META_MODIFIED_AFTER_CREATION, PDF_INCREMENTAL_ANNOTATION
- `SYNTHETIQUE_G028_vgm_qorrax` (scanned, score 10.0) — PAGE_IMAGE_ONLY

## Ce que ces résultats ne montrent pas

- La robustesse face à de vrais gabarits de documents (ERP, armateurs, banques de Djibouti).
- La performance sur des documents numérisés (pas d'OCR dans ce prototype).
- La résistance à un attaquant qui connaît les contrôles (il recréera un document propre).
- Le taux de faux positifs réel, qui dépendra fortement de la qualité du registre fournisseurs.

Voir `docs/limits.md` pour l'analyse complète des limites.
