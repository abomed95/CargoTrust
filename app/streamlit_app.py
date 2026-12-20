"""CargoTrust — interface Streamlit (français). Lancement : streamlit run app/streamlit_app.py"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from cargotrust import llm  # noqa: E402
from cargotrust.analyzer import analyze  # noqa: E402
from cargotrust.bec.registry import Registry  # noqa: E402
from cargotrust.findings import SEVERITY_FR  # noqa: E402
from cargotrust.report import renderer  # noqa: E402

DATA = ROOT / "data" / "synthetic"
METRICS = ROOT / "eval" / "metrics.json"
LEVEL_ICON = {"low": "🟢", "medium": "🟠", "high": "🔴"}

st.set_page_config(page_title="CargoTrust — pré-contrôle anti-fraude", page_icon="🛳️", layout="wide")


@st.cache_resource
def ensure_dataset() -> bool:
    if not (DATA / "labels.csv").exists() or not (DATA / "registry.db").exists():
        from synthetic.build_dataset import build
        build(DATA, verbose=False)
    return True


@st.cache_data
def load_labels() -> list[dict]:
    return list(csv.DictReader(open(DATA / "labels.csv", encoding="utf-8")))


def show_report(rep) -> None:
    c1, c2 = st.columns([1, 2])
    with c1:
        st.markdown(renderer.gauge_svg(rep.score, rep.level, size=260), unsafe_allow_html=True)
        st.markdown(f"### {LEVEL_ICON[rep.level]} Risque {rep.level_fr}")
        st.caption(f"{len(rep.checks_run)} contrôles · {rep.elapsed_ms} ms · "
                   f"type : {renderer.DOC_TYPE_FR.get(rep.doc_type, rep.doc_type)}")
    with c2:
        st.write(rep.summary)
        st.markdown("**Recommandations**")
        for r in rep.recommendations:
            st.markdown(f"- {r}")
        if rep.limitations:
            with st.expander("Limites de cette analyse"):
                for lim in rep.limitations:
                    st.markdown(f"- {lim}")
    st.subheader("Constats et preuves")
    if not rep.findings:
        st.info("Aucun constat. Cela ne prouve pas l'authenticité du document.")
    for f in rep.findings:
        with st.expander(f"[{SEVERITY_FR[f.severity]}] {f.message[:140]}",
                         expanded=f.severity in ("high", "critical")):
            st.write(f.message)
            st.caption(f"Code : `{f.code}` — catégorie : {f.category}")
            if f.evidence:
                st.json(f.evidence, expanded=False)
            if f.recommendation:
                st.markdown(f"**À faire :** {f.recommendation}")
    if rep.contributions:
        with st.expander("Détail du score (contribution de chaque constat)"):
            st.dataframe(rep.contributions, use_container_width=True)
    with st.expander("Champs extraits du document"):
        st.json(rep.extracted)
    if llm.available() and st.button("Reformuler l'explication (LLM optionnel)"):
        with st.spinner("Reformulation…"):
            text = llm.rephrase(rep)
        st.info(text or "Reformulation indisponible (réseau ou API) : le rapport ci-dessus reste valable.")
    c1, c2 = st.columns(2)
    c1.download_button("Télécharger le rapport HTML", renderer.to_html(rep), file_name="cargotrust_rapport.html",
                       mime="text/html")
    c2.download_button("Télécharger le rapport JSON", renderer.to_json(rep), file_name="cargotrust_rapport.json",
                       mime="application/json")


def tab_analyze() -> None:
    st.markdown("Téléversez un document (facture, connaissement, VGM, e-DO) et, si possible, "
                "l'e-mail `.eml` qui l'accompagnait.")
    col1, col2 = st.columns(2)
    pdf = col1.file_uploader("Document PDF", type=["pdf"])
    eml = col2.file_uploader("E-mail (.eml, optionnel)", type=["eml"])
    st.markdown("— ou —")
    labels = load_labels()
    options = {f"{r['id']} ({'falsifié : ' + r['forgery_type_fr'] if r['label'] == 'forged' else 'authentique'})": r
               for r in labels}
    choice = st.selectbox("Exemple SYNTHÉTIQUE", ["—"] + list(options.keys()))
    load_example = st.button("Charger un exemple")
    if pdf is not None:
        rep = analyze(pdf.getvalue(), eml.getvalue() if eml else None, registry=DATA / "registry.db",
                      pdf_name=pdf.name, eml_name=eml.name if eml else None)
        show_report(rep)
    elif load_example or (choice != "—" and st.session_state.get("example_loaded")):
        if choice == "—":
            choice = list(options.keys())[[r["id"] for r in labels].index("SYNTHETIQUE_F6_lookalike_email_01_invoice")]
        row = options[choice]
        st.session_state["example_loaded"] = True
        st.caption(f"Vérité terrain (jeu SYNTHÉTIQUE) : **{row['label']}** — {row['description']}")
        rep = analyze(DATA / row["pdf"], DATA / row["eml"] if row["eml"] else None,
                      registry=DATA / "registry.db", pdf_name=row["pdf"], eml_name=row["eml"] or None)
        show_report(rep)
        st.download_button("Télécharger ce PDF d'exemple", (DATA / row["pdf"]).read_bytes(),
                           file_name=Path(row["pdf"]).name, mime="application/pdf")


def tab_eval() -> None:
    st.warning("Toutes les métriques sont calculées sur un jeu de données **SYNTHÉTIQUE** généré par nos "
               "scripts. Elles ne représentent pas une performance en conditions réelles.")
    if st.button("Relancer l'évaluation"):
        from eval.run_eval import run
        with st.spinner("Évaluation en cours…"):
            run(DATA, verbose=False)
    if not METRICS.exists():
        st.info("Aucune évaluation disponible : cliquez sur « Relancer l'évaluation ».")
        return
    m = json.loads(METRICS.read_text(encoding="utf-8"))
    cm = m["confusion_matrix"]
    c = st.columns(4)
    c[0].metric("Documents", m["n_documents"])
    c[1].metric("Taux de détection", f"{m['detection_rate'] * 100:.0f} %")
    c[2].metric("Faux positifs", f"{m['false_positive_rate'] * 100:.0f} %")
    c[3].metric("Seuil d'alerte", f"score ≥ {m['threshold']:.0f}")
    st.markdown("**Matrice de confusion**")
    st.table({"": ["Falsifié", "Authentique"], "Signalé": [cm["tp"], cm["fp"]],
              "Non signalé": [cm["fn"], cm["tn"]]})
    st.markdown("**Détection par type de falsification**")
    st.dataframe([{"Type": v["label_fr"], "n": v["n"], "Détectés": v["detected"],
                   "Taux": f"{v['detection_rate'] * 100:.0f} %", "Score moyen": v["mean_score"]}
                  for v in m["per_forgery_type"].values()], use_container_width=True)
    st.markdown("**Analyse du seuil**")
    st.line_chart({"Détection": [s["tpr"] for s in m["threshold_sweep"]],
                   "Faux positifs": [s["fpr"] for s in m["threshold_sweep"]]})
    st.caption("Axe horizontal : seuil de 0 à 100 par pas de 5.")
    st.markdown("**Contribution des familles de contrôles (ablation)**")
    st.dataframe([{"Famille": k, "Détection": f"{a['tpr'] * 100:.0f} %", "Faux positifs": f"{a['fpr'] * 100:.0f} %"}
                  for k, a in m["ablation"].items()], use_container_width=True)
    st.markdown("**Échecs documentés (falsifications non signalées)**")
    st.dataframe(m["missed_forgeries"], use_container_width=True)


def tab_registry() -> None:
    st.caption("Registre fournisseurs SYNTHÉTIQUE (SQLite). Les comptes sont stockés sous forme d'empreinte "
               "et affichés masqués.")
    reg = Registry(DATA / "registry.db")
    rows = []
    for s in reg.suppliers():
        rows.append({"Fournisseur": s["name"], "Domaines": ", ".join(reg.domains(s["id"])),
                     "Téléphone": s["phone"], "Comptes connus": ", ".join(a["masked"] for a in reg.accounts(s["id"])),
                     "Paiements historiques": reg.payment_count(s["id"])})
    reg.close()
    st.dataframe(rows, use_container_width=True)


def main() -> None:
    ensure_dataset()
    st.title("🛳️ CargoTrust")
    st.markdown("**Pré-contrôle anti-fraude documentaire et anti-faux ordres de virement** pour la chaîne "
                "portuaire et logistique de Djibouti. Outil complémentaire aux systèmes existants : il "
                "signale des risques, il ne certifie jamais qu'un document est authentique.")
    st.caption("Prototype — démonstration sur données SYNTHÉTIQUES (sociétés, domaines et comptes fictifs).")
    t1, t2, t3, t4 = st.tabs(["Analyser", "Évaluation", "Registre fournisseurs", "À propos"])
    with t1:
        tab_analyze()
    with t2:
        tab_eval()
    with t3:
        tab_registry()
    with t4:
        st.markdown((ROOT / "docs" / "limits.md").read_text(encoding="utf-8")
                    if (ROOT / "docs" / "limits.md").exists() else "Voir le README.")


main()
