"""Synthetic multi-page legal contract generator for offline RAG evaluation."""

from dataclasses import dataclass

import pymupdf


@dataclass(frozen=True)
class SyntheticDocumentSpec:
    """In-memory synthetic PDF specification."""

    document_id: str
    filename: str
    pages: list[str]


def _render_pdf_bytes(pages: list[str]) -> bytes:
    doc = pymupdf.open()
    for page_text in pages:
        page = doc.new_page()
        page.insert_text((50, 50), page_text)
    raw = doc.tobytes()
    doc.close()
    return raw


def build_synthetic_corpus() -> list[tuple[SyntheticDocumentSpec, bytes]]:
    """Build 4 synthetic multi-page contracts containing zero confidential data."""
    specs = [
        SyntheticDocumentSpec(
            document_id="eval-doc-msa",
            filename="synthetic_saas_msa.pdf",
            pages=[
                (
                    "SYNTHETIC MASTER SOFTWARE SERVICES AGREEMENT\n"
                    "1. PARTIES AND EFFECTIVE DATE\n"
                    "1.1 This Master Services Agreement is entered into effective March 1, 2026 "
                    "between Northstar Cloud Inc. ('Provider') and Horizon Manufacturing Ltd. "
                    "('Customer').\n"
                    "1.2 The initial subscription term is twenty-four (24) months from the "
                    "Effective Date.\n"
                    "1.3 Provider grants Customer a non-exclusive license for up to 250 named "
                    "seats.\n"
                    "Page 1 of 4"
                ),
                (
                    "SYNTHETIC MASTER SOFTWARE SERVICES AGREEMENT\n"
                    "2. FEES, PAYMENT TERMS, AND LATE PENALTIES\n"
                    "2.1 Customer shall pay an annual platform fee of USD 48,000 invoiced "
                    "annually in advance.\n"
                    "2.2 All undisputed invoices are payable net thirty (30) days from receipt.\n"
                    "2.3 Overdue balances accrue interest at 1.5% per month or the maximum rate "
                    "permitted.\n"
                    "Page 2 of 4"
                ),
                (
                    "SYNTHETIC MASTER SOFTWARE SERVICES AGREEMENT\n"
                    "3. CONFIDENTIALITY AND INTELLECTUAL PROPERTY\n"
                    "3.1 Receiving Party shall protect Confidential Information using reasonable "
                    "care for five (5) years following expiration or termination.\n"
                    "3.2 Pre-existing Provider technology and analytics models remain Provider "
                    "IP.\n"
                    "3.3 Customer retains sole ownership of all uploaded Customer Data.\n"
                    "Page 3 of 4"
                ),
                (
                    "SYNTHETIC MASTER SOFTWARE SERVICES AGREEMENT\n"
                    "4. LIABILITY CAP, TERMINATION, AND GOVERNING LAW\n"
                    "4.1 Aggregate liability under this Agreement is capped at the fees paid by "
                    "Customer during the twelve (12) months preceding the claim.\n"
                    "4.2 Either party may terminate for uncured material breach after 30 days "
                    "written notice.\n"
                    "4.3 Customer may opt out of automatic annual renewal with 60 days prior "
                    "notice.\n"
                    "4.4 This Agreement is governed by the laws of the State of Delaware.\n"
                    "Page 4 of 4"
                ),
            ],
        ),
        SyntheticDocumentSpec(
            document_id="eval-doc-nda",
            filename="synthetic_mutual_nda.pdf",
            pages=[
                (
                    "SYNTHETIC MUTUAL NON-DISCLOSURE AGREEMENT\n"
                    "1. PURPOSE AND CONFIDENTIAL INFORMATION\n"
                    "1.1 Effective April 10, 2026, Meridian Robotics Corp. and Cedar Biotech LLC "
                    "exchange technical specifications to evaluate a joint R&D partnership.\n"
                    "1.2 Exclusions include information already public, independently developed, "
                    "or received without breach from a third party.\n"
                    "Page 1 of 3"
                ),
                (
                    "SYNTHETIC MUTUAL NON-DISCLOSURE AGREEMENT\n"
                    "2. USE RESTRICTIONS AND STANDARD OF CARE\n"
                    "2.1 Confidential Information may be disclosed strictly on a need-to-know "
                    "basis to employees and advisors bound by written confidentiality "
                    "obligations.\n"
                    "2.2 Recipients shall maintain at least the same degree of care used for "
                    "their own secrets, and never less than a reasonable standard of care.\n"
                    "Page 2 of 3"
                ),
                (
                    "SYNTHETIC MUTUAL NON-DISCLOSURE AGREEMENT\n"
                    "3. TERM, RETURN OF MATERIALS, AND DISPUTE RESOLUTION\n"
                    "3.1 Confidentiality obligations survive termination for three (3) years, "
                    "except for trade secrets which remain protected while still trade secrets.\n"
                    "3.2 Upon written request, Recipients must destroy or return all copies "
                    "within 15 days.\n"
                    "3.3 Unresolved disputes shall be settled by binding arbitration in Chicago, "
                    "Illinois.\n"
                    "Page 3 of 3"
                ),
            ],
        ),
        SyntheticDocumentSpec(
            document_id="eval-doc-emp",
            filename="synthetic_employment_contract.pdf",
            pages=[
                (
                    "SYNTHETIC EXECUTIVE EMPLOYMENT AGREEMENT\n"
                    "1. POSITION, COMPENSATION, AND SIGNING BONUS\n"
                    "1.1 Summit Financial Systems employs Jordan Patel as Vice President of "
                    "Engineering starting May 1, 2026.\n"
                    "1.2 Base salary is USD 210,000 per year payable bi-weekly, plus a one-time "
                    "signing bonus of USD 25,000 subject to 12-month clawback upon voluntary "
                    "resignation.\n"
                    "Page 1 of 3"
                ),
                (
                    "SYNTHETIC EXECUTIVE EMPLOYMENT AGREEMENT\n"
                    "2. BENEFITS, PTO, AND SEVERANCE\n"
                    "2.1 Executive accrues twenty (20) business days of paid time off annually.\n"
                    "2.2 If terminated without Cause, Executive receives six (6) months base "
                    "salary severance and COBRA subsidy conditioned on signing a release.\n"
                    "Page 2 of 3"
                ),
                (
                    "SYNTHETIC EXECUTIVE EMPLOYMENT AGREEMENT\n"
                    "3. INTELLECTUAL PROPERTY AND POST-EMPLOYMENT COVENANTS\n"
                    "3.1 Work product created within the scope of employment is assigned to "
                    "Company.\n"
                    "3.2 Non-solicitation of Company employees extends for twelve (12) months "
                    "post-departure.\n"
                    "3.3 Employment disputes are governed by the laws of the State of New York.\n"
                    "Page 3 of 3"
                ),
            ],
        ),
        SyntheticDocumentSpec(
            document_id="eval-doc-lease",
            filename="synthetic_commercial_lease.pdf",
            pages=[
                (
                    "SYNTHETIC COMMERCIAL OFFICE LEASE\n"
                    "1. PREMISES, TERM, AND RENEWAL OPTION\n"
                    "1.1 Oakridge Properties LP leases Suite 400 (8,500 rentable square feet) to "
                    "Vanguard Legal Consulting LLP for a five (5) year term beginning June 1, "
                    "2026.\n"
                    "1.2 Tenant holds one option to renew for an additional 3-year term with "
                    "180 days notice.\n"
                    "Page 1 of 3"
                ),
                (
                    "SYNTHETIC COMMERCIAL OFFICE LEASE\n"
                    "2. BASE RENT, ESCALATION, AND SECURITY DEPOSIT\n"
                    "2.1 Initial Base Rent is USD 18,500 per month due on the first day of each "
                    "month.\n"
                    "2.2 Base Rent increases by 3.0% annually on each anniversary of the "
                    "Commencement Date.\n"
                    "2.3 Tenant must deliver a cash security deposit of USD 37,000 upon lease "
                    "execution.\n"
                    "Page 2 of 3"
                ),
                (
                    "SYNTHETIC COMMERCIAL OFFICE LEASE\n"
                    "3. MAINTENANCE, INSURANCE, AND DEFAULT\n"
                    "3.1 Tenant maintains commercial general liability insurance of at least USD "
                    "2,000,000.\n"
                    "3.2 Monetary default occurs if rent remains unpaid 10 days after written "
                    "notice.\n"
                    "3.3 Landlord handles structural roof and foundation repairs at Landlord "
                    "expense.\n"
                    "Page 3 of 3"
                ),
            ],
        ),
    ]
    return [(spec, _render_pdf_bytes(spec.pages)) for spec in specs]
