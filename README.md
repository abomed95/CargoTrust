# CargoTrust

**Pré-contrôle anti-fraude documentaire et anti-faux ordres de virement pour la chaîne portuaire et logistique de Djibouti.**

Prototype présenté au Concours national d'innovation en cybersécurité de l'ANC (Djibouti), décembre 2026.

CargoTrust analyse un document (facture, connaissement/B/L, VGM, bon à délivrer e-DO) au format PDF et, si possible, l'e-mail `.eml` qui l'accompagnait. Il produit :

- un **score de risque de 0 à 100** et un niveau **faible / moyen / élevé** ;
- la **liste des constats**, chacun avec sa preuve (valeur attendue et valeur trouvée, texte masqué, en-tête d'e-mail…) ;
- une **recommandation concrète**, par exemple « rappelez le fournisseur sur le numéro déjà connu avant de payer ».

CargoTrust est un **pré-contrôle complémaire** aux systèmes portuaires et bancaires existants : il ne les remplace pas. Il **ne dit jamais qu'un document est authentique**. En l'absence de signal, il écrit « aucun signal détecté ».

> ⚠️ **Toutes les données du dépôt sont SYNTHÉTIQUES** : les sociétés, personnes, domaines (`.example`, `.test`, `.invalid`), téléphones (`+253 00 …`) et IBAN (codes banque `99xxx`) sont inventés. Les résultats chiffrés mesurent le prototype sur ces données fictives, **pas** ses performances en conditions réelles.

---

## Installation en 3 commandes

Prérequis : Python 3.11 ou plus récent. Aucune connexion réseau n'est nécessaire après l'installation.

```bash
git clone https://github.com/abomed95/CargoTrust.git && cd CargoTrust
pip install -r requirements.txt
pip install -e .
```

(Sous Linux, un environnement virtuel est conseillé : `python3 -m venv .venv && source .venv/bin/activate` avant `pip install`.)

## Lancement

| Objectif | Commande |
|---|---|
| Démonstration hors ligne sur 5 cas | `cargotrust demo` |
| Démo avec rapports complets + HTML | `cargotrust demo --full --out out/` |
| Analyser un document | `cargotrust analyze facture.pdf --eml mail.eml` |
| Rapport JSON ou HTML | `cargotrust analyze facture.pdf --format html --out rapport.html` |
| Évaluation sur le jeu synthétique | `cargotrust eval` → `eval/metrics.json` et `docs/results.md` |
| Régénérer le jeu synthétique | `cargotrust generate` (graine fixe 2026) |
| Interface web | `streamlit run app/streamlit_app.py` puis http://localhost:8501 |
| Tests | `pytest` |
| Documents PDF du dossier | `bash scripts/build_pdfs.sh` → `docs/pdf/` |

Sans installation (`pip install -e .`), remplacez `cargotrust` par `python -m cargotrust`.

Exemple :

```bash
cargotrust analyze data/synthetic/dataset/forged/SYNTHETIQUE_F6_lookalike_email_01_invoice.pdf \
  --eml data/synthetic/dataset/forged/SYNTHETIQUE_F6_lookalike_email_01_invoice.eml
```

Option `--fail-on high` : la commande renvoie le code 1 si le risque est élevé, ce qui permet de l'intégrer dans un flux automatique (boîte mail fournisseurs, GED, ERP).

## Ce que CargoTrust vérifie

| Famille | Contrôles | Exemples de constats |
|---|---|---|
| **Contrôles métier déterministes** (sans IA) | ISO 6346 (clé des conteneurs), IMO (navires), IBAN modulo 97, arithmétique des factures (lignes, sous-total, TVA, total), VGM = tare + marchandise, format du n° de B/L par transporteur (YAML) | « Clé de contrôle invalide pour le conteneur RSMU4025814 : la clé attendue est 5 » |
| **Anti-BEC** (fraude au virement) | Registre fournisseurs SQLite (comptes, téléphones, domaines, historique), changement de coordonnées bancaires, domaines sosies (Levenshtein, homoglyphes, punycode), SPF/DKIM/DMARC, écarts From / Reply-To / Return-Path, indices de langage FR/EN (urgence, nouveau compte, confidentialité, contournement, autorité) | « Le domaine sabeen-rnaritime.example imite sabeen-maritime.example » |
| **Forensique PDF** | Métadonnées (outil d'édition, dates), révisions incrémentales (avec comparaison du contenu d'origine), rectangles blancs qui masquent du texte, polices mélangées sur une ligne, pages image sans texte | « Du texte est masqué par un rectangle blanc (texte caché : 7,999.74) » |

Le score agrège les constats de façon pondérée et configurable (`cargotrust/config/scoring.yaml`). La contribution de chaque constat est affichée.

## Résultats (données SYNTHÉTIQUES)

Sur 70 documents fictifs (35 authentiques, 35 falsifiés selon 7 types) : **91 % de falsifications signalées (32/35), 0 faux positif sur 35 authentiques** au seuil « moyen ». Trois échecs sont documentés et assumés, dont deux documents **entièrement recréés** avec une arithmétique cohérente : aucun contrôle ne peut les voir. Détails, analyse du seuil et ablation : [`docs/results.md`](docs/results.md).

Ces chiffres sont optimistes par construction : le générateur et le détecteur ont été écrits par la même équipe. Voir [`docs/limits.md`](docs/limits.md).

## Structure du dépôt

```
cargotrust/          moteur d'analyse (validators, forensics, bec, extract, scoring, report, cli)
app/                 interface Streamlit
synthetic/           générateur de données SYNTHÉTIQUES (reportlab, graine fixe)
data/synthetic/      jeu généré : dataset/, labels.csv, registry.db
eval/                évaluation -> metrics.json
tests/               tests pytest
docs/                architecture, modèle de menace, résultats, limites, script vidéo, PDF
scripts/             build_pdfs.sh
DECISIONS.md         journal des choix techniques
STATUS.md            avancement par palier
RAPPORT_FINAL.md     bilan : ce qui marche, ce qui est partiel, chiffres
```

## Documentation

- [Architecture](docs/architecture.md)
- [Modèle de menace](docs/threat_model.md) : scénarios BEC et faux documents dans la logistique portuaire
- [Résultats](docs/results.md)
- [Limites et risques](docs/limits.md)
- [Script de la vidéo de démonstration (5 min)](docs/demo_script.md)

## Couche LLM optionnelle

Si la variable `ANTHROPIC_API_KEY` est définie et que le paquet `anthropic` est installé (`pip install anthropic`), l'option `cargotrust analyze --llm` et un bouton dans l'interface reformulent l'explication en langage simple. Le LLM ne calcule **ni le score, ni le niveau, ni les constats**. Il reçoit uniquement le rapport déjà produit, avec les IBAN masqués. Sans clé, tout fonctionne. Voir `.env.example`.

## Licence et dépendances

Code du prototype : usage dans le cadre du concours. Dépendances principales : pypdf, pdfplumber, PyMuPDF (licence AGPL, voir `docs/limits.md`), rapidfuzz, reportlab, PyYAML et Streamlit.
