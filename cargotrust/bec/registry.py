"""Supplier registry (SQLite): known domains, bank accounts, phones and payment history.

Bank accounts are stored as a fingerprint (SHA-256 truncated) plus a masked display;
the clear account number is not needed to detect a change.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import date
from pathlib import Path

from rapidfuzz import fuzz

from cargotrust.findings import Finding
from cargotrust.validators import bank_account

SCHEMA = """
CREATE TABLE IF NOT EXISTS suppliers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    phone TEXT,
    country TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS supplier_domains (
    supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
    domain TEXT NOT NULL,
    UNIQUE(supplier_id, domain)
);
CREATE TABLE IF NOT EXISTS bank_accounts (
    supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
    fingerprint TEXT NOT NULL,
    masked TEXT,
    first_seen TEXT,
    verified_by TEXT,
    UNIQUE(supplier_id, fingerprint)
);
CREATE TABLE IF NOT EXISTS payments (
    supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
    paid_on TEXT,
    amount REAL,
    currency TEXT,
    fingerprint TEXT
);
"""


def normalize_phone(phone: str | None) -> str:
    digits = re.sub(r"\D", "", phone or "")
    return digits.lstrip("0")


class Registry:
    def __init__(self, path: str | Path = ":memory:"):
        self.path = str(path)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        self.conn.close()

    # --- write -------------------------------------------------------------
    def add_supplier(self, name: str, domains: list[str], phone: str | None = None,
                     accounts: list[str] | None = None, country: str = "DJ",
                     created_at: str | None = None) -> int:
        cur = self.conn.execute(
            "INSERT OR IGNORE INTO suppliers(name, phone, country, created_at) VALUES (?,?,?,?)",
            (name, phone, country, created_at or date.today().isoformat()))
        sid = cur.lastrowid if cur.rowcount else self.conn.execute(
            "SELECT id FROM suppliers WHERE name=?", (name,)).fetchone()["id"]
        for d in domains:
            self.conn.execute("INSERT OR IGNORE INTO supplier_domains VALUES (?,?)", (sid, d.lower()))
        for acc in accounts or []:
            self.add_account(sid, acc, verified_by="rappel téléphonique (historique)")
        self.conn.commit()
        return sid

    def add_account(self, supplier_id: int, account: str, verified_by: str = "",
                    first_seen: str | None = None) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO bank_accounts VALUES (?,?,?,?,?)",
            (supplier_id, bank_account.fingerprint(account), bank_account.mask(account),
             first_seen or date.today().isoformat(), verified_by))
        self.conn.commit()

    def record_payment(self, supplier_id: int, paid_on: str, amount: float, currency: str,
                       account: str) -> None:
        self.conn.execute("INSERT INTO payments VALUES (?,?,?,?,?)",
                          (supplier_id, paid_on, amount, currency, bank_account.fingerprint(account)))
        self.conn.commit()

    # --- read --------------------------------------------------------------
    def suppliers(self) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM suppliers ORDER BY name").fetchall()

    def domains(self, supplier_id: int | None = None) -> list[str]:
        if supplier_id is None:
            rows = self.conn.execute("SELECT domain FROM supplier_domains").fetchall()
        else:
            rows = self.conn.execute("SELECT domain FROM supplier_domains WHERE supplier_id=?",
                                     (supplier_id,)).fetchall()
        return [r["domain"] for r in rows]

    def known_domains(self) -> dict[str, str]:
        rows = self.conn.execute(
            "SELECT d.domain, s.name FROM supplier_domains d JOIN suppliers s ON s.id=d.supplier_id"
        ).fetchall()
        return {r["domain"]: r["name"] for r in rows}

    def accounts(self, supplier_id: int) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM bank_accounts WHERE supplier_id=?",
                                 (supplier_id,)).fetchall()

    def last_payment(self, supplier_id: int) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM payments WHERE supplier_id=? ORDER BY paid_on DESC LIMIT 1",
            (supplier_id,)).fetchone()

    def payment_count(self, supplier_id: int) -> int:
        return self.conn.execute("SELECT COUNT(*) c FROM payments WHERE supplier_id=?",
                                 (supplier_id,)).fetchone()["c"]

    def find_supplier(self, name: str | None = None, domain: str | None = None) -> sqlite3.Row | None:
        if domain:
            row = self.conn.execute(
                "SELECT s.* FROM suppliers s JOIN supplier_domains d ON d.supplier_id=s.id "
                "WHERE d.domain=?", (domain.lower(),)).fetchone()
            if row:
                return row
        if name:
            best, best_score = None, 0.0
            for row in self.suppliers():
                score = fuzz.token_set_ratio(name.lower(), row["name"].lower())
                if score > best_score:
                    best, best_score = row, score
            if best is not None and best_score >= 90:
                return best
        return None

    # --- checks ------------------------------------------------------------
    def check(self, issuer: str | None, doc_domain: str | None, accounts: list[str],
              phone: str | None) -> tuple[list[Finding], sqlite3.Row | None]:
        findings: list[Finding] = []
        supplier = self.find_supplier(issuer, None) or self.find_supplier(None, doc_domain)
        if supplier is None:
            if issuer or accounts:
                findings.append(Finding(
                    "SUPPLIER_UNKNOWN", "bec", "low",
                    f"Émetteur « {issuer or 'non identifié'} » absent du registre fournisseurs : "
                    "aucun historique pour comparer les coordonnées.",
                    {"issuer": issuer, "domain": doc_domain},
                    "Pour un premier paiement, validez les coordonnées bancaires par un appel à un "
                    "numéro obtenu indépendamment (annuaire, contrat), pas celui du document.",
                ))
            return findings, None
        sid = supplier["id"]
        known = self.accounts(sid)
        known_fp = {r["fingerprint"] for r in known}
        for acc in accounts:
            fp = bank_account.fingerprint(acc)
            if known and fp not in known_fp:
                last = self.last_payment(sid)
                findings.append(Finding(
                    "BANK_ACCOUNT_CHANGED", "bec", "high",
                    f"Le compte bancaire {bank_account.mask(acc)} ne figure pas dans l'historique "
                    f"de « {supplier['name']} » (compte(s) connu(s) : "
                    f"{', '.join(r['masked'] for r in known)}).",
                    {"supplier": supplier["name"], "document_account": bank_account.mask(acc),
                     "known_accounts": [r["masked"] for r in known],
                     "payments_in_history": self.payment_count(sid),
                     "last_payment": dict(last) if last else None},
                    "Ne payez pas avant d'avoir rappelé le fournisseur sur le numéro déjà connu "
                    f"({supplier['phone'] or 'registre'}), jamais sur celui du document ou de l'e-mail.",
                ))
        if phone and supplier["phone"] and normalize_phone(phone) != normalize_phone(supplier["phone"]):
            findings.append(Finding(
                "PHONE_CHANGED", "bec", "medium",
                f"Le téléphone indiqué ({phone}) diffère de celui du registre pour "
                f"« {supplier['name']} » ({supplier['phone']}).",
                {"document_phone": phone, "registry_phone": supplier["phone"]},
                "Utilisez exclusivement le numéro du registre pour toute vérification.",
            ))
        domains = self.domains(sid)
        if doc_domain and domains and doc_domain.lower() not in domains:
            findings.append(Finding(
                "SUPPLIER_DOMAIN_MISMATCH", "bec", "medium",
                f"Le domaine e-mail du document ({doc_domain}) n'est pas un domaine connu de "
                f"« {supplier['name']} » ({', '.join(domains)}).",
                {"document_domain": doc_domain, "known_domains": domains},
            ))
        return findings, supplier
