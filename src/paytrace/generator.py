"""Synthetic payment message generator.

Writes, per day:
  data/raw/pacs008/pacs008_<date>.xml   ISO 20022 pacs.008-style batch (simplified)
  data/raw/mt103/mt103_<date>.txt       MT103-style messages
and one ground-truth file:
  data/raw/ground_truth.csv             payment_id, anomaly_type

Injected anomalies (the answer key used to evaluate the detection rules):
  duplicate     the same message sent twice
  malformed     an XML message with a missing mandatory field
  structuring   several transfers just under the reporting threshold from one sender
  velocity      a burst of many transfers within minutes from one sender
  sanctioned    beneficiary name taken from the public OFAC SDN list
  high_risk     beneficiary country on the FATF call-for-action list

All names, accounts and BICs are invented. Message structure follows the public
ISO 20022 and SWIFT MT formats only.

Usage:
    python -m paytrace.generator --days 14 --per-day 2000 --seed 7
"""
import argparse
import csv
import random
from datetime import date, datetime, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
REF = ROOT / "data" / "reference"

THRESHOLD_USD = 10_000
CURRENCIES = ["USD", "EUR", "GBP", "JPY", "CHF", "AUD", "CAD", "SGD", "INR"]
COUNTRIES = ["US", "GB", "DE", "FR", "JP", "CH", "AU", "CA", "SG", "IN", "LK", "AE"]
HIGH_RISK = ["KP", "IR", "MM"]
FIRST = ["Alder", "Birch", "Cedar", "Delta", "Ember", "Fjord", "Garnet", "Harbor",
         "Iris", "Juniper", "Kestrel", "Lumen", "Maple", "Nova", "Onyx", "Pioneer"]
LAST = ["Trading", "Logistics", "Holdings", "Traders", "Exports", "Imports", "Partners",
        "Industries", "Supplies", "Ventures", "Textiles", "Foods"]


def load_sdn_names(limit=300):
    path = REF / "ofac_sdn.csv"
    names = []
    if path.exists():
        with open(path, newline="", encoding="latin-1") as f:
            for row in csv.reader(f):
                if len(row) > 1 and row[1].strip():
                    names.append(row[1].strip())
    return names[:limit] or ["SANCTIONED TEST ENTITY"]


def bic(rng, country):
    return "".join(rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ") for _ in range(4)) + country + "2" + rng.choice("23ABCD") + "XXX"


def party(rng):
    return {
        "name": f"{rng.choice(FIRST)} {rng.choice(LAST)} {rng.randint(1, 400)}",
        "account": "".join(str(rng.randint(0, 9)) for _ in range(12)),
    }


def make_senders(rng, n=400):
    out = []
    for _ in range(n):
        p = party(rng)
        p["country"] = rng.choice(COUNTRIES)
        p["bic"] = bic(rng, p["country"])
        out.append(p)
    return out


def base_payment(rng, senders, day, pid):
    s = rng.choice(senders)
    bc = rng.choice([c for c in COUNTRIES if c != s["country"]])
    ccy = rng.choice(CURRENCIES)
    amount = round(min(rng.lognormvariate(7.2, 1.1), 500_000), 2)
    ts = datetime.combine(day, datetime.min.time()) + timedelta(seconds=rng.randint(0, 86399))
    b = party(rng)
    return {
        "payment_id": pid, "sender": s, "ts": ts, "amount": amount, "ccy": ccy,
        "bene_name": b["name"], "bene_account": b["account"], "bene_country": bc,
        "bene_bic": bic(rng, bc), "anomaly": "",
    }


def reroute(rng, p):
    """After swapping the sender, keep the receiver in a different country."""
    if p["bene_country"] == p["sender"]["country"]:
        p["bene_country"] = rng.choice([c for c in COUNTRIES if c != p["sender"]["country"]])
        p["bene_bic"] = bic(rng, p["bene_country"])


def tag(p, name):
    p["anomaly"] = f'{p["anomaly"]}|{name}' if p["anomaly"] else name


def to_pacs008(p, malformed=False):
    s = p["sender"]
    cdtr_acct = "" if malformed else f"<CdtrAcct><Id><Othr><Id>{p['bene_account']}</Id></Othr></Id></CdtrAcct>"
    return (
        f'<FIToFICstmrCdtTrf MsgId="{p["payment_id"]}"><GrpHdr><MsgId>{p["payment_id"]}</MsgId>'
        f'<CreDtTm>{p["ts"].isoformat()}</CreDtTm><NbOfTxs>1</NbOfTxs></GrpHdr>'
        f'<CdtTrfTxInf><PmtId><EndToEndId>{p["payment_id"]}</EndToEndId></PmtId>'
        f'<IntrBkSttlmAmt Ccy="{p["ccy"]}">{p["amount"]:.2f}</IntrBkSttlmAmt>'
        f'<DbtrAgt><FinInstnId><BICFI>{s["bic"]}</BICFI></FinInstnId></DbtrAgt>'
        f'<Dbtr><Nm>{escape(s["name"])}</Nm><PstlAdr><Ctry>{s["country"]}</Ctry></PstlAdr></Dbtr>'
        f'<DbtrAcct><Id><Othr><Id>{s["account"]}</Id></Othr></Id></DbtrAcct>'
        f'<CdtrAgt><FinInstnId><BICFI>{p["bene_bic"]}</BICFI></FinInstnId></CdtrAgt>'
        f'<Cdtr><Nm>{escape(p["bene_name"])}</Nm><PstlAdr><Ctry>{p["bene_country"]}</Ctry></PstlAdr></Cdtr>'
        f'{cdtr_acct}</CdtTrfTxInf></FIToFICstmrCdtTrf>'
    )


def to_mt103(p):
    s = p["sender"]
    amt = f'{p["amount"]:.2f}'.replace(".", ",")
    return (
        f'{{1:F01{s["bic"]}0000000000}}{{2:I103{p["bene_bic"]}N}}{{4:\n'
        f':20:{p["payment_id"]}\n:23B:CRED\n'
        f':13C:/SNDTIME/{p["ts"].strftime("%H%M")}+0000\n'
        f':32A:{p["ts"].strftime("%y%m%d")}{p["ccy"]}{amt}\n'
        f':50K:/{s["account"]}\n{s["name"]}\n'
        f':57A:{p["bene_bic"]}\n'
        f':59:/{p["bene_account"]}\n{p["bene_name"]}\n'
        f':71A:SHA\n-}}\n'
    )


def generate(days, per_day, seed, start):
    rng = random.Random(seed)
    senders = make_senders(rng)
    sdn = load_sdn_names()
    (RAW / "pacs008").mkdir(parents=True, exist_ok=True)
    (RAW / "mt103").mkdir(parents=True, exist_ok=True)
    truth, counter = [], 0

    for d in range(days):
        day = start + timedelta(days=d)
        payments = []
        for _ in range(per_day):
            counter += 1
            payments.append(base_payment(rng, senders, day, f"PT{counter:08d}"))

        # injected anomalies
        for _ in range(max(1, per_day // 100)):  # structuring
            s = rng.choice(senders)
            for k in range(rng.randint(3, 6)):
                counter += 1
                p = base_payment(rng, senders, day, f"PT{counter:08d}")
                p.update(sender=s, ccy="USD", amount=round(rng.uniform(9_000, 9_900), 2))
                reroute(rng, p)
                tag(p, "structuring")
                payments.append(p)
        for _ in range(max(1, per_day // 150)):  # velocity
            s = rng.choice(senders)
            t0 = rng.randint(0, 80000)
            for k in range(rng.randint(8, 15)):
                counter += 1
                p = base_payment(rng, senders, day, f"PT{counter:08d}")
                p["ts"] = datetime.combine(day, datetime.min.time()) + timedelta(seconds=t0 + k * rng.randint(20, 90))
                p.update(sender=s)
                reroute(rng, p)
                tag(p, "velocity")
                payments.append(p)
        for p in rng.sample(payments, max(1, per_day // 200)):  # sanctioned
            p.update(bene_name=rng.choice(sdn))
            tag(p, "sanctioned")
        for p in rng.sample([x for x in payments if not x["anomaly"]], max(1, per_day // 200)):  # high risk
            hr_country = rng.choice(HIGH_RISK)
            p.update(bene_country=hr_country, bene_bic=bic(rng, hr_country))
            tag(p, "high_risk")

        rng.shuffle(payments)
        xml_rows, mt_rows = [], []
        for p in payments:
            # roughly 70% of messages are pacs.008, 30% MT103
            is_xml = rng.random() < 0.7
            malformed = is_xml and not p["anomaly"] and rng.random() < 0.01
            if malformed:
                p["anomaly"] = "malformed"
            (xml_rows if is_xml else mt_rows).append((p, malformed))
            truth.append((p["payment_id"], p["anomaly"] or "clean"))
        # duplicates: re-send some messages
        for p, m in rng.sample(xml_rows, max(1, len(xml_rows) // 100)):
            xml_rows.append((dict(p), m))
            truth.append((p["payment_id"] + "#dup", "duplicate"))

        rng.shuffle(xml_rows)
        with open(RAW / "pacs008" / f"pacs008_{day}.xml", "w", encoding="utf-8") as f:
            f.write("<Batch>\n" + "\n".join(to_pacs008(p, m) for p, m in xml_rows) + "\n</Batch>\n")
        with open(RAW / "mt103" / f"mt103_{day}.txt", "w", encoding="utf-8") as f:
            f.write("\n".join(to_mt103(p) for p, _ in mt_rows))

    with open(RAW / "ground_truth.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["payment_id", "anomaly_type"])
        w.writerows(truth)
    return counter


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--per-day", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--start", type=date.fromisoformat, default=date(2026, 11, 1))
    a = ap.parse_args()
    n = generate(a.days, a.per_day, a.seed, a.start)
    print(f"Generated {n} base payments plus injected anomalies in {RAW}")
