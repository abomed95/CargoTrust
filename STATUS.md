# Statut d'avancement

| Palier | Date | Statut |
|---|---|---|
| P0 | 2026-12-19 | Validateurs (ISO 6346, IMO, IBAN, arithmétique facture, VGM, format B/L), registre SQLite, scoring YAML, CLI (`analyze`, `eval`, `demo`, `generate`), générateur SYNTHÉTIQUE (70 documents, 7 types de falsification), évaluation (`eval/metrics.json`, `docs/results.md`), 36 tests pytest verts. En-têtes e-mail, domaines sosies et forensique PDF déjà intégrés. |
| P1 | 2026-12-19 | Application Streamlit en français (analyse PDF + .eml, jauge, constats avec preuves, « Charger un exemple », onglets Évaluation et Registre), couche LLM optionnelle (`cargotrust/llm.py`, désactivée sans `ANTHROPIC_API_KEY`), test de démarrage de l'app. 38 tests verts. |
