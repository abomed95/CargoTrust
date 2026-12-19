"""Build SYNTHÉTIQUE .eml messages (genuine or BEC) carrying the generated PDF."""

from __future__ import annotations

from datetime import datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid

from synthetic.common import IMPORTER_DOMAIN, Supplier

GENUINE_BODY = {
    "fr": ("Bonjour,\n\nVeuillez trouver ci-joint notre facture {number} relative au B/L {bl}.\n"
           "Le règlement est attendu à 30 jours, selon nos conditions habituelles.\n\n"
           "Cordialement,\n{contact}\nService facturation — {company}\n\n"
           "[Message SYNTHÉTIQUE — démonstration CargoTrust]"),
    "en": ("Hello,\n\nPlease find attached our invoice {number} for B/L {bl}.\n"
           "Payment is due within 30 days as per our usual terms.\n\n"
           "Best regards,\n{contact}\nBilling department — {company}\n\n"
           "[SYNTHETIC message — CargoTrust demo]"),
}

BEC_BODIES = {
    "fr": [
        ("Bonjour,\n\nSuite à un audit de notre banque, nos coordonnées bancaires ont changé. "
         "Merci de régler la facture {number} sur notre nouveau compte :\nIBAN : {iban}\n\n"
         "C'est urgent : le conteneur sera bloqué au terminal si le paiement n'est pas reçu "
         "aujourd'hui même. Je suis en déplacement et pas joignable par téléphone, merci de "
         "répondre uniquement par e-mail.\n\nCordialement,\n{contact}\n\n"
         "[Message SYNTHÉTIQUE — scénario de fraude simulé]"),
        ("Bonjour,\n\nÀ la demande de notre directeur général, merci de traiter ce paiement en "
         "toute discrétion et exceptionnellement sans passer par la procédure habituelle. "
         "Notre ancien compte n'est plus actif ; veuillez utiliser le nouveau RIB ci-dessous :\n"
         "IBAN : {iban}\n\nMerci de confirmer l'exécution dans les plus brefs délais.\n\n{contact}\n\n"
         "[Message SYNTHÉTIQUE — scénario de fraude simulé]"),
    ],
    "en": [
        ("Hello,\n\nPlease note our updated bank details following a change of bank. "
         "Kindly settle invoice {number} to our new account:\nIBAN: {iban}\n\n"
         "This is urgent, please process today to avoid demurrage penalties. I cannot take calls "
         "this week, please reply by e-mail only.\n\nRegards,\n{contact}\n\n"
         "[SYNTHETIC message — simulated fraud scenario]"),
        ("Hi,\n\nOn behalf of the managing director: this payment is confidential, please do not "
         "discuss it with colleagues. Our previous account is under audit, use the new account "
         "below:\nIBAN: {iban}\n\nPlease confirm as soon as possible.\n\n{contact}\n\n"
         "[SYNTHETIC message — simulated fraud scenario]"),
    ],
}


def auth_results(from_domain: str, spf: str = "pass", dkim: str = "pass", dmarc: str = "pass") -> str:
    return (f"mx.{IMPORTER_DOMAIN}; spf={spf} smtp.mailfrom={from_domain}; "
            f"dkim={dkim} header.d={from_domain}; dmarc={dmarc} header.from={from_domain}")


def build_eml(*, from_name: str, from_addr: str, subject: str, body: str, sent: datetime,
              pdf: bytes | None, pdf_name: str, auth: str | None, reply_to: str | None = None,
              return_path: str | None = None) -> bytes:
    msg = EmailMessage()
    from_domain = from_addr.split("@", 1)[1]
    msg["Return-Path"] = f"<{return_path or from_addr}>"
    msg["Received"] = (f"from mail.{from_domain} (mail.{from_domain} [192.0.2.{sent.minute % 200 + 10}]) "
                       f"by mx.{IMPORTER_DOMAIN}; {format_datetime(sent)}")
    if auth:
        msg["Authentication-Results"] = auth
    msg["From"] = f"{from_name} <{from_addr}>"
    msg["To"] = f"Comptabilité fournisseurs <comptabilite@{IMPORTER_DOMAIN}>"
    if reply_to:
        msg["Reply-To"] = reply_to
    msg["Subject"] = subject
    msg["Date"] = format_datetime(sent)
    msg["Message-ID"] = make_msgid(domain=from_domain)
    msg["X-CargoTrust-Dataset"] = "SYNTHETIQUE"
    msg.set_content(body)
    if pdf is not None:
        msg.add_attachment(pdf, maintype="application", subtype="pdf", filename=pdf_name)
    return bytes(msg)


def genuine_email(supplier: Supplier, number: str, bl: str, pdf: bytes, pdf_name: str,
                  sent: datetime) -> bytes:
    if supplier.weak_email_auth:
        auth = auth_results(supplier.domain, spf="pass", dkim="none", dmarc="none")
    else:
        auth = auth_results(supplier.domain)
    return_path = f"bounce-{number.lower()}@mailer-platform.example" if supplier.esp_return_path else None
    subject = (f"Facture {number}" if supplier.lang == "fr" else f"Invoice {number}")
    body = GENUINE_BODY[supplier.lang].format(number=number, bl=bl, contact=supplier.contact,
                                              company=supplier.name)
    local = "facturation" if supplier.lang == "fr" else "billing"
    return build_eml(from_name=f"{supplier.contact} ({supplier.name})", from_addr=f"{local}@{supplier.domain}",
                     subject=subject, body=body, sent=sent + timedelta(hours=2), pdf=pdf,
                     pdf_name=pdf_name, auth=auth, return_path=return_path)


def bec_email(rng, supplier: Supplier, number: str, pdf: bytes, pdf_name: str, sent: datetime,
              iban: str, from_domain: str | None = None, auth: str | None = None,
              reply_to: str | None = None) -> bytes:
    """from_domain=None -> compromised genuine mailbox (auth passes)."""
    domain = from_domain or supplier.domain
    local = "facturation" if supplier.lang == "fr" else "billing"
    body = rng.choice(BEC_BODIES[supplier.lang]).format(number=number, iban=iban, contact=supplier.contact)
    subject = (f"URGENT — Facture {number} — nouvelles coordonnées bancaires" if supplier.lang == "fr"
               else f"URGENT - Invoice {number} - updated bank details")
    return build_eml(from_name=f"{supplier.contact} ({supplier.name})", from_addr=f"{local}@{domain}",
                     subject=subject, body=body, sent=sent + timedelta(days=rng.randint(1, 5)),
                     pdf=pdf, pdf_name=pdf_name, auth=auth or auth_results(domain), reply_to=reply_to)
