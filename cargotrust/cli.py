"""Command line interface: `cargotrust analyze | eval | demo | generate`."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from cargotrust import __version__
from cargotrust.analyzer import REPO_ROOT, analyze
from cargotrust.report import renderer

DATA = REPO_ROOT / "data" / "synthetic"


def _ensure_dataset(data: Path = DATA) -> None:
    if not (data / "labels.csv").exists() or not (data / "registry.db").exists():
        from synthetic.build_dataset import build
        print("Jeu de données SYNTHÉTIQUE absent : génération locale (hors ligne)…")
        build(data)


def cmd_analyze(args) -> int:
    if not Path(args.pdf).exists():
        print(f"Fichier introuvable : {args.pdf}", file=sys.stderr)
        return 2
    report = analyze(args.pdf, args.eml, registry=args.registry)
    if args.llm:
        from cargotrust.llm import rephrase
        report.llm_summary = rephrase(report)
    fmt = args.format
    out = {"text": renderer.to_text, "json": renderer.to_json, "html": renderer.to_html}[fmt](report)
    if args.out:
        Path(args.out).write_text(out, encoding="utf-8")
        print(f"Rapport écrit dans {args.out}")
    else:
        print(out)
    if args.fail_on:
        order = ["low", "medium", "high"]
        return 1 if order.index(report.level) >= order.index(args.fail_on) else 0
    return 0


def cmd_eval(args) -> int:
    _ensure_dataset(Path(args.data))
    from eval.run_eval import run
    run(Path(args.data), args.threshold)
    return 0


def cmd_generate(args) -> int:
    from synthetic.build_dataset import build
    build(Path(args.out), args.seed)
    return 0


DEMO_CASES = [
    ("SYNTHETIQUE_G001_invoice_bayrak", "Facture authentique avec son e-mail"),
    ("SYNTHETIQUE_F6_lookalike_email_01_invoice", "Faux ordre de virement : domaine sosie + DMARC en échec"),
    ("SYNTHETIQUE_F3_white_rect_amount_01_invoice", "Montant masqué par un rectangle blanc"),
    ("SYNTHETIQUE_F4_invalid_container_01_bl", "Connaissement avec numéro de conteneur invalide"),
    ("SYNTHETIQUE_F7_clean_recreation_04_invoice", "Document recréé proprement (limite assumée)"),
]


def cmd_demo(args) -> int:
    _ensure_dataset()
    rows = {r["id"]: r for r in csv.DictReader(open(DATA / "labels.csv", encoding="utf-8"))}
    print("CargoTrust — démonstration hors ligne sur données SYNTHÉTIQUES\n")
    out_dir = Path(args.out) if args.out else None
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
    for doc_id, title in DEMO_CASES:
        row = rows[doc_id]
        rep = analyze(DATA / row["pdf"], DATA / row["eml"] if row["eml"] else None,
                      registry=DATA / "registry.db", pdf_name=row["pdf"], eml_name=row["eml"] or None)
        print(f"### {title}")
        print(f"    vérité terrain : {row['label']}{' — ' + row['forgery_type_fr'] if row['forgery_type_fr'] else ''}")
        if args.full:
            print(renderer.to_text(rep))
        else:
            print(f"    -> risque {rep.level_fr.upper()} (score {rep.score:.0f}/100)")
            for f in [f for f in rep.findings if f.severity != "info"][:4]:
                print(f"       • {f.message[:150]}")
            print(f"    recommandation : {rep.recommendations[1] if len(rep.recommendations) > 1 else rep.recommendations[0]}")
        print()
        if out_dir:
            (out_dir / f"{doc_id}.html").write_text(renderer.to_html(rep), encoding="utf-8")
    if out_dir:
        print(f"Rapports HTML écrits dans {out_dir}/")
    print("Rappel : données fictives. CargoTrust ne certifie jamais qu'un document est authentique.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="cargotrust",
                                 description="Pré-contrôle anti-fraude documentaire et anti-BEC (prototype).")
    ap.add_argument("--version", action="version", version=f"cargotrust {__version__}")
    sub = ap.add_subparsers(dest="command", required=True)

    a = sub.add_parser("analyze", help="analyser un PDF (et éventuellement l'e-mail .eml associé)")
    a.add_argument("pdf")
    a.add_argument("--eml", help="e-mail .eml qui accompagnait le document")
    a.add_argument("--registry", help="registre fournisseurs SQLite (défaut : data/synthetic/registry.db)")
    a.add_argument("--format", choices=["text", "json", "html"], default="text")
    a.add_argument("--out", help="fichier de sortie")
    a.add_argument("--llm", action="store_true", help="reformulation optionnelle par LLM (ANTHROPIC_API_KEY)")
    a.add_argument("--fail-on", choices=["medium", "high"],
                   help="code retour 1 si le niveau atteint ce seuil (intégration en chaîne)")
    a.set_defaults(func=cmd_analyze)

    e = sub.add_parser("eval", help="évaluer sur le jeu SYNTHÉTIQUE (metrics.json + docs/results.md)")
    e.add_argument("--data", default=str(DATA))
    e.add_argument("--threshold", type=float, default=None)
    e.set_defaults(func=cmd_eval)

    d = sub.add_parser("demo", help="démonstration hors ligne sur 5 cas")
    d.add_argument("--full", action="store_true", help="afficher les rapports complets")
    d.add_argument("--out", help="dossier où écrire les rapports HTML")
    d.set_defaults(func=cmd_demo)

    g = sub.add_parser("generate", help="(re)générer le jeu de données SYNTHÉTIQUE")
    g.add_argument("--out", default=str(DATA))
    g.add_argument("--seed", type=int, default=2026)
    g.set_defaults(func=cmd_generate)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
