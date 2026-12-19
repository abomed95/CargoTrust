"""Parse a .eml: SPF/DKIM/DMARC from Authentication-Results, From/Reply-To/Return-Path gaps."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses, parseaddr
from html import unescape

from cargotrust.findings import Finding


@dataclass
class EmailInfo:
    from_name: str = ""
    from_addr: str = ""
    reply_to: str = ""
    return_path: str = ""
    subject: str = ""
    date: str = ""
    auth: dict = field(default_factory=dict)  # {"spf": "pass", "dkim": "fail", "dmarc": "fail"}
    auth_header_present: bool = False
    body: str = ""
    attachments: list[str] = field(default_factory=list)

    @property
    def from_domain(self) -> str | None:
        return domain_of(self.from_addr)


def domain_of(addr: str | None) -> str | None:
    if addr and "@" in addr:
        return addr.rsplit("@", 1)[1].strip(" <>").lower()
    return None


def _org_domain(domain: str | None) -> str | None:
    if not domain:
        return None
    parts = domain.split(".")
    return ".".join(parts[-2:]) if len(parts) >= 2 else domain


def parse_eml(raw: bytes) -> EmailInfo:
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    info = EmailInfo()
    name, addr = parseaddr(str(msg.get("From", "")))
    info.from_name, info.from_addr = name, addr.lower()
    rt = getaddresses([str(msg.get("Reply-To", ""))])
    info.reply_to = rt[0][1].lower() if rt and rt[0][1] else ""
    info.return_path = parseaddr(str(msg.get("Return-Path", "")))[1].lower()
    info.subject = str(msg.get("Subject", ""))
    info.date = str(msg.get("Date", ""))
    results = msg.get_all("Authentication-Results") or []
    info.auth_header_present = bool(results)
    for res in results:
        for mech in ("spf", "dkim", "dmarc"):
            m = re.search(rf"\b{mech}\s*=\s*(\w+)", str(res), re.IGNORECASE)
            if m and mech not in info.auth:
                info.auth[mech] = m.group(1).lower()
    parts = []
    for part in msg.walk():
        if part.is_multipart():
            continue
        fname = part.get_filename()
        if fname:
            info.attachments.append(fname)
            continue
        ctype = part.get_content_type()
        if ctype in ("text/plain", "text/html"):
            try:
                content = part.get_content()
            except Exception:
                content = part.get_payload(decode=True).decode("utf-8", "replace")
            if ctype == "text/html":
                content = unescape(re.sub(r"<[^>]+>", " ", content))
            parts.append(content)
    info.body = "\n".join(parts)
    return info


def check(info: EmailInfo) -> list[Finding]:
    findings: list[Finding] = []
    if not info.auth_header_present:
        findings.append(Finding(
            "EMAIL_NO_AUTH_RESULTS", "email", "info",
            "Pas d'en-tête Authentication-Results : SPF/DKIM/DMARC non vérifiables sur ce fichier "
            "(export incomplet ou serveur sans filtrage).",
            {},
        ))
    sev_map = {
        "spf": {"fail": "medium", "softfail": "low", "permerror": "low"},
        "dkim": {"fail": "medium", "permerror": "low"},
        "dmarc": {"fail": "high"},
    }
    for mech, levels in sev_map.items():
        status = info.auth.get(mech)
        if status in levels:
            findings.append(Finding(
                f"EMAIL_{mech.upper()}_{status.upper()}", "email", levels[status],
                f"{mech.upper()} = {status} : le serveur destinataire n'a pas pu confirmer que "
                f"l'e-mail provient bien du domaine {info.from_domain}.",
                {"mechanism": mech, "result": status, "from_domain": info.from_domain},
            ))
    if info.auth.get("dkim") == "none" and info.auth.get("dmarc") in (None, "none"):
        findings.append(Finding(
            "EMAIL_WEAK_AUTH", "email", "low",
            "E-mail non signé DKIM et sans politique DMARC : l'expéditeur ne peut pas être authentifié.",
            {"auth": info.auth},
        ))
    fd = info.from_domain
    rd = domain_of(info.reply_to)
    if rd and fd and _org_domain(rd) != _org_domain(fd):
        findings.append(Finding(
            "EMAIL_REPLYTO_MISMATCH", "email", "high",
            f"Les réponses partiraient vers « {info.reply_to} », un domaine différent de "
            f"l'expéditeur affiché ({info.from_addr}) : technique classique de détournement.",
            {"from": info.from_addr, "reply_to": info.reply_to},
            "Ne répondez pas avec « Répondre » ; écrivez à l'adresse connue du fournisseur.",
        ))
    pd = domain_of(info.return_path)
    if pd and fd and _org_domain(pd) != _org_domain(fd):
        findings.append(Finding(
            "EMAIL_RETURNPATH_MISMATCH", "email", "low",
            f"Return-Path ({info.return_path}) différent du domaine expéditeur ({fd}). "
            "Courant avec les plateformes d'envoi, suspect en combinaison avec d'autres signaux.",
            {"from": info.from_addr, "return_path": info.return_path},
        ))
    embedded = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", info.from_name or "")
    if embedded and domain_of(embedded.group(0)) != fd:
        findings.append(Finding(
            "EMAIL_DISPLAYNAME_SPOOF", "email", "medium",
            f"Le nom affiché contient une autre adresse ({embedded.group(0)}) que l'adresse réelle "
            f"({info.from_addr}).",
            {"display_name": info.from_name, "from": info.from_addr},
        ))
    return findings
