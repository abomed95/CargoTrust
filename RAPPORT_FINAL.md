# Rapport final — CargoTrust (prototype ANC, décembre 2026)

Bilan à la livraison : ce qui fonctionne, ce qui est partiel, les commandes exactes et les chiffres obtenus. **Tous les chiffres portent sur des données SYNTHÉTIQUES.**

## 1. Définition de « terminé » : vérification

| Critère | État | Preuve |
|---|---|---|
| `pytest` passe | ✅ | 43 tests verts (validateurs, anti-BEC, forensique, scoring, bout en bout, application Streamlit, couche LLM optionnelle) |
| `cargotrust demo` tourne hors ligne | ✅ | 5 cas analysés, aucun accès réseau |
| L'application Streamlit démarre | ✅ | `streamlit run app/streamlit_app.py` ; test automatique `tests/test_app.py` et capture vérifiée |
| `metrics.json` existe | ✅ | `eval/metrics.json` (régénéré par `cargotrust eval`) |
| Les PDF sont générés | ✅ | 5 PDF dans `docs/pdf/`, de 70 à 190 Ko chacun (limite : 10 Mo) |
| Instructions de lancement + script vidéo | ✅ | `README.md`, `docs/demo_script.md` (5:00) |

## 2. Commandes exactes

```bash
# Installation (Python 3.11+)
pip install -r requirements.txt
pip install -e .

# Démonstration hors ligne
cargotrust demo                      # résumé des 5 cas
cargotrust demo --full --out out/    # rapports complets + HTML

# Analyse d'un document (et de son e-mail)
cargotrust analyze data/synthetic/dataset/forged/SYNTHETIQUE_F6_lookalike_email_01_invoice.pdf \
  --eml data/synthetic/dataset/forged/SYNTHETIQUE_F6_lookalike_email_01_invoice.eml
cargotrust analyze <fichier.pdf> --format html --out rapport.html
cargotrust analyze <fichier.pdf> --format json --fail-on high   # code retour 1 si risque élevé

# Jeu de données, évaluation, tests, interface, PDF
cargotrust generate                  # 70 documents SYNTHÉTIQUES, graine 2026, < 1 s
cargotrust eval                      # eval/metrics.json + docs/results.md
pytest
streamlit run app/streamlit_app.py   # http://localhost:8501
bash scripts/build_pdfs.sh           # docs/pdf/*.pdf
```

Sans installation du paquet : `python -m cargotrust demo` depuis la racine du dépôt.

## 3. Chiffres obtenus (données SYNTHÉTIQUES, seuil = niveau « moyen », score ≥ 30)

| Indicateur | Valeur |
|---|---|
| Documents | 70 (35 authentiques, 35 falsifiés, 7 types) |
| Falsifications signalées | **32 / 35 (91 %)** |
| Faux positifs | **0 / 35 (0 %)** |
| Temps d'analyse | environ 6 ms par document |

| Type de falsification | Détection |
|---|---|
| Compte bancaire modifié dans le PDF | 5/5 |
| Révision incrémentale ajoutée après coup | 5/5 |
| Rectangle blanc et montant remplacé | 5/5 |
| Clé de conteneur ISO 6346 invalide | 5/5 |
| Totaux incohérents | 4/5 (la taxe seule incohérente reste sous le seuil) |
| E-mail depuis un domaine sosie, DMARC en échec | 5/5 |
| Document entièrement recréé proprement | 3/5 (7a nouvel IBAN : 3/3 ; 7b quantités gonflées mais cohérentes : 0/2, **limite assumée**) |

Ablation : la forensique PDF seule détecte 43 % des falsifications, les contrôles métier seuls 77 %, l'e-mail seul 23 %, l'ensemble 91 %. Les modules sont donc complémentaires : aucun ne suffit seul.

Avertissement : le générateur et le détecteur ont été écrits par la même équipe. Ces chiffres sont **optimistes par construction**, et le 0 % de faux positifs **ne doit pas être extrapolé** à des documents réels. Une règle a été ajustée après la première évaluation (2 faux positifs initiaux, voir `DECISIONS.md` n° 13).

## 4. Ce qui fonctionne

- **Contrôles métier déterministes** : ISO 6346, IMO, IBAN modulo 97, arithmétique de facture (lignes, sous-total, TVA, total), VGM, format de B/L configurable en YAML.
- **Anti-BEC** : registre fournisseurs SQLite (comptes en empreinte), changement de compte bancaire ou de téléphone, domaines sosies (Levenshtein, homoglyphes, punycode), SPF/DKIM/DMARC, From / Reply-To / Return-Path, nom affiché trompeur, IBAN de l'e-mail différent de celui du PDF, indices de langage FR/EN.
- **Forensique PDF** : texte masqué sous un cache blanc (grâce à l'ordre de dessin), texte réécrit sur un cache, polices mélangées, révisions incrémentales (contenu modifié ou simple annotation), métadonnées, page image.
- **Lecture du texte visible** : l'extracteur ignore le texte caché et lit ce que voit l'humain.
- **Score explicable** : agrégation pondérée configurable, contribution de chaque constat, message et recommandation en français. Le moteur ne dit jamais « authentique ».
- **Interfaces** : CLI (`analyze`, `eval`, `demo`, `generate`), Streamlit en français (téléversement, jauge, constats avec preuves, exemples, évaluation, registre), rapports texte, JSON et HTML.
- **Jeu synthétique reproductible** : 70 documents, 4 types (facture, B/L, VGM, e-DO), avec du bruit réaliste dans les authentiques.
- **Documentation** : 5 PDF, modèle de menace, limites, script vidéo minuté.

## 5. Ce qui est partiel

- **Couche LLM** : implémentée et testée hors ligne (désactivation propre), **non testée contre l'API réelle** dans cet environnement (aucune clé disponible).
- **Extraction** : gabarits FR/EN par étiquettes ; un gabarit réel inconnu peut faire échouer l'extraction du total ou des lignes (le rapport le signale).
- **Pas d'OCR** : les pages scannées sont signalées, pas analysées.
- **Registre** : API Python et lecture dans l'interface ; aucune interface d'ajout ni de validation des comptes.
- **Signatures électroniques** : leur présence est détectée, mais elles ne sont pas vérifiées cryptographiquement.
- **Évaluation** : uniquement sur données synthétiques.
- **Pull request** : le dépôt GitHub était vide. La première poussée a fait de `anc-contest` la branche par défaut, et `claude/vigilant-cori-70qgm2` pointe sur le même historique. Aucune PR n'a donc pu être ouverte (pas de différence avec la branche de base).

## 6. Potentiel de progression (feuille de route)

1. **Pilote** avec 2 ou 3 transitaires et une banque de la place, sur des documents réels anonymisés, pour calibrer les seuils sur des données réelles.
2. **OCR** local (tesseract) pour les scans, et gabarits appris par fournisseur.
3. **Recoupements externes** : portails des armateurs (B/L, conteneurs), guichet unique, historique des montants par fournisseur.
4. **Registre durci** : interface de validation à deux personnes, chiffrement, journal d'audit.
5. **Intégration** à la messagerie (analyse automatique des pièces jointes entrantes) et aux ERP via `--fail-on` ou une API REST.
6. **Langues** : arabe et amharique pour les indices de langage et l'extraction.
