"""End-to-end pipeline: PDF (+ optional .eml) -> findings -> score -> report."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from cargotrust import __version__
from cargotrust.bec import domain_similarity, email_headers, language_cues
from cargotrust.bec.registry import Registry
from cargotrust.extract import text_extract
from cargotrust.findings import SEVERITIES, Finding
from cargotrust.forensics import pdf_fonts, pdf_metadata, pdf_overlays, pdf_revisions
from cargotrust.pdfmodel import load_bytes
from cargotrust.scoring import engine
from cargotrust.validators import bank_account, bl_format, imo, invoice_math, iso6346

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REGISTRY = REPO_ROOT / "data" / "synthetic" / "registry.db"

GENERIC_ADVICE = {
    "high": "Suspendez le paiement ou la remise de la marchandise : vérifiez le document et les "
            "coordonnées par un canal indépendant (numéro déjà connu, portail du transporteur).",
    "medium": "Procédez à une vérification ciblée des constats ci-dessous avant de valider.",
    "low": "Aucun blocage recommandé ; appliquez la procédure habituelle (double validation des paiements).",
}


@dataclass
class Report:
    file: str
    eml: str | None
    doc_type: str
    language: str
    score: float
    level: str
    level_fr: str
    summary: str
    findings: list[Finding]
    recommendations: list[str]
    contributions: list[dict]
    checks_run: list[str]
    limitations: list[str]
    extracted: dict
    elapsed_ms: int
    version: str = __version__
    llm_summary: str | None = None
    extras: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = {k: v for k, v in self.__dict__.items() if k != "findings"}
        d["findings"] = [f.to_dict() for f in self.findings]
        return d


def _open_registry(registry: Registry | str | Path | None) -> Registry | None:
    if isinstance(registry, Registry):
        return registry
    path = registry or os.environ.get("CARGOTRUST_REGISTRY") or DEFAULT_REGISTRY
    if path and Path(path).exists():
        return Registry(path)
    return None


def analyze(pdf: str | Path | bytes, eml: str | Path | bytes | None = None,
            registry: Registry | str | Path | None = None, config: dict | None = None,
            pdf_name: str | None = None, eml_name: str | None = None) -> Report:
    t0 = time.perf_counter()
    cfg = config or engine.load_config()
    raw = pdf if isinstance(pdf, bytes) else Path(pdf).read_bytes()
    name = pdf_name or (str(pdf) if not isinstance(pdf, bytes) else "document.pdf")
    findings: list[Finding] = []
    checks: list[str] = []
    limitations: list[str] = []

    model = load_bytes(raw, name)
    if model.error:
        findings.append(Finding("PDF_UNREADABLE", "extraction", "medium", model.error, {}))
        limitations.append("Le PDF n'a pas pu être lu : seuls les contrôles de l'e-mail ont été appliqués.")
    doc = text_extract.extract(model) if not model.error else text_extract.ExtractedDocument()

    # --- deterministic business checks ---------------------------------
    checks += ["ISO 6346 (conteneurs)", "IMO (navires)", "IBAN modulo 97",
               "cohérence arithmétique facture", "cohérence VGM", "format B/L"]
    findings += iso6346.check(doc.containers)
    findings += imo.check(doc.imos)
    findings += bank_account.check(doc.ibans)
    findings += invoice_math.check(doc.figures)
    for entry in doc.vgm_entries:
        findings += invoice_math.check_vgm(entry["tare"], entry["cargo_weight"], entry["gross_mass"])
    findings += bl_format.check(doc.fields.get("bl_number"))
    if doc.doc_type == "invoice" and doc.figures.total is None and not model.error:
        findings.append(Finding(
            "EXTRACTION_NO_TOTAL", "extraction", "info",
            "Total de la facture non trouvé : gabarit inconnu, contrôles arithmétiques partiels.", {}))
        limitations.append("Gabarit de facture non reconnu : contrôles arithmétiques partiels.")

    # --- PDF forensics ----------------------------------------------------
    if not model.error:
        checks += ["métadonnées PDF", "révisions incrémentales", "recouvrements (caches blancs)",
                   "cohérence des polices", "pages image sans texte"]
        findings += pdf_metadata.check(model)
        findings += pdf_revisions.check(model)
        findings += pdf_overlays.check(model)
        findings += pdf_fonts.check(model)
        if any(f.code == "PAGE_IMAGE_ONLY" for f in findings):
            limitations.append("Au moins une page est une image sans texte : l'analyse du contenu "
                               "est limitée (pas d'OCR dans ce prototype).")

    # --- supplier registry ------------------------------------------------
    reg = _open_registry(registry)
    supplier = None
    known_domains: dict[str, str] = {}
    if reg is not None:
        checks += ["registre fournisseurs (compte, téléphone, domaine)"]
        known_domains = reg.known_domains()
        reg_findings, supplier = reg.check(doc.fields.get("issuer"), doc.supplier_email_domain,
                                           doc.ibans, doc.fields.get("phone"))
        findings += reg_findings
        if doc.supplier_email_domain:
            findings += domain_similarity.check(doc.supplier_email_domain, known_domains)
    else:
        limitations.append("Registre fournisseurs indisponible : changement de coordonnées "
                           "bancaires non vérifiable.")

    findings += language_cues.check(doc.text, source="le document")

    # --- e-mail -----------------------------------------------------------
    email_info = None
    if eml is not None:
        raw_eml = eml if isinstance(eml, bytes) else Path(eml).read_bytes()
        email_info = email_headers.parse_eml(raw_eml)
        checks += ["SPF/DKIM/DMARC", "From / Reply-To / Return-Path", "indices de langage (e-mail)"]
        findings += email_headers.check(email_info)
        if known_domains:
            checks.append("domaines sosies")
            for dom in {email_info.from_domain, email_headers.domain_of(email_info.reply_to)}:
                findings += domain_similarity.check(dom, known_domains)
        findings += language_cues.check(email_info.subject + "\n" + email_info.body, source="l'e-mail")
        body_ibans = bank_account.find_ibans(email_info.body)
        findings += bank_account.check([i for i in body_ibans if i not in doc.ibans])
        mismatch = [i for i in body_ibans if doc.ibans and i not in doc.ibans]
        if mismatch:
            findings.append(Finding(
                "EMAIL_PDF_IBAN_MISMATCH", "bec", "high",
                f"L'e-mail mentionne un IBAN ({bank_account.mask(mismatch[0])}) différent de celui "
                f"du document ({bank_account.mask(doc.ibans[0])}).",
                {"email_iban": bank_account.mask(mismatch[0]),
                 "document_iban": bank_account.mask(doc.ibans[0])}))
        if reg is not None and body_ibans:
            extra, _ = reg.check(doc.fields.get("issuer"), email_info.from_domain,
                                 [i for i in body_ibans if i not in doc.ibans], None)
            findings += [f for f in extra if f.code == "BANK_ACCOUNT_CHANGED"]
    else:
        limitations.append("Aucun e-mail fourni : contrôles d'authentification (SPF/DKIM/DMARC) "
                           "non effectués.")

    findings = _dedupe(findings)
    result = engine.score(findings, cfg)
    recs = _recommendations(findings, result.level)
    summary = _summary(findings, result, len(checks))
    if reg is not None and not isinstance(registry, Registry):
        reg.close()
    extracted = {
        "issuer": doc.fields.get("issuer"), "email": doc.fields.get("email"),
        "phone": doc.fields.get("phone"), "ibans": [bank_account.mask(i) for i in doc.ibans],
        "containers": doc.containers, "imos": doc.imos, "bl_number": doc.fields.get("bl_number"),
        "vessel": doc.fields.get("vessel"), "total": doc.figures.total,
        "currency": doc.figures.currency, "line_items": len(doc.figures.lines),
        "supplier_in_registry": supplier["name"] if supplier else None,
        "email_from": email_info.from_addr if email_info else None,
        "email_auth": email_info.auth if email_info else None,
        "extraction_method": doc.method,
    }
    return Report(
        file=name, eml=eml_name or (str(eml) if isinstance(eml, (str, Path)) else None),
        doc_type=doc.doc_type, language=doc.language, score=result.score, level=result.level,
        level_fr=result.level_fr, summary=summary, findings=findings, recommendations=recs,
        contributions=result.contributions, checks_run=checks, limitations=limitations,
        extracted=extracted, elapsed_ms=int((time.perf_counter() - t0) * 1000))


def _dedupe(findings: list[Finding]) -> list[Finding]:
    seen, out = set(), []
    for f in findings:
        key = (f.code, f.message)
        if key not in seen:
            seen.add(key)
            out.append(f)
    return sorted(out, key=lambda f: -SEVERITIES.index(f.severity))


def _recommendations(findings: list[Finding], level: str) -> list[str]:
    recs = [GENERIC_ADVICE[level]]
    for f in findings:
        if f.recommendation and f.recommendation not in recs:
            recs.append(f.recommendation)
    return recs


def _summary(findings: list[Finding], result: engine.ScoreResult, n_checks: int) -> str:
    significant = [f for f in findings if f.severity != "info"]
    if not significant:
        return (f"Aucun signal de risque détecté par les {n_checks} contrôles effectués. "
                "Cela ne prouve pas l'authenticité du document : CargoTrust est un pré-contrôle.")
    top = significant[0]
    return (f"Risque {result.level_fr} (score {result.score:.0f}/100) : {len(significant)} "
            f"constat(s). Principal signal : {top.message}")
