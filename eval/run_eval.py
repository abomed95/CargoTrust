"""Honest evaluation on the SYNTHÉTIQUE dataset -> eval/metrics.json + docs/results.md.

Usage: python -m eval.run_eval [--data data/synthetic] [--threshold 30]
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from cargotrust.analyzer import analyze
from cargotrust.bec.registry import Registry
from cargotrust.findings import Finding
from cargotrust.scoring import engine

REPO = Path(__file__).resolve().parent.parent
DEFAULT_DATA = REPO / "data" / "synthetic"
GROUPS = {
    "forensique PDF seule": {"forensics"},
    "contrôles métier seuls (validateurs + registre)": {"validators", "bec"},
    "e-mail seul (en-têtes + langage)": {"email", "language"},
    "tous les modules": None,
}


def _rate(num: int, den: int) -> float | None:
    return round(num / den, 3) if den else None


def run(data: Path = DEFAULT_DATA, threshold: float | None = None, out_json: Path | None = None,
        out_md: Path | None = None, verbose: bool = True) -> dict:
    cfg = engine.load_config()
    threshold = cfg["thresholds"]["medium"] if threshold is None else threshold
    labels = list(csv.DictReader(open(data / "labels.csv", encoding="utf-8")))
    reg = Registry(data / "registry.db")
    docs = []
    for row in labels:
        rep = analyze(data / row["pdf"], data / row["eml"] if row["eml"] else None, registry=reg,
                      config=cfg, pdf_name=row["pdf"], eml_name=row["eml"] or None)
        docs.append({**row, "score": rep.score, "level": rep.level, "flagged": rep.score >= threshold,
                     "codes": [f.code for f in rep.findings if f.severity != "info"],
                     "findings": [f.to_dict() for f in rep.findings], "elapsed_ms": rep.elapsed_ms})
    reg.close()

    genuine = [d for d in docs if d["label"] == "genuine"]
    forged = [d for d in docs if d["label"] == "forged"]
    tp = sum(d["flagged"] for d in forged)
    fn = len(forged) - tp
    fp = sum(d["flagged"] for d in genuine)
    tn = len(genuine) - fp
    per_type = {}
    for t in sorted({d["forgery_type"] for d in forged}):
        items = [d for d in forged if d["forgery_type"] == t]
        subs = defaultdict(list)
        for d in items:
            subs[d["subtype"]].append(d["flagged"])
        per_type[t] = {
            "label_fr": items[0]["forgery_type_fr"], "n": len(items),
            "detected": sum(d["flagged"] for d in items),
            "detection_rate": _rate(sum(d["flagged"] for d in items), len(items)),
            "mean_score": round(sum(d["score"] for d in items) / len(items), 1),
            "by_subtype": {k: {"n": len(v), "detected": sum(v)} for k, v in sorted(subs.items())},
            "top_signals": Counter(c for d in items for c in d["codes"]).most_common(5),
        }
    sweep = []
    for th in range(0, 101, 5):
        tp_t = sum(d["score"] >= th for d in forged)
        fp_t = sum(d["score"] >= th for d in genuine)
        prec = _rate(tp_t, tp_t + fp_t)
        rec = _rate(tp_t, len(forged))
        f1 = round(2 * prec * rec / (prec + rec), 3) if prec and rec else 0.0
        sweep.append({"threshold": th, "tpr": rec, "fpr": _rate(fp_t, len(genuine)),
                      "precision": prec, "f1": f1})
    # Ablation: re-score using only one family of modules.
    ablation = {}
    for name, cats in GROUPS.items():
        det = {}
        for t in per_type:
            items = [d for d in forged if d["forgery_type"] == t]
            det[t] = sum(_rescore(d, cats, cfg) >= threshold for d in items)
        fp_g = sum(_rescore(d, cats, cfg) >= threshold for d in genuine)
        ablation[name] = {"detected_by_type": det, "tpr": _rate(sum(det.values()), len(forged)),
                          "fpr": _rate(fp_g, len(genuine))}
    levels = {lab: dict(Counter(d["level"] for d in docs if d["label"] == lab)) for lab in ("genuine", "forged")}
    metrics = {
        "dataset": "SYNTHÉTIQUE — données fictives générées (graine fixe), pas des conditions réelles",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "threshold": threshold,
        "n_documents": len(docs), "n_genuine": len(genuine), "n_forged": len(forged),
        "confusion_matrix": {"tp": tp, "fn": fn, "fp": fp, "tn": tn},
        "detection_rate": _rate(tp, len(forged)),
        "false_positive_rate": _rate(fp, len(genuine)),
        "precision": _rate(tp, tp + fp),
        "levels": levels,
        "per_forgery_type": per_type,
        "threshold_sweep": sweep,
        "ablation": ablation,
        "genuine_with_signals": [
            {"id": d["id"], "subtype": d["subtype"], "score": d["score"], "codes": d["codes"]}
            for d in genuine if d["codes"]],
        "false_positives": [{"id": d["id"], "score": d["score"], "codes": d["codes"]}
                            for d in genuine if d["flagged"]],
        "missed_forgeries": [{"id": d["id"], "type": d["forgery_type"], "subtype": d["subtype"],
                              "score": d["score"], "codes": d["codes"], "description": d["description"]}
                             for d in forged if not d["flagged"]],
        "mean_elapsed_ms": round(sum(d["elapsed_ms"] for d in docs) / len(docs), 1),
        "documents": [{k: d[k] for k in ("id", "label", "forgery_type", "subtype", "doc_type", "score",
                                         "level", "flagged", "codes")} for d in docs],
    }
    out_json = out_json or REPO / "eval" / "metrics.json"
    out_json.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    out_md = out_md or REPO / "docs" / "results.md"
    out_md.write_text(render_markdown(metrics), encoding="utf-8")
    if verbose:
        cm = metrics["confusion_matrix"]
        print(f"[SYNTHÉTIQUE] seuil {threshold} : détection {metrics['detection_rate']:.0%} "
              f"({cm['tp']}/{len(forged)}), faux positifs {metrics['false_positive_rate']:.0%} "
              f"({cm['fp']}/{len(genuine)}) -> {out_json.relative_to(REPO) if out_json.is_relative_to(REPO) else out_json}")
    return metrics


def _rescore(d: dict, cats: set | None, cfg: dict) -> float:
    fs = [Finding(**f) for f in d["findings"] if cats is None or f["category"] in cats]
    return engine.score(fs, cfg).score


def _pct(x) -> str:
    return "n/a" if x is None else f"{x * 100:.0f} %"


def render_markdown(m: dict) -> str:
    cm = m["confusion_matrix"]
    L = []
    L.append("# Résultats de l'évaluation — données SYNTHÉTIQUES\n")
    L.append("> **Avertissement.** Tous les chiffres ci-dessous sont obtenus sur un jeu de données "
             "**entièrement synthétique**, généré par nos propres scripts (graine fixe). Ils mesurent la "
             "cohérence du prototype avec les scénarios que nous avons simulés, **pas** sa performance en "
             "conditions réelles. Un générateur et un détecteur écrits par la même équipe partagent les "
             "mêmes hypothèses : ces résultats sont donc optimistes par construction.\n")
    L.append(f"*Fichier généré automatiquement par `eval/run_eval.py` le {m['generated_at']}.*\n")
    L.append("## Jeu de données\n")
    L.append(f"- {m['n_documents']} documents : {m['n_genuine']} authentiques, {m['n_forged']} falsifiés "
             f"(7 types de falsification).")
    L.append("- Types : factures, connaissements (B/L), déclarations VGM, bons à délivrer (e-DO), avec ou sans e-mail `.eml`.")
    L.append("- Bruit réaliste dans les authentiques : fournisseur nouveau (absent du registre), visa ajouté par "
             "mise à jour incrémentale, document numérisé (image), fournisseur sans DKIM/DMARC, envoi via une "
             "plateforme (Return-Path différent).\n")
    L.append(f"## Matrice de confusion (seuil d'alerte : score ≥ {m['threshold']}, soit niveau « moyen » ou « élevé »)\n")
    L.append("| | Signalé | Non signalé |\n|---|---|---|")
    L.append(f"| **Falsifié** | {cm['tp']} (vrais positifs) | {cm['fn']} (manqués) |")
    L.append(f"| **Authentique** | {cm['fp']} (faux positifs) | {cm['tn']} (vrais négatifs) |\n")
    L.append(f"- Taux de détection : **{_pct(m['detection_rate'])}**")
    L.append(f"- Taux de faux positifs : **{_pct(m['false_positive_rate'])}**")
    L.append(f"- Précision : {_pct(m['precision'])}")
    L.append(f"- Temps moyen d'analyse : {m['mean_elapsed_ms']} ms par document\n")
    L.append("## Détection par type de falsification\n")
    L.append("| Type | n | Détectés | Taux | Score moyen | Signaux principaux |\n|---|---|---|---|---|---|")
    for t, v in m["per_forgery_type"].items():
        sig = ", ".join(f"`{c}`" for c, _ in v["top_signals"][:3])
        L.append(f"| {v['label_fr']} | {v['n']} | {v['detected']} | {_pct(v['detection_rate'])} | "
                 f"{v['mean_score']} | {sig} |")
    L.append("")
    L.append("Détail par sous-type :\n")
    for t, v in m["per_forgery_type"].items():
        subs = "; ".join(f"{k} : {s['detected']}/{s['n']}" for k, s in v["by_subtype"].items())
        L.append(f"- **{v['label_fr']}** — {subs}")
    L.append("")
    L.append("## Contribution de chaque famille de contrôles (ablation)\n")
    L.append("On recalcule le score en ne gardant que les constats d'une famille de modules.\n")
    types = list(m["per_forgery_type"].keys())
    L.append("| Famille | " + " | ".join(m["per_forgery_type"][t]["label_fr"] for t in types) +
             " | Détection | Faux positifs |")
    L.append("|---|" + "---|" * (len(types) + 2))
    for name, a in m["ablation"].items():
        cells = " | ".join(f"{a['detected_by_type'][t]}/{m['per_forgery_type'][t]['n']}" for t in types)
        L.append(f"| {name} | {cells} | {_pct(a['tpr'])} | {_pct(a['fpr'])} |")
    L.append("")
    L.append("Lecture : la forensique PDF seule ne voit pas un document **entièrement recréé** ; seuls les "
             "contrôles métier (registre fournisseurs, validateurs) peuvent le détecter, et seulement s'il "
             "contient une incohérence métier (nouvel IBAN, total faux…).\n")
    L.append("## Analyse du seuil\n")
    L.append("| Seuil | Détection | Faux positifs | Précision | F1 |\n|---|---|---|---|---|")
    for s in m["threshold_sweep"]:
        if s["threshold"] % 10 == 0 or s["threshold"] == m["threshold"]:
            L.append(f"| {s['threshold']} | {_pct(s['tpr'])} | {_pct(s['fpr'])} | {_pct(s['precision'])} | {s['f1']} |")
    L.append("")
    L.append("## Échecs documentés\n")
    if m["missed_forgeries"]:
        L.append("### Falsifications non signalées\n")
        for d in m["missed_forgeries"]:
            codes = ", ".join(f"`{c}`" for c in d["codes"]) or "aucun signal"
            L.append(f"- `{d['id']}` (score {d['score']}) — {d['description']} — signaux : {codes}")
        L.append("")
    if m["false_positives"]:
        L.append("### Faux positifs (authentiques signalés)\n")
        for d in m["false_positives"]:
            L.append(f"- `{d['id']}` (score {d['score']}) — signaux : {', '.join(d['codes'])}")
        L.append("")
    else:
        L.append("Aucun faux positif au seuil retenu **sur ce jeu synthétique** — ce chiffre ne doit pas "
                 "être extrapolé : de vrais documents présenteront des gabarits, des outils et des "
                 "pratiques bien plus variés.\n")
    if m["genuine_with_signals"]:
        L.append("### Authentiques présentant des signaux faibles (sous le seuil)\n")
        for d in m["genuine_with_signals"]:
            if d["id"] not in {x["id"] for x in m["false_positives"]}:
                L.append(f"- `{d['id']}` ({d['subtype'] or 'standard'}, score {d['score']}) — {', '.join(d['codes'])}")
        L.append("")
    L.append("## Ce que ces résultats ne montrent pas\n")
    L.append("- La robustesse face à de vrais gabarits de documents (ERP, armateurs, banques de Djibouti).")
    L.append("- La performance sur des documents numérisés (pas d'OCR dans ce prototype).")
    L.append("- La résistance à un attaquant qui connaît les contrôles (il recréera un document propre).")
    L.append("- Le taux de faux positifs réel, qui dépendra fortement de la qualité du registre fournisseurs.")
    L.append("\nVoir `docs/limits.md` pour l'analyse complète des limites.")
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", type=Path, default=DEFAULT_DATA)
    ap.add_argument("--threshold", type=float, default=None)
    args = ap.parse_args(argv)
    run(args.data, args.threshold)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
