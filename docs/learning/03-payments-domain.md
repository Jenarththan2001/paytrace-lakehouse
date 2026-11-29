# 03. Payments domain

You do not need to be a banker, but you need the vocabulary to understand why the rules exist.

## What is a cross-border payment?
A customer in one country sends money to someone in another country. Banks pass **messages** between each other to arrange it. The messages say who pays, who receives, how much, in what currency and when.

```mermaid
sequenceDiagram
    actor S as Sender (debtor)
    participant SB as Sender's bank (debtor agent)
    participant N as Network or correspondent bank
    participant RB as Receiver's bank (creditor agent)
    actor R as Receiver (creditor)

    S->>SB: Pay 1,000 EUR to R
    SB->>N: Payment message (MT103 or pacs.008)
    N->>RB: Forward the message
    RB->>R: Credit the account
    RB-->>SB: Confirmation (not modelled here)
```

PayTrace models only the **payment messages** (the middle arrows), not settlement or confirmation.

## Vocabulary
| Term | Meaning |
|---|---|
| Debtor | The payer |
| Creditor | The payee |
| Debtor agent / creditor agent | The payer's bank and the payee's bank |
| BIC | A bank identifier code, 8 or 11 characters. Characters 5 and 6 are the country code. |
| Corridor | A pair of countries, for example sender country to receiver country |
| FX | Foreign exchange: converting one currency to another |
| Reconciliation | Proving that two sets of records agree |

## Two message formats
Banks are migrating from the older **SWIFT MT** text messages to **ISO 20022** XML messages. Real pipelines must handle both, which is why PayTrace does.

| | MT103 (older) | pacs.008 (ISO 20022) |
|---|---|---|
| Style | Compact text with numbered tags | Structured XML with named elements |
| Meaning of a field | Defined by its tag number | Defined by its element name |
| Richness | Limited field lengths | Much richer, supports detailed party data |
| In this repo | About 30% of messages | About 70% of messages |

Details and a field-by-field comparison are in [04](04-message-formats-and-parsing.md).

**Important:** the XML in this project is a simplified version of `pacs.008`. It uses the real element names but is not a schema-valid ISO 20022 document (no `Document` wrapper or settlement block). It is for learning, not for production use.

## Why monitor payments? Three ideas in plain words
| Idea | What it means | Rule here |
|---|---|---|
| **Structuring** (also called smurfing) | Splitting a large amount into several smaller payments to stay under a reporting threshold | Structuring rule: 3 or more payments between 9,000 and 9,999 USD within 24 hours |
| **Velocity** | An account suddenly making many payments in a very short time | Velocity rule: 6 or more payments in one burst |
| **Sanctions screening** | Checking that no party is on a government sanctions list | Name match against the OFAC SDN list |
| **High-risk jurisdictions** | Extra scrutiny for payments to or from countries named by the financial crime watchdog | Match against the FATF call-for-action list |

The 10,000 USD figure is used as an illustrative reporting threshold (it mirrors the well-known US cash reporting threshold). Real thresholds depend on the country and the rule, so treat ours as an example, not as compliance advice.

## The reference data
| Data | Source | What we use it for | Real? |
|---|---|---|---|
| FX rates | [ECB euro reference rates](https://www.ecb.europa.eu/stats/eurofxref) | Convert every payment to USD | Real |
| Sanctions list | [OFAC SDN list](https://sanctionslist.ofac.treas.gov/Home/static/sdn.html) | Name screening | Real |
| High-risk countries | [FATF lists](https://www.fatf-gafi.org/en/publications/high-risk-and-other-monitored-jurisdictions/more/more-on-high-risk-and-non-cooperative-jurisdictions.html) | Country risk rule | Real, a small hand-kept table |
| Message structure | [ISO 20022](https://www.iso20022.org/iso-20022-message-definitions) and the SWIFT MT103 layout | Shape of the generated messages | Public formats |
| Payments | Our generator | The data being processed | **Synthetic** |

### ECB rates in detail
The ECB publishes, for each working day, how many units of a currency equal **1 euro**. So for USD it publishes how many dollars per euro. Weekends and holidays have no rate, so we carry the last published one forward (**forward fill**). See [07](07-silver-layer.md) for the maths.

Caveat from the ECB itself: the rates are for information, and using them for real transactions is discouraged. For a portfolio project that is fine.

### OFAC SDN list in detail
OFAC (a US Treasury office) publishes the Specially Designated Nationals list as three linked files:
- `sdn.csv`: the main names,
- `add.csv`: addresses,
- `alt.csv`: aliases (other names).

We use the main names and aliases. The files link by an entity number, and OFAC warns that using only one file misses data. We do not need addresses.

The names come from a public list. Because they are real names, the committed dashboard exports exclude party names.

### FATF list in detail
The financial crime watchdog (FATF) publishes two lists after each plenary meeting: a "call for action" list (the most serious) and a list of jurisdictions under increased monitoring. Our table has the call-for-action entries as of June 2025 with an ISO country code (`iso2`) so we can join on the country in each message. These lists change, so refresh the CSV from the FATF page before relying on it.

## Try it
- Open `data/reference/eurofxref-hist.csv` and find a weekend date. Is there a row for it?
- Open the first lines of `ofac_sdn.csv` and `ofac_alt.csv` and find how the entity number links them.

## Check yourself
1. What does it mean that the ECB quotes rates "per 1 euro"?
2. Why does structuring use a window of time and not just one payment?
3. Why do we exclude party names from the exported CSV?
