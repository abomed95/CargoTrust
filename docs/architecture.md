# Architecture technique de CargoTrust

## 1. Vue d'ensemble

CargoTrust est une bibliothèque Python accompagnée de trois interfaces : une CLI, une application Streamlit et un appel de fonction (`cargotrust.analyzer.analyze`). L'analyse est **déterministe et hors ligne**. Aucune IA n'intervient dans la décision.

```
          PDF (facture, B/L, VGM, e-DO)            .eml (optionnel)
                    │                                    │
                    ▼                                    ▼
         ┌─────────────────────┐              ┌──────────────────────┐
         │ pdfmodel (PyMuPDF)  │              │ bec/email_headers     │
         │ octets + text trace │              │ SPF/DKIM/DMARC, From, │
         │ (ordre de dessin)   │              │ Reply-To, Return-Path │
         └─────────┬───────────┘              └──────────┬───────────┘
                   │                                     │
     ┌─────────────┼─────────────────┐                   │
     ▼             ▼                 ▼                   ▼
 extract/      forensics/        bec/registry       bec/domain_similarity
 text_extract  metadata          (SQLite :          bec/language_cues
 (texte visible revisions         comptes,
  + champs      overlays          téléphones,
  FR/EN)        fonts             domaines)
     │
     ▼
 validators/ (ISO 6346, IMO, IBAN, arithmétique, VGM, format B/L)
     │             │                 │                   │
     └─────────────┴────────┬────────┴───────────────────┘
                            ▼
                 liste de constats (Finding)
                 code · catégorie · gravité · message FR · preuve · recommandation
                            │
                            ▼
                 scoring/engine (YAML) → score 0-100, niveau, contributions
                            │
                            ▼
                 report/renderer → texte FR · JSON · HTML (jauge SVG)
```

## 2. Modules

| Module | Rôle | Points clés |
|---|---|---|
| `pdfmodel.py` | Charge le PDF une seule fois : octets bruts, spans de texte avec police, taille, position et **numéro d'ordre de dessin** (`seqno`), rectangles pleins, images. | Partagé par tous les modules (une seule lecture du fichier). |
| `extract/text_extract.py` | Reconstruit le **texte visible** ligne par ligne et extrait les champs selon des gabarits FR/EN (n° de facture, émetteur, e-mail, téléphone, IBAN, navire, IMO, B/L, conteneurs, lignes de facture, sous-total, TVA, total, poids VGM). | Les caractères recouverts par un rectangle blanc dessiné *après* eux sont exclus : on lit ce que voit l'humain. Repli sur pdfplumber si la trace de texte est vide. Montants au format `1 250,00`, `1,250.00` ou `1.250,00`. |
| `validators/iso6346.py` | Clé de contrôle des conteneurs (valeurs de lettres, poids 2^i, modulo 11, 10 → 0). | `CSQU3054383` valide. |
| `validators/imo.py` | Clé IMO (poids 7…2, dernier chiffre de la somme). | `9074729` valide. |
| `validators/bank_account.py` | IBAN modulo 97 et longueur par pays ; empreinte SHA-256 tronquée ; masquage. | Le registre ne stocke pas les comptes en clair. |
| `validators/invoice_math.py` | Quantité × prix = montant, somme des lignes = sous-total, taxe, total ; VGM = tare + marchandise. | Tolérance de 0,02 pour les arrondis. |
| `validators/bl_format.py` | Format du n° de B/L par préfixe transporteur (`config/bl_formats.yaml`). | Extensible sans code. |
| `forensics/pdf_metadata.py` | Producer/Creator (liste d'outils d'édition dans `config/suspicious_tools.yaml`), modification après création, dates inversées ou futures. | |
| `forensics/pdf_revisions.py` | Compte les `%%EOF`, rouvre la **révision d'origine** et compare les flux de contenu des pages. | Distingue « contenu modifié » (moyen) de « annotation ajoutée » (faible : visa, signature). |
| `forensics/pdf_overlays.py` | Texte masqué par un rectangle blanc posé ensuite (critique) ; petit cache blanc tardif avec du texte réécrit dessus (élevé). | Repose sur l'ordre de dessin. |
| `forensics/pdf_fonts.py` | Police rare (moins de 3 % du texte) portant des chiffres sur une ligne qui en mélange plusieurs ; page image sans couche texte. | |
| `bec/registry.py` | Registre fournisseurs SQLite : fournisseurs, domaines, comptes (empreintes), paiements. | Recherche approximative par nom (rapidfuzz) ou par domaine. |
| `bec/domain_similarity.py` | Domaine sosie : distance de Levenshtein ≤ 2, squelette d'homoglyphes (cyrillique, `rn`→`m`, `0`→`o`…), changement d'extension, punycode/IDN. | |
| `bec/email_headers.py` | Analyse `.eml` (bibliothèque standard) : `Authentication-Results`, From / Reply-To / Return-Path, nom affiché trompeur, corps et pièces jointes. | |
| `bec/language_cues.py` | Expressions FR/EN d'urgence, de changement de compte, de confidentialité, de contournement et d'autorité ; combinaison typique « nouveau compte + pression » → élevé. | Expressions régulières lisibles et modifiables. |
| `scoring/engine.py` | Agrégation « OU bruité » : `score = 100 × (1 − Π(1 − p_i))`, avec `p_i` = points de gravité × poids de catégorie. | Borné, monotone, contributions affichées. |
| `report/renderer.py` | Texte français, JSON, HTML autonome avec jauge SVG. | |
| `llm.py` | **Optionnel** : reformulation de l'explication. | Désactivé sans `ANTHROPIC_API_KEY` ; n'influence pas le score. |
| `cli.py` | `analyze`, `eval`, `demo`, `generate`. | `--fail-on` pour l'intégration. |

## 3. Gravités et score

| Gravité | Points (par défaut) | Exemples |
|---|---|---|
| information | 0 | métadonnées absentes, préfixe B/L inconnu |
| faible | 10 | fournisseur absent du registre, Return-Path différent, page scannée |
| moyenne | 25 | outil d'édition, révision avec contenu modifié, DKIM en échec, téléphone différent |
| élevée | 45 | conteneur invalide, total incohérent, compte bancaire nouveau, Reply-To détourné, DMARC en échec |
| critique | 70 | texte masqué par un cache blanc, domaine sosie |

Niveaux : **faible** < 30 ≤ **moyen** < 60 ≤ **élevé**. Un seul constat « élevé » donne un niveau moyen (vérification ciblée). Il faut un constat critique ou un cumul de signaux pour atteindre le niveau élevé (blocage recommandé). Tous les paramètres sont dans `cargotrust/config/scoring.yaml`.

## 4. Données et jeu synthétique

- `synthetic/common.py` : monde fictif (9 fournisseurs, navires, transporteurs), avec IMO et conteneurs **valides** générés par les algorithmes.
- `synthetic/generate_genuine.py` : rendu reportlab des 4 types de documents, métadonnées cohérentes, plus le bruit réaliste (visa incrémental, scan).
- `synthetic/generate_forgeries.py` : 7 falsifications étiquetées, avec des sous-types.
- `synthetic/make_eml.py` : e-mails authentiques et frauduleux (boîte compromise, domaine sosie).
- `synthetic/build_dataset.py` : 70 documents, `labels.csv`, `registry.db` ; graine fixe 2026, génération en moins d'une seconde.

## 5. Intégration envisagée

```
Boîte mail fournisseurs / GED / portail ──► CargoTrust (API ou CLI --fail-on)
                                              │
                    faible ───────────────────┼──► circuit normal (double validation)
                    moyen  ───────────────────┼──► vérification ciblée par un agent
                    élevé  ───────────────────┴──► blocage + rappel du fournisseur
                                                    sur un numéro connu + alerte sécurité
```

CargoTrust se place **en amont** du paiement ou de la remise de marchandise. Il ne remplace ni le guichet unique portuaire, ni les contrôles douaniers, ni les contrôles bancaires.

## 6. Performances

Environ 6 ms par document sur le jeu synthétique (CPU standard, sans GPU). Le jeu complet de 70 documents est analysé en moins d'une seconde.
