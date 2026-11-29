# 04. Message formats and parsing

Code: [`src/paytrace/parsers.py`](../../src/paytrace/parsers.py) and [`tests/test_parsers.py`](../../tests/test_parsers.py).

## Why parsers are plain Python
A parser takes a text message and returns a dictionary of fields, or raises an error. Keeping it independent of Spark gives three benefits:
1. **Testable in milliseconds** with plain `pytest`.
2. **Reusable.** Spark calls the same function in a UDF.
3. **Debuggable.** You can paste one bad message into a Python shell.

## The common record
Both formats are turned into the same 13 fields (`FIELDS` in `parsers.py`):

`payment_id, msg_format, created_ts, amount, currency, debtor_name, debtor_account, debtor_country, debtor_bic, creditor_name, creditor_account, creditor_country, creditor_bic`

This is the heart of the silver layer: **many input shapes, one output shape**.

## pacs.008 (XML)
One message per line in the file, wrapped in a `<Batch>` element. Here it is with line breaks added:

```xml
<FIToFICstmrCdtTrf MsgId="PT00000217">
  <GrpHdr>
    <MsgId>PT00000217</MsgId>
    <CreDtTm>2026-11-01T23:23:15</CreDtTm>
    <NbOfTxs>1</NbOfTxs>
  </GrpHdr>
  <CdtTrfTxInf>
    <PmtId><EndToEndId>PT00000217</EndToEndId></PmtId>
    <IntrBkSttlmAmt Ccy="USD">114.10</IntrBkSttlmAmt>
    <DbtrAgt><FinInstnId><BICFI>QURRCA2AXXX</BICFI></FinInstnId></DbtrAgt>
    <Dbtr><Nm>Juniper Holdings 326</Nm><PstlAdr><Ctry>CA</Ctry></PstlAdr></Dbtr>
    <DbtrAcct><Id><Othr><Id>371239518426</Id></Othr></Id></DbtrAcct>
    <CdtrAgt><FinInstnId><BICFI>EGZQDE2CXXX</BICFI></FinInstnId></CdtrAgt>
    <Cdtr><Nm>Cedar Logistics 141</Nm><PstlAdr><Ctry>DE</Ctry></PstlAdr></Cdtr>
    <CdtrAcct><Id><Othr><Id>288247887847</Id></Othr></Id></CdtrAcct>
  </CdtTrfTxInf>
</FIToFICstmrCdtTrf>
```

| Element | Meaning | Common field |
|---|---|---|
| `GrpHdr/MsgId` | Message identifier | `payment_id` |
| `GrpHdr/CreDtTm` | When it was created | `created_ts` |
| `IntrBkSttlmAmt` and its `Ccy` attribute | Amount and currency | `amount`, `currency` |
| `DbtrAgt/.../BICFI` | Payer's bank | `debtor_bic` |
| `Dbtr/Nm`, `Dbtr/PstlAdr/Ctry` | Payer name and country | `debtor_name`, `debtor_country` |
| `DbtrAcct/Id/Othr/Id` | Payer account | `debtor_account` |
| `CdtrAgt/.../BICFI` | Payee's bank | `creditor_bic` |
| `Cdtr/Nm`, `Cdtr/PstlAdr/Ctry` | Payee name and country | `creditor_name`, `creditor_country` |
| `CdtrAcct/Id/Othr/Id` | Payee account | `creditor_account` |

## MT103 (text)
Messages are separated by blank lines. Each starts with header blocks `{1:...}{2:...}`, then a text block `{4: ... -}` of numbered tags.

```
{1:F01PMCQCH2CXXX0000000000}{2:I103PZTEFR2CXXXN}{4:
:20:PT00000110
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
```

| Part | Meaning | Common field |
|---|---|---|
| `{1:F01<BIC>...}` | Sender's BIC | `debtor_bic` (country = characters 5 and 6) |
| `{2:I103<BIC>N}` | Receiver's BIC | `creditor_bic` |
| `:20:` | Sender's reference | `payment_id` |
| `:23B:` | Bank operation code (`CRED` = credit transfer) | not used |
| `:13C:` | Time indication, here `/SNDTIME/1423+0000` | the time of `created_ts` |
| `:32A:` | Value date, currency and amount, glued: `261101` + `EUR` + `2454,50` | `created_ts` date, `currency`, `amount` |
| `:50K:` | Ordering customer: `/account` then name | `debtor_account`, `debtor_name` |
| `:57A:` | Beneficiary's bank | not used |
| `:59:` | Beneficiary: `/account` then name | `creditor_account`, `creditor_name` |
| `:71A:` | Who pays the charges (`SHA` = shared) | not used |

Quirks the parser handles:
- The amount uses a **comma** as the decimal mark (`2454,50`), so it replaces `,` with `.`.
- The date is `yymmdd` and the time is only `HHMM`, so MT103 timestamps have **no seconds**. This is why MT messages in the explore output show `:00` seconds.
- There is no country field, so country comes from the BIC.

## How the parsers work

```mermaid
flowchart TD
    A[Raw message text] --> B{Which format?}
    B -->|pacs.008| C[ElementTree parses the XML]
    B -->|MT103| D[Regex finds the header BICs and tags]
    C --> E{Every required element present?}
    D --> F{Every required tag present?}
    E -->|no| X[raise ParseError with the reason]
    F -->|no| X
    E -->|yes| G[Build the common record]
    F -->|yes| G
    G --> H[Convert types: amount to float, time to datetime]
    H -->|bad value| X
    H --> I[Return the record]
```

Splitting a file into messages (also in `parsers.py`):
- `split_xml_messages`: keeps lines that start with `<FIToFICstmrCdtTrf`.
- `split_mt_messages`: splits the file text at every `{1:F01` header start.

### Required fields
- pacs.008: every element in the table above must exist and be non-empty.
- MT103: tags `20`, `32A`, `50K`, `59`, `13C` and both header BICs.

If anything is missing, the parser raises `ParseError("missing field CdtTrfTxInf/CdtrAcct/Id/Othr/Id")`, for example. That message becomes the **reason** in the quarantine table.

## Sequence: one message through the parser
```mermaid
sequenceDiagram
    participant U as silver.py UDF
    participant PM as parse_message
    participant P as parse_pacs008
    participant Q as ParseError handler

    U->>PM: raw text, format
    PM->>P: raw text
    alt valid message
        P-->>PM: dict of 13 fields
        PM-->>U: fields
        U->>U: created_ts to ISO text, error = None
    else a field is missing
        P-->>PM: raises ParseError
        PM-->>U: exception
        U->>Q: all fields None, error = reason text
    end
```

## Design decisions worth knowing
- **Never crash the whole job for one bad message.** The UDF catches `ParseError` and any other exception, and records a reason. One corrupt message among 31,601 must not stop the run.
- **Fail loudly on missing data.** A payment without a creditor account is not silently accepted with a blank. It is quarantined so someone can look at it.
- **Keep the raw text.** Quarantine rows keep `raw_message`, so you can inspect exactly what was received.

## Try it
- In Python: `from paytrace.parsers import parse_mt103` and call it on a message from `data/raw/mt103/`. Then remove the `:59:` lines and see the error.
- Run `pytest tests/test_parsers.py -v` and read each test name.

## Check yourself
1. Why can MT103 timestamps not have seconds?
2. Where does the debtor country come from in MT103, and where in pacs.008?
3. Why does the pipeline keep the raw text of rejected messages?
