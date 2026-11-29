import sys
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from paytrace.parsers import (ParseError, parse_mt103, parse_pacs008,  # noqa: E402
                              split_mt_messages, split_xml_messages)

XML = (
    '<FIToFICstmrCdtTrf MsgId="PT1"><GrpHdr><MsgId>PT1</MsgId><CreDtTm>2026-11-01T14:07:58</CreDtTm>'
    '<NbOfTxs>1</NbOfTxs></GrpHdr><CdtTrfTxInf><PmtId><EndToEndId>PT1</EndToEndId></PmtId>'
    '<IntrBkSttlmAmt Ccy="USD">114.10</IntrBkSttlmAmt>'
    '<DbtrAgt><FinInstnId><BICFI>QURRCA2AXXX</BICFI></FinInstnId></DbtrAgt>'
    '<Dbtr><Nm>Juniper Holdings 326</Nm><PstlAdr><Ctry>CA</Ctry></PstlAdr></Dbtr>'
    '<DbtrAcct><Id><Othr><Id>371239518426</Id></Othr></Id></DbtrAcct>'
    '<CdtrAgt><FinInstnId><BICFI>EGZQDE2CXXX</BICFI></FinInstnId></CdtrAgt>'
    '<Cdtr><Nm>Cedar &amp; Sons 141</Nm><PstlAdr><Ctry>DE</Ctry></PstlAdr></Cdtr>'
    '<CdtrAcct><Id><Othr><Id>288247887847</Id></Othr></Id></CdtrAcct>'
    '</CdtTrfTxInf></FIToFICstmrCdtTrf>'
)

MT = """{1:F01PMCQCH2CXXX0000000000}{2:I103PZTEFR2CXXXN}{4:
:20:PT2
:23B:CRED
:13C:/SNDTIME/1423+0000
:32A:261101EUR2454,50
:50K:/773797276112
Alder Trading 317
:57A:PZTEFR2CXXX
:59:/977309430654
Lumen Supplies 248
:71A:SHA
-}
"""


def test_pacs008_parses_all_fields():
    r = parse_pacs008(XML)
    assert r["payment_id"] == "PT1" and r["msg_format"] == "pacs.008"
    assert r["amount"] == 114.10 and r["currency"] == "USD"
    assert r["created_ts"] == datetime(2026, 11, 1, 14, 7, 58)
    assert r["creditor_name"] == "Cedar & Sons 141"
    assert r["debtor_country"] == "CA" and r["creditor_country"] == "DE"


def test_pacs008_missing_creditor_account_is_rejected():
    bad = XML.replace("<CdtrAcct><Id><Othr><Id>288247887847</Id></Othr></Id></CdtrAcct>", "")
    with pytest.raises(ParseError, match="CdtrAcct"):
        parse_pacs008(bad)


def test_pacs008_invalid_xml_is_rejected():
    with pytest.raises(ParseError):
        parse_pacs008(XML[:-30])


def test_mt103_parses_all_fields():
    r = parse_mt103(MT)
    assert r["payment_id"] == "PT2" and r["msg_format"] == "MT103"
    assert r["amount"] == 2454.50 and r["currency"] == "EUR"
    assert r["created_ts"] == datetime(2026, 11, 1, 14, 23)
    assert r["debtor_name"] == "Alder Trading 317"
    assert r["creditor_account"] == "977309430654"
    assert r["debtor_country"] == "CH" and r["creditor_country"] == "FR"


def test_mt103_missing_tag_is_rejected():
    with pytest.raises(ParseError, match="32A"):
        parse_mt103(MT.replace(":32A:261101EUR2454,50\n", ""))


def test_split_helpers():
    assert len(split_xml_messages("<Batch>\n" + XML + "\n" + XML + "\n</Batch>")) == 2
    assert len(split_mt_messages(MT + "\n" + MT)) == 2
