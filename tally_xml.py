"""
tally_xml.py
Builds a Tally (ERP9 / Prime) compatible "Import Data" XML envelope
from a list of transaction dicts: {date, narration, debit, credit, balance}

Debit (money out of the bank) -> Payment voucher
Credit (money into the bank)  -> Receipt voucher

Each voucher has two ledger legs: the bank ledger, and a
counter ledger (defaults to "Suspense" since the real counter
ledger normally needs manual/rule-based classification).
"""

from xml.sax.saxutils import escape


def _amount(v):
    return f"{v:.2f}"


def _voucher_xml(date, vch_type, narration, bank_ledger, bank_amount,
                  bank_deemed_positive, other_ledger, other_amount,
                  other_deemed_positive, vch_number):
    return f"""    <TALLYMESSAGE xmlns:UDF="TallyUDF">
     <VOUCHER VCHTYPE="{escape(vch_type)}" ACTION="Create">
      <DATE>{date}</DATE>
      <NARRATION>{escape(narration)}</NARRATION>
      <VOUCHERTYPENAME>{escape(vch_type)}</VOUCHERTYPENAME>
      <VOUCHERNUMBER>{vch_number}</VOUCHERNUMBER>
      <PARTYLEDGERNAME>{escape(other_ledger)}</PARTYLEDGERNAME>
      <EFFECTIVEDATE>{date}</EFFECTIVEDATE>
      <ALLLEDGERENTRIES.LIST>
       <LEDGERNAME>{escape(bank_ledger)}</LEDGERNAME>
       <ISDEEMEDPOSITIVE>{bank_deemed_positive}</ISDEEMEDPOSITIVE>
       <AMOUNT>{_amount(bank_amount)}</AMOUNT>
      </ALLLEDGERENTRIES.LIST>
      <ALLLEDGERENTRIES.LIST>
       <LEDGERNAME>{escape(other_ledger)}</LEDGERNAME>
       <ISDEEMEDPOSITIVE>{other_deemed_positive}</ISDEEMEDPOSITIVE>
       <AMOUNT>{_amount(other_amount)}</AMOUNT>
      </ALLLEDGERENTRIES.LIST>
     </VOUCHER>
    </TALLYMESSAGE>"""


def build_tally_xml(transactions, company_name, bank_ledger, suspense_ledger="Suspense"):
    messages = []
    vch_number = 1

    for t in transactions:
        date = t["date"]
        narration = t["narration"]
        debit = t.get("debit") or 0.0
        credit = t.get("credit") or 0.0

        if debit > 0:
            # Payment voucher: bank ledger credited (money out), suspense debited
            messages.append(_voucher_xml(
                date=date, vch_type="Payment", narration=narration,
                bank_ledger=bank_ledger, bank_amount=-debit, bank_deemed_positive="Yes",
                other_ledger=suspense_ledger, other_amount=debit, other_deemed_positive="No",
                vch_number=vch_number,
            ))
            vch_number += 1

        if credit > 0:
            # Receipt voucher: bank ledger debited (money in), suspense credited
            messages.append(_voucher_xml(
                date=date, vch_type="Receipt", narration=narration,
                bank_ledger=bank_ledger, bank_amount=credit, bank_deemed_positive="No",
                other_ledger=suspense_ledger, other_amount=-credit, other_deemed_positive="Yes",
                vch_number=vch_number,
            ))
            vch_number += 1

    body = "\n".join(messages)

    xml = f"""<ENVELOPE>
 <HEADER>
  <TALLYREQUEST>Import Data</TALLYREQUEST>
 </HEADER>
 <BODY>
  <IMPORTDATA>
   <REQUESTDESC>
    <REPORTNAME>Vouchers</REPORTNAME>
    <STATICVARIABLES>
     <SVCURRENTCOMPANY>{escape(company_name)}</SVCURRENTCOMPANY>
    </STATICVARIABLES>
   </REQUESTDESC>
   <REQUESTDATA>
{body}
   </REQUESTDATA>
  </IMPORTDATA>
 </BODY>
</ENVELOPE>"""
    return xml
