"""Headings of the printed QR-bill in the five correspondence languages.

Source of truth: Swiss Implementation Guidelines QR-bill v2.4, Annex C,
table "Designations in the payment part and receipt", cross-checked against
the Style Guide QR-bill v1.1.

The headings are mandatory and must not be altered (IG QR-bill 3.2): a
deviation can cause the payment to fail or to incur charges.  Romansh became
an official option on 2026-01-01.
"""

from __future__ import annotations

from .model import Language

__all__ = ["LABELS", "label", "NOTIFICATION_TEXTS"]

#: label key -> language code -> text
LABELS: dict[str, dict[str, str]] = {
    "payment_part": {
        "de": "Zahlteil",
        "fr": "Section paiement",
        "it": "Sezione pagamento",
        "en": "Payment part",
        "rm": "Part da pajament",
    },
    "receipt": {
        "de": "Empfangsschein",
        "fr": "Récépissé",
        "it": "Ricevuta",
        "en": "Receipt",
        "rm": "Quittanza",
    },
    "account_payable_to": {
        "de": "Konto / Zahlbar an",
        "fr": "Compte / Payable à",
        "it": "Conto / Pagabile a",
        "en": "Account / Payable to",
        "rm": "Conto / Da pajar a",
    },
    "reference": {
        "de": "Referenz",
        "fr": "Référence",
        "it": "Riferimento",
        "en": "Reference",
        "rm": "Referenza",
    },
    "additional_information": {
        "de": "Zusätzliche Informationen",
        "fr": "Informations supplémentaires",
        "it": "Informazioni supplementari",
        "en": "Additional information",
        "rm": "Infurmaziuns supplementaras",
    },
    "payable_by": {
        "de": "Zahlbar durch",
        "fr": "Payable par",
        "it": "Pagabile da",
        "en": "Payable by",
        "rm": "Da pajar da",
    },
    "payable_by_name_address": {
        "de": "Zahlbar durch (Name/Adresse)",
        "fr": "Payable par (nom/adresse)",
        "it": "Pagabile da (nome/indirizzo)",
        "en": "Payable by (name/address)",
        "rm": "Da pajar da (num/adressa)",
    },
    "currency": {
        "de": "Währung",
        "fr": "Monnaie",
        "it": "Valuta",
        "en": "Currency",
        "rm": "Valuta",
    },
    "amount": {
        "de": "Betrag",
        "fr": "Montant",
        "it": "Importo",
        "en": "Amount",
        "rm": "Import",
    },
    "acceptance_point": {
        "de": "Annahmestelle",
        "fr": "Point de dépôt",
        "it": "Punto di accettazione",
        "en": "Acceptance point",
        "rm": "Post da recepziun",
    },
    "separate_before_paying_in": {
        "de": "Vor der Einzahlung abzutrennen",
        "fr": "A détacher avant le versement",
        "it": "Da staccare prima del versamento",
        "en": "Separate before paying in",
        "rm": "Da distatgar avant che pajar",
    },
    "do_not_use_for_payment": {
        "de": "NICHT ZUR ZAHLUNG VERWENDEN",
        "fr": "NE PAS UTILISER POUR LE PAIEMENT",
        "it": "NON UTILIZZARE PER IL PAGAMENTO",
        "en": "DO NOT USE FOR PAYMENT",
        "rm": "BETG DUVRAR PER IL PAJAMENT",
    },
}

#: The exact wordings accepted in the unstructured message of a bill that is
#: issued for information only (IG QR-bill 4.4).  Such a bill carries the
#: amount 0.00.
NOTIFICATION_TEXTS: frozenset[str] = frozenset(
    LABELS["do_not_use_for_payment"].values()
)


def label(key: str, language: Language | str) -> str:
    """Return the heading ``key`` in ``language``."""
    lang = language.value if isinstance(language, Language) else str(language).lower()
    try:
        return LABELS[key][lang]
    except KeyError as exc:
        raise KeyError(f"no label {key!r} for language {lang!r}") from exc
