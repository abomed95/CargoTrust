# Statut d'avancement

| Palier | Date | Statut |
|---|---|---|
| P0 | 2026-12-19 | Validateurs (ISO 6346, IMO, IBAN, arithmétique facture, VGM, format B/L), registre SQLite, scoring YAML, CLI (`analyze`, `eval`, `demo`, `generate`), générateur SYNTHÉTIQUE (70 documents, 7 types de falsification), évaluation (`eval/metrics.json`, `docs/results.md`), 36 tests pytest verts. En-têtes e-mail, domaines sosies et forensique PDF déjà intégrés. |
| P1 | 2026-12-19 | Application Streamlit en français (analyse PDF + .eml, jauge, constats avec preuves, « Charger un exemple », onglets Évaluation et Registre), couche LLM optionnelle (`cargotrust/llm.py`, désactivée sans `ANTHROPIC_API_KEY`), test de démarrage de l'app. 38 tests verts. |
| P2 | 2026-12-19 | Forensique PDF : métadonnées (outils d'édition, dates), révisions incrémentales avec comparaison du contenu de la révision d'origine, caches blancs (texte masqué / texte réécrit, via l'ordre de dessin), polices mélangées sur une ligne, pages image sans texte. Tests unitaires dédiés : 43 tests verts. |
| P3 | 2026-12-19 | Documentation complète en français (README, architecture, modèle de menace, résultats, limites, script vidéo de 5 min), `scripts/build_pdfs.sh` (5 PDF < 200 Ko, moteurs Chromium/WeasyPrint/reportlab), `RAPPORT_FINAL.md`. 43 tests verts, démo hors ligne OK. |
| CI | 2026-12-20 | Workflow GitHub Actions `.github/workflows/tests.yml` : pytest + démo hors ligne sur Python 3.11 et 3.13, à chaque push et pull request. |
