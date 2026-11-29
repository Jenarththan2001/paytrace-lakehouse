"""Parsers that turn the two raw message formats into one common record.

Pure Python (no Spark), so they are easy to unit test. Spark applies them in
the silver layer. Anything that cannot be parsed raises ParseError, and the
pipeline sends that message to the quarantine table with the reason.
"""
import re
import xml.etree.ElementTree as ET
from datetime import datetime


class ParseError(Exception):
    pass


FIELDS = [
    "payment_id", "msg_format", "created_ts", "amount", "currency",
    "debtor_name", "debtor_account", "debtor_country", "debtor_bic",
    "creditor_name", "creditor_account", "creditor_country", "creditor_bic",
]


# ---------------------------------------------------------------- splitting
def split_xml_messages(text):
    """One <FIToFICstmrCdtTrf> element per line inside a <Batch>."""
    return [ln.strip() for ln in text.splitlines() if ln.strip().startswith("<FIToFICstmrCdtTrf")]


def split_mt_messages(text):
    """MT messages start with the basic header block {1:..."""
    return [m.strip() for m in re.split(r"(?=\{1:F01)", text) if m.strip().startswith("{1:")]


# ------------------------------------------------------------------ pacs.008
def _text(node, path):
    el = node.find(path)
    if el is None or el.text is None or not el.text.strip():
        raise ParseError(f"missing field {path}")
    return el.text.strip()


def parse_pacs008(raw):
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        raise ParseError(f"invalid xml: {e}")
    amt = root.find("CdtTrfTxInf/IntrBkSttlmAmt")
    if amt is None or not amt.text:
        raise ParseError("missing field IntrBkSttlmAmt")
    try:
        amount = float(amt.text)
        created = datetime.fromisoformat(_text(root, "GrpHdr/CreDtTm"))
    except ValueError as e:
        raise ParseError(f"bad value: {e}")
    tx = "CdtTrfTxInf"
    return {
        "payment_id": _text(root, "GrpHdr/MsgId"),
        "msg_format": "pacs.008",
        "created_ts": created,
        "amount": amount,
        "currency": amt.get("Ccy") or _fail("missing currency"),
        "debtor_name": _text(root, f"{tx}/Dbtr/Nm"),
        "debtor_account": _text(root, f"{tx}/DbtrAcct/Id/Othr/Id"),
        "debtor_country": _text(root, f"{tx}/Dbtr/PstlAdr/Ctry"),
        "debtor_bic": _text(root, f"{tx}/DbtrAgt/FinInstnId/BICFI"),
        "creditor_name": _text(root, f"{tx}/Cdtr/Nm"),
        "creditor_account": _text(root, f"{tx}/CdtrAcct/Id/Othr/Id"),
        "creditor_country": _text(root, f"{tx}/Cdtr/PstlAdr/Ctry"),
        "creditor_bic": _text(root, f"{tx}/CdtrAgt/FinInstnId/BICFI"),
    }


def _fail(msg):
    raise ParseError(msg)


# --------------------------------------------------------------------- MT103
_HDR1 = re.compile(r"\{1:F01([A-Z0-9]{11})")
_HDR2 = re.compile(r"\{2:I103([A-Z0-9]{11})")
_TAG = re.compile(r"^:(\d{2}[A-Z]?):(.*?)(?=^:\d{2}[A-Z]?:|^-\}|\Z)", re.S | re.M)


def parse_mt103(raw):
    h1, h2 = _HDR1.search(raw), _HDR2.search(raw)
    if not h1 or not h2:
        raise ParseError("missing MT header blocks")
    tags = {m.group(1): m.group(2).strip() for m in _TAG.finditer(raw)}
    for t in ("20", "32A", "50K", "59", "13C"):
        if t not in tags:
            raise ParseError(f"missing tag :{t}:")

    m = re.fullmatch(r"(\d{6})([A-Z]{3})([\d,]+)", tags["32A"])
    if not m:
        raise ParseError("bad :32A: field")
    date_s, ccy, amt_s = m.groups()
    t13 = re.search(r"/SNDTIME/(\d{4})", tags["13C"])
    if not t13:
        raise ParseError("bad :13C: field")
    try:
        created = datetime.strptime(date_s + t13.group(1), "%y%m%d%H%M")
        amount = float(amt_s.replace(",", "."))
    except ValueError as e:
        raise ParseError(f"bad value: {e}")

    def party(tag):
        lines = tags[tag].splitlines()
        if len(lines) < 2 or not lines[0].startswith("/"):
            raise ParseError(f"bad party in :{tag}:")
        return lines[0][1:], lines[1].strip()

    d_acct, d_name = party("50K")
    c_acct, c_name = party("59")
    d_bic, c_bic = h1.group(1), h2.group(1)
    return {
        "payment_id": tags["20"],
        "msg_format": "MT103",
        "created_ts": created,
        "amount": amount,
        "currency": ccy,
        "debtor_name": d_name,
        "debtor_account": d_acct,
        "debtor_country": d_bic[4:6],
        "debtor_bic": d_bic,
        "creditor_name": c_name,
        "creditor_account": c_acct,
        "creditor_country": c_bic[4:6],
        "creditor_bic": c_bic,
    }


def parse_message(raw, fmt):
    return parse_pacs008(raw) if fmt == "pacs.008" else parse_mt103(raw)
