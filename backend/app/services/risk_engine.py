"""Risk detection engine - keyword scanning + consistency checks + multilingual support."""

import re
import logging
from typing import List, Dict, Any, Optional

from app.config import settings

logger = logging.getLogger(__name__)


# Bank-friendly explanations for keyword groups
KEYWORD_EXPLANATIONS: Dict[str, Dict[str, str]] = {
    # --- HIGH RISK ---
    "mortgage": {
        "title": "Mortgage/Charge Reference Found",
        "description": "The document references a mortgage or charge on the property. This indicates the property may have an existing financial encumbrance that could affect clear title transfer.",
        "recommendation": (
            "Steps: (1) Identify the lender/institution holding the mortgage from the document or the Encumbrance Certificate (EC). "
            "(2) Obtain a mortgage discharge/release certificate (Form No. 17 under the Indian Registration Act) from the lender confirming full repayment. "
            "(3) Verify that the discharge is recorded in the EC by checking with the Sub-Registrar's office. "
            "(4) Obtain a No Objection Certificate (NOC) and No Dues Certificate from the lending institution. "
            "(5) If the mortgage is with another bank, ensure the original title deeds are returned to the borrower. "
            "Legal Ref: Section 58 of the Transfer of Property Act, 1882 governs mortgages. "
            "Risk: If the bank proceeds without clearing the existing mortgage, the property will have dual charges, and the bank's security interest may be subordinate to the prior mortgagee."
        ),
    },
    "hypothecation": {
        "title": "Hypothecation Reference Found",
        "description": "Property appears to be hypothecated (pledged as security without transfer of possession). This creates a charge in favor of the lender.",
        "recommendation": (
            "Steps: (1) Identify the institution holding the hypothecation charge. "
            "(2) Obtain a hypothecation release letter confirming the charge has been satisfied. "
            "(3) Verify with the Registrar of Companies (ROC) if the charge was registered under Section 77 of the Companies Act, 2013, and confirm satisfaction filing (Form CHG-4). "
            "(4) Obtain NOC from the charge holder. "
            "Risk: An uncleared hypothecation means the property is already pledged as security. The bank's new charge will be secondary."
        ),
    },
    "charge created": {
        "title": "Charge Created on Property",
        "description": "A charge has been created on this property, indicating it is used as security for a financial obligation.",
        "recommendation": (
            "Steps: (1) Identify the charge holder (bank, financial institution, or government body). "
            "(2) Obtain a Charge Satisfaction Certificate confirming the obligation has been fully discharged. "
            "(3) Verify satisfaction with the Sub-Registrar's office and check the latest EC for the discharge entry. "
            "(4) If the charge is with a company, verify Form CHG-4 (charge satisfaction) is filed with the ROC. "
            "Legal Ref: Sections 77-87 of the Companies Act, 2013 and Section 100 of the Transfer of Property Act. "
            "Risk: An active charge means the property is encumbered; the bank cannot create a first charge for the new loan."
        ),
    },
    "equitable mortgage": {
        "title": "Equitable Mortgage Detected",
        "description": "Property title deeds may have been deposited with a lender as security (equitable mortgage). This is common in India and creates a valid charge without a formal mortgage deed.",
        "recommendation": (
            "Steps: (1) Check if the original title deeds are currently held by another lender. "
            "(2) Obtain a written confirmation from the borrower regarding the status of the equitable mortgage. "
            "(3) If cleared, obtain the original title deeds back from the prior lender along with a release letter. "
            "(4) Verify the release in the latest EC from the Sub-Registrar's office. "
            "Legal Ref: Section 58(f) of the Transfer of Property Act, 1882 recognizes mortgage by deposit of title deeds. "
            "Risk: If title deeds are still with another lender, the bank cannot take physical possession of original documents, weakening its security."
        ),
    },
    "court order": {
        "title": "Court Order Reference",
        "description": "A court order related to this property has been referenced. The property may be subject to judicial directions that restrict transfer or use.",
        "recommendation": (
            "Steps: (1) Obtain a certified copy of the court order from the relevant court's copy section (District Court, High Court, or Civil Court). "
            "(2) Identify the case number, parties involved, and the specific directions issued. "
            "(3) Check with the court registry whether the order is still in force or has been modified/vacated on appeal. "
            "(4) If the order restricts sale or transfer, DO NOT proceed until the restriction is lifted. "
            "(5) Obtain a legal opinion from the bank's panel advocate on the impact of the order. "
            "Risk: Financing a property subject to an adverse court order may render the bank's security interest void or unenforceable."
        ),
    },
    "court case": {
        "title": "Court Case / Legal Proceedings",
        "description": "Reference to an ongoing or past court case involving this property. Legal proceedings can create encumbrances or restrictions.",
        "recommendation": (
            "Steps: (1) Note the case number, court name, and parties from the document. "
            "(2) Search the court's online case status portal (e.g., eCourts at ecourts.gov.in) to check if the case is pending, disposed, or appealed. "
            "(3) Obtain a certified copy of the judgment/order if disposed. "
            "(4) If pending, check for any interim orders (stay, injunction) that affect the property. "
            "(5) Obtain a legal opinion on whether the pending litigation creates a risk for the bank's security. "
            "Risk: A pending case can result in adverse orders at any time, potentially affecting the bank's ability to enforce its charge."
        ),
    },
    "litigation": {
        "title": "Litigation Reference",
        "description": "The property is referenced in connection with litigation. Active litigation creates uncertainty about clear title.",
        "recommendation": (
            "Steps: (1) Identify the nature of litigation — civil suit, criminal complaint, revenue dispute, or family matter. "
            "(2) Search eCourts (ecourts.gov.in) or the concerned High Court's website for case status. "
            "(3) Obtain copies of the plaint/petition and any interim orders passed. "
            "(4) Check if a lis pendens notice has been filed under Section 52 of the Transfer of Property Act. "
            "(5) Get a detailed legal opinion from the bank's panel advocate on the merits and likely outcome. "
            "Legal Ref: Section 52 of the Transfer of Property Act (doctrine of lis pendens). "
            "Risk: Any transfer during active litigation is subject to the court's final decision; the bank may lose its security if the court rules against the borrower."
        ),
    },
    "injunction": {
        "title": "Injunction Order Referenced",
        "description": "An injunction (court order restraining action) has been referenced. This may prevent the sale, transfer, or mortgage of the property.",
        "recommendation": (
            "HALT: Do NOT proceed with the loan until the injunction status is confirmed. "
            "Steps: (1) Obtain a certified copy of the injunction order from the court. "
            "(2) Check if it is a temporary (ad interim) or permanent injunction. "
            "(3) Verify with the court registry whether it is still in force or has been vacated/modified. "
            "(4) If the injunction specifically restrains sale, mortgage, or creation of third-party rights, the bank CANNOT create a charge. "
            "Legal Ref: Order 39 Rules 1 & 2 of the Code of Civil Procedure (CPC), 1908. "
            "Risk: Creating a mortgage on an injuncted property is contempt of court and the charge will be legally void."
        ),
    },
    "interim order": {
        "title": "Interim Court Order",
        "description": "An interim/temporary court order has been referenced. This may temporarily restrict property dealings until the case is decided.",
        "recommendation": (
            "Steps: (1) Obtain a certified copy of the interim order from the court. "
            "(2) Check the exact scope — whether it restricts sale, transfer, mortgage, or all dealings. "
            "(3) Verify with the court registry if the order is still subsisting or has been vacated. "
            "(4) Check if the main suit is still pending or has been disposed of (which would dissolve the interim order). "
            "(5) DO NOT proceed if the interim order restricts creation of charges or encumbrances. "
            "Risk: Violating an interim order constitutes contempt of court; any transaction in breach is voidable."
        ),
    },
    "stay order": {
        "title": "Stay Order on Property",
        "description": "A stay order has been issued, which temporarily halts certain actions related to this property.",
        "recommendation": (
            "Steps: (1) Obtain a certified copy of the stay order from the issuing court. "
            "(2) Identify what is stayed — registration, sale, transfer, demolition, or possession. "
            "(3) Check with the court whether the stay is still operative or has been vacated. "
            "(4) Confirm the duration — whether it is until further orders or for a fixed period. "
            "(5) If the stay prevents registration or transfer, the bank cannot secure its charge. "
            "Risk: Proceeding despite a stay order is contempt of court; the mortgage registration will be refused by the Sub-Registrar."
        ),
    },
    "attachment": {
        "title": "Property Attachment",
        "description": "The property may be attached by a court or government authority. Attached properties cannot be legally transferred until the attachment is lifted.",
        "recommendation": (
            "Steps: (1) Obtain a certified copy of the attachment order from the issuing court or revenue authority. "
            "(2) Determine the type — court attachment (Order 21 CPC), revenue recovery attachment, or income tax attachment (Section 281 of IT Act). "
            "(3) Check current status — whether the attachment is still active, vacated, or expired — via the court registry or revenue office. "
            "(4) If lifted, obtain the release/withdrawal order and verify its recording in the Encumbrance Certificate (EC). "
            "(5) Confirm with the Sub-Registrar's office that no fresh attachment has been issued since the EC was generated. "
            "Legal Ref: Section 64 of the CPC — attached property cannot be transferred; any such transaction is void. "
            "Risk: If the bank proceeds without clearing the attachment, the loan security is legally unenforceable and the bank cannot auction the property."
        ),
    },
    "lis pendens": {
        "title": "Lis Pendens (Pending Suit)",
        "description": "A lis pendens notice indicates a lawsuit is pending that directly affects this property. Any transfer during pendency is subject to the court's final outcome.",
        "recommendation": (
            "Steps: (1) Identify the suit number, court, and parties from the document or EC. "
            "(2) Obtain the plaint/petition to understand the claims being made. "
            "(3) Check the current status on eCourts (ecourts.gov.in) — is it pending, listed for hearing, or disposed? "
            "(4) Verify if a lis pendens endorsement has been made in the revenue records or with the Sub-Registrar. "
            "(5) Obtain a legal opinion on the likely outcome and its impact on the property title. "
            "Legal Ref: Section 52 of the Transfer of Property Act, 1882 — transfers during pending suit are subject to the court's decision. "
            "Risk: If the court rules against the borrower, the bank's mortgage becomes subject to that ruling and may be defeated entirely."
        ),
    },
    "caveat": {
        "title": "Caveat Filed",
        "description": "A caveat has been filed, which is a legal notice to prevent any proceedings without notifying the caveator. This suggests an active dispute or competing claim.",
        "recommendation": (
            "Steps: (1) Identify the caveator (person who filed the caveat) and their relationship to the property. "
            "(2) Obtain details of the caveat from the court where it was filed. "
            "(3) Determine the underlying claim — boundary dispute, ownership claim, inheritance issue, etc. "
            "(4) Check if any suit has been filed subsequent to the caveat. "
            "(5) Resolve the underlying dispute or obtain a written withdrawal of the caveat before proceeding. "
            "Legal Ref: Section 148A of the CPC governs caveats. "
            "Risk: A caveat indicates someone is preparing to challenge the title; proceeding without resolution exposes the bank to title defect risk."
        ),
    },
    "decree": {
        "title": "Court Decree Referenced",
        "description": "A court decree (final judgment) has been referenced in connection with this property. Decrees can transfer ownership, create charges, or impose restrictions.",
        "recommendation": (
            "Steps: (1) Obtain a certified copy of the decree from the court's copy section. "
            "(2) Identify the decree type — preliminary decree, final decree, consent decree, or decree in execution. "
            "(3) Verify if the decree has been fully executed or if execution proceedings are pending. "
            "(4) Check if the decree has been appealed (appeal would suspend its effect). "
            "(5) If the decree transfers ownership or creates rights in favor of a third party, verify how this affects the borrower's title. "
            "Legal Ref: Sections 2(2) and 36-74 of the CPC deal with decrees and their execution. "
            "Risk: An unexecuted decree or an appealed decree creates title uncertainty; the bank should not rely on a title derived from an unappealed/unexecuted decree."
        ),
    },
    "benami": {
        "title": "Potential Benami Transaction",
        "description": "Reference to benami transaction detected. Under the Benami Transactions (Prohibition) Amendment Act, 2016, properties held benami (in another person's name with funds from another) are illegal and can be confiscated by the government.",
        "recommendation": (
            "CRITICAL — STOP PROCESSING. "
            "Steps: (1) Immediately flag this case to the bank's legal department and compliance officer. "
            "(2) Verify the source of funds for all transactions in the ownership chain. "
            "(3) Check if the property has been notified under Section 24 of the Benami Transactions Act by the Initiating Officer. "
            "(4) Verify with the Adjudicating Authority under the Act whether any proceedings are pending. "
            "(5) Obtain a sworn affidavit from the borrower declaring that the property is not benami. "
            "Legal Ref: Benami Transactions (Prohibition) Amendment Act, 2016 — punishment up to 7 years imprisonment and confiscation. "
            "Risk: If the property is benami, the government can confiscate it at any time. The bank's entire security interest will be wiped out, and the bank may face regulatory action for aiding a benami transaction."
        ),
    },
    "adverse possession": {
        "title": "Adverse Possession Claim",
        "description": "Reference to adverse possession — someone may be claiming ownership through continuous unauthorized occupation for 12+ years (private land) or 30+ years (government land). This can extinguish the title of the registered owner.",
        "recommendation": (
            "Steps: (1) Conduct a physical site visit to verify who is in actual possession of the property. "
            "(2) Check with the local revenue office (Tahsildar) for possession records and mutation entries. "
            "(3) Verify if any adverse possession suit has been filed in the local courts (search eCourts). "
            "(4) Obtain sworn affidavits from neighbours regarding who has been in continuous possession. "
            "(5) If an adverse possession claim exists, obtain a legal opinion on its validity and stage. "
            "Legal Ref: Article 65 of the Limitation Act, 1963 — 12 years for private land, 30 years for government land. "
            "Risk: A successful adverse possession claim defeats the registered owner's title entirely; the bank's mortgage becomes worthless."
        ),
    },
    "disputed property": {
        "title": "Property Marked as Disputed",
        "description": "The document explicitly references this as a disputed property. Multiple parties may claim ownership or rights.",
        "recommendation": (
            "HALT — Do NOT sanction the loan until the dispute is fully resolved. "
            "Steps: (1) Identify all parties claiming interest in the property. "
            "(2) Check all local courts (civil, revenue, and family courts) for pending suits related to this property. "
            "(3) Obtain a Dispute-Free Certificate or legal opinion from the bank's panel advocate. "
            "(4) Verify with the revenue authority (Tahsildar's office) if any objections are recorded against the property. "
            "(5) Check the mutation register for competing claims. "
            "Risk: Financing a disputed property exposes the bank to total loss of security if the dispute is resolved against the borrower."
        ),
    },
    "title dispute": {
        "title": "Title Dispute",
        "description": "There is a dispute regarding the title (ownership rights) of this property. Title disputes can invalidate the entire ownership chain.",
        "recommendation": (
            "Steps: (1) Trace the complete chain of title from the present owner back at least 30 years. "
            "(2) Verify each link in the chain — sale deeds, partition deeds, succession certificates, etc. "
            "(3) Search eCourts for any pending title suits involving this property or its survey number. "
            "(4) Check revenue records (RTC/Patta/Khata) for the current recorded owner. "
            "(5) Obtain a title investigation report from the bank's panel advocate covering the full 30-year chain. "
            "Risk: If the borrower's title is defective, the mortgage is void; the bank cannot enforce its charge or auction the property."
        ),
    },
    "forged": {
        "title": "Forgery Reference",
        "description": "The document contains a reference to forgery, which may indicate fraudulent documents in the chain of title.",
        "recommendation": (
            "CRITICAL — ESCALATE IMMEDIATELY. "
            "Steps: (1) Flag this to the bank's fraud prevention team and legal department. "
            "(2) Obtain certified copies of all documents in the chain of title directly from the Sub-Registrar's office. "
            "(3) Cross-verify the document details (registration number, date, book/volume) with the Sub-Registrar's records. "
            "(4) If any document appears forged, file an FIR under Section 465/468/471 of the Indian Penal Code. "
            "(5) Conduct an independent title search to verify the complete ownership chain. "
            "Risk: If any document in the chain is forged, the entire title is defective; the bank may face criminal liability if it knowingly accepts forged documents as security."
        ),
    },
    "fraudulent": {
        "title": "Fraud Reference",
        "description": "The document contains a reference to fraud in connection with the property or transaction.",
        "recommendation": (
            "CRITICAL — ESCALATE IMMEDIATELY. "
            "Steps: (1) Report to the bank's compliance and fraud prevention department. "
            "(2) Conduct independent verification of all transaction documents with the Sub-Registrar's office. "
            "(3) Verify the identity of all parties through Aadhaar/PAN authentication. "
            "(4) Cross-check the sale consideration with market value (guidance value) to detect undervaluation or overvaluation. "
            "(5) Obtain a fresh title search report from an independent advocate. "
            "Legal Ref: Section 17 of the Indian Contract Act (fraud vitiates consent), Section 420 IPC (cheating). "
            "Risk: Loans secured against fraudulently obtained property are irrecoverable; the bank may face regulatory penalties under RBI guidelines."
        ),
    },
    "government acquisition": {
        "title": "Government Land Acquisition",
        "description": "Property may be subject to government acquisition proceedings under the Right to Fair Compensation and Transparency in Land Acquisition, Rehabilitation and Resettlement Act, 2013 (LARR Act).",
        "recommendation": (
            "Steps: (1) Check with the District Collector's office and the concerned Land Acquisition Officer for any Section 11 notification (preliminary notification). "
            "(2) Search the state gazette for acquisition notifications referencing this survey number or locality. "
            "(3) Verify with the local revenue authority (Tahsildar) if any acquisition proceedings are pending. "
            "(4) If a Section 19 declaration (final acquisition) has been published, the property CANNOT be mortgaged. "
            "(5) Even at the preliminary notification stage, the property value may diminish significantly. "
            "Legal Ref: LARR Act, 2013 — Section 11 (preliminary notification), Section 19 (declaration of acquisition). "
            "Risk: Acquired property vests in the government; the bank will lose its entire security interest, and compensation (if any) goes to the original owner, not the bank."
        ),
    },
    "land acquisition": {
        "title": "Land Acquisition Notice",
        "description": "A land acquisition notice or reference has been found. The property may be earmarked for government/public purpose.",
        "recommendation": (
            "Steps: (1) Check the official gazette and the District Collector's office for acquisition notifications (Section 11 of LARR Act, 2013). "
            "(2) Verify with the Tahsildar's office and the local planning authority (BDA/BMRDA/equivalent). "
            "(3) Check if acquisition compensation has been awarded or deposited in court. "
            "(4) If the property falls within the acquisition zone, DO NOT proceed with the loan. "
            "Legal Ref: Right to Fair Compensation and Transparency in Land Acquisition Act, 2013. "
            "Risk: Government acquisition extinguishes all private rights including mortgage; the bank's charge becomes worthless."
        ),
    },
    # --- MEDIUM RISK ---
    "encumbrance": {
        "title": "Encumbrance Reference",
        "description": "An encumbrance (claim or liability on the property) has been referenced. This needs verification to determine if it is active or discharged.",
        "recommendation": (
            "Steps: (1) Obtain the latest Encumbrance Certificate (EC) covering a minimum of 13 years (recommended 30 years) from the Sub-Registrar's office. "
            "(2) Review every entry in the EC — sales, mortgages, releases, leases, court orders, and attachments. "
            "(3) For each active encumbrance, obtain the corresponding release/discharge document. "
            "(4) Verify that there are no gaps in the EC period (sometimes ECs are issued for partial periods). "
            "(5) Cross-check the EC with the current ownership chain to ensure consistency. "
            "Legal Ref: Section 57 of the Indian Registration Act, 1908 — the Sub-Registrar maintains the Encumbrance Register. "
            "Risk: Undisclosed or active encumbrances can make the bank's charge secondary or unenforceable."
        ),
    },
    "lien": {
        "title": "Lien on Property",
        "description": "A lien (right to retain property until a debt is paid) has been referenced. Liens can be created by banks, government agencies, or contractors.",
        "recommendation": (
            "Steps: (1) Identify who holds the lien and the underlying obligation. "
            "(2) Verify the current status — whether the debt has been paid and the lien is satisfied. "
            "(3) Obtain a lien release letter from the lien holder. "
            "(4) Check the EC for the lien entry and its discharge. "
            "(5) If the lien is held by a government body (e.g., tax lien), verify with the concerned department. "
            "Legal Ref: Sections 170-171 of the Indian Contract Act (particular and general liens). "
            "Risk: An active lien gives the holder priority over the property until the debt is cleared; the bank's charge may be subordinate."
        ),
    },
    "power of attorney": {
        "title": "Power of Attorney Transaction",
        "description": "The transaction involves a Power of Attorney (PoA). GPA-based sales are NOT recognized as valid transfers by the Supreme Court of India (Suraj Lamp & Industries vs State of Haryana, 2011).",
        "recommendation": (
            "Steps: (1) Verify if the PoA is a registered document (not just notarized). "
            "(2) Check if the principal (person who gave the PoA) is still alive — the PoA becomes void on death. "
            "(3) Verify if the PoA has been revoked by checking with the Sub-Registrar's office. "
            "(4) IMPORTANT: A PoA sale (sale agreement + GPA + will) does NOT convey legal title. Insist on a properly registered sale deed. "
            "(5) If the sale was done via GPA, the borrower must get a fresh registered sale deed from the actual owner. "
            "Legal Ref: SC judgment in Suraj Lamp & Industries (2011) 11 SCC 715 — GPA sales are not legally valid. "
            "Risk: If the title is based on a GPA sale, the borrower does not have legal ownership; the bank's mortgage is on a title that doesn't exist."
        ),
    },
    "GPA sale": {
        "title": "GPA (General Power of Attorney) Sale",
        "description": "This appears to be a GPA sale. The Supreme Court has explicitly ruled that property transfers through GPA + Sale Agreement + Will are not legally valid (Suraj Lamp & Industries, 2011).",
        "recommendation": (
            "IMPORTANT — REJECT unless a registered sale deed exists. "
            "Steps: (1) Check if a properly registered sale deed has been executed in addition to the GPA. "
            "(2) If only GPA exists, INSIST that the borrower obtains a registered sale deed from the original owner. "
            "(3) Verify the GPA holder's authority and whether the principal is alive. "
            "(4) Check if the property can be mutated based on the GPA (most states refuse mutation for GPA sales now). "
            "Legal Ref: Suraj Lamp & Industries vs State of Haryana (2011) 11 SCC 715. "
            "Risk: GPA sales do not convey legal title; the bank CANNOT create a valid mortgage on such property."
        ),
    },
    "partition": {
        "title": "Partition Reference",
        "description": "The property has undergone or is undergoing partition among co-owners or legal heirs. Improperly documented partitions can create title complications.",
        "recommendation": (
            "Steps: (1) Obtain the registered partition deed or court partition decree with the property's specific allotment to the borrower. "
            "(2) Verify that ALL co-owners/legal heirs consented to the partition. "
            "(3) Check mutation records (RTC/Khata) to confirm the borrower's name is recorded for the specific partitioned portion. "
            "(4) Verify that the partitioned area matches the property boundaries in the sale deed. "
            "(5) If partition is court-ordered, obtain the final decree and verify it is not under appeal. "
            "Legal Ref: Section 2(15) of the Registration Act — partition instruments must be registered. "
            "Risk: An incomplete or challenged partition means the borrower may not have clear title to the specific portion offered as security."
        ),
    },
    "succession certificate": {
        "title": "Succession / Inheritance Involved",
        "description": "The property transfer involves inheritance/succession. Under Indian law, all legal heirs have rights, and each must consent for a clear title transfer.",
        "recommendation": (
            "Steps: (1) Obtain the Legal Heir Certificate or Succession Certificate issued by the competent court or Tahsildar. "
            "(2) Verify ALL legal heirs are identified — check Class I and Class II heirs under the Hindu Succession Act (or applicable personal law). "
            "(3) Obtain a No Objection Certificate (NOC) or consent affidavit from EVERY legal heir. "
            "(4) If any heir is a minor, verify that a court-appointed guardian has given consent. "
            "(5) Check if a will exists and whether it has been contested by any heir. "
            "Legal Ref: Hindu Succession Act, 1956 (Section 6 amendment for daughters' rights); Indian Succession Act, 1925 for non-Hindus. "
            "Risk: If any legal heir has not consented, they can challenge the mortgage and claim their share of the property."
        ),
    },
    "probate": {
        "title": "Probate Referenced",
        "description": "The property transfer involves a probated will. The will's validity and the probate order need thorough verification.",
        "recommendation": (
            "Steps: (1) Obtain a certified copy of the probate order from the High Court or District Court. "
            "(2) Verify that the probate is final and not under appeal or challenge. "
            "(3) Check if all legal heirs were given notice during probate proceedings. "
            "(4) Confirm that the will specifically devises (grants) this property to the borrower. "
            "(5) Verify the executor has completed the property transfer and mutation to the beneficiary. "
            "Legal Ref: Indian Succession Act, 1925 (Part VI — Probate); probate is mandatory in Kolkata, Chennai, and Mumbai. "
            "Risk: If the probate is challenged or overturned, the property may revert to intestate succession rules, diluting the borrower's share."
        ),
    },
    "gift deed": {
        "title": "Gift Deed in Chain",
        "description": "A gift deed appears in the ownership chain. Gift deeds can be challenged by legal heirs (especially if it deprives them of inheritance rights) and can be revoked under certain conditions.",
        "recommendation": (
            "Steps: (1) Verify the gift deed is a properly registered document (Section 123 of the Transfer of Property Act requires registration for immovable property gifts). "
            "(2) Check if the donor was competent (of sound mind, not a minor, not under undue influence). "
            "(3) Verify that the gift was accepted by the donee during the donor's lifetime. "
            "(4) Check if any legal heirs of the donor have challenged the gift in court. "
            "(5) Verify mutation has been done in the donee's name based on the gift deed. "
            "Legal Ref: Section 122-129 of the Transfer of Property Act, 1882. "
            "Risk: If the gift deed is successfully challenged, the entire chain of title after the gift becomes defective."
        ),
    },
    "release deed": {
        "title": "Release Deed in Chain",
        "description": "A release deed (surrender of rights by a co-owner or legal heir) appears in the ownership chain.",
        "recommendation": (
            "Steps: (1) Verify the release deed is a registered document. "
            "(2) Confirm the releasing party had legitimate rights over the property (was a co-owner or legal heir). "
            "(3) Check if the release was for consideration (paid) or without consideration. "
            "(4) Verify that ALL co-owners who should have released have done so (no missing releases). "
            "(5) Cross-check with revenue records that mutation reflects the release. "
            "Risk: If the releasing party had no genuine rights, or if not all co-owners released their shares, the title is incomplete."
        ),
    },
    "encroachment": {
        "title": "Encroachment Detected",
        "description": "Reference to encroachment on or by the property. Unauthorized occupation of land may affect property boundaries and marketability.",
        "recommendation": (
            "Steps: (1) Conduct a physical site inspection to verify actual boundaries against the deed. "
            "(2) Obtain a surveyor's report comparing the deed boundaries with the ground reality. "
            "(3) Check with the local municipal body (BBMP/Corporation/Panchayat) for encroachment notices. "
            "(4) If the property encroaches on government land, check for regularization options. "
            "(5) If a third party encroaches on this property, verify if any eviction proceedings have been initiated. "
            "Risk: Encroachment reduces the actual usable area and marketability of the property; the bank's security value may be overstated."
        ),
    },
    "dispute": {
        "title": "Dispute Reference",
        "description": "A general dispute has been referenced in connection with this property.",
        "recommendation": (
            "Steps: (1) Identify the nature of the dispute — boundary, ownership, partition, succession, or tenancy. "
            "(2) Check with local civil courts and revenue courts for pending cases involving this property or its survey number. "
            "(3) Verify with the Tahsildar/Revenue Inspector if any dispute has been recorded in the revenue records. "
            "(4) Obtain a statement from the borrower regarding the dispute and its current status. "
            "(5) Get a legal opinion from the bank's advocate on the impact of the dispute on the bank's security. "
            "Risk: An unresolved dispute can lead to adverse orders affecting the bank's charge at any time."
        ),
    },
    "charge": {
        "title": "Charge on Property",
        "description": "A charge has been created or referenced on this property. This could be a bank charge, government charge, or statutory charge.",
        "recommendation": (
            "Steps: (1) Identify the charge holder and the nature of the obligation. "
            "(2) Check the EC for the charge entry and any subsequent discharge entry. "
            "(3) Obtain a satisfaction/release certificate from the charge holder. "
            "(4) If the charge is statutory (tax, municipal dues), clear the underlying dues and obtain a clearance certificate. "
            "(5) Verify with the Sub-Registrar that the discharge is recorded. "
            "Risk: An active charge means the bank's new charge will rank below the existing one; recovery priority will be lost."
        ),
    },
    "will": {
        "title": "Will / Testament Referenced",
        "description": "A will is referenced in the ownership chain. Wills can be contested by legal heirs, and unregistered wills carry lower evidentiary value.",
        "recommendation": (
            "Steps: (1) Check if the will is registered (registered wills are stronger evidence but not mandatory). "
            "(2) Verify if probate has been obtained (mandatory in Kolkata, Chennai, and Mumbai; advisable elsewhere). "
            "(3) Check if any legal heir has filed a caveat or suit challenging the will. "
            "(4) Verify the testator's (will-maker's) mental capacity and absence of undue influence at the time of making the will. "
            "(5) Ensure mutation has been done based on the will in the revenue records. "
            "Legal Ref: Indian Succession Act, 1925 (Sections 59-75). "
            "Risk: A contested will creates title uncertainty; if the will is declared invalid, the property follows intestate succession, potentially giving other heirs a claim."
        ),
    },
    "unauthorized construction": {
        "title": "Unauthorized Construction",
        "description": "Reference to unauthorized construction or building plan violations on the property.",
        "recommendation": (
            "Steps: (1) Obtain the approved building plan from the local planning authority (BDA/BBMP/Municipal Corporation). "
            "(2) Conduct a physical inspection to compare actual construction with the approved plan. "
            "(3) Check for any demolition notices or show-cause notices issued by the municipal body. "
            "(4) If deviations exist, check if regularization/compounding is possible under local by-laws. "
            "(5) Obtain a structural stability certificate from a licensed engineer for the existing construction. "
            "Risk: Unauthorized construction can be ordered for demolition at any time, reducing the property's value to just the land; the bank's security valuation would be overstated."
        ),
    },
    # --- LOW RISK ---
    "minor": {
        "title": "Minor Party Involved",
        "description": "A minor (person under 18) is involved in the transaction. Transactions involving minors require court-appointed guardian approval under the Guardians and Wards Act, 1890.",
        "recommendation": (
            "Steps: (1) Verify the minor's age from the birth certificate or Aadhaar. "
            "(2) Obtain the court order appointing the natural guardian or legal guardian under the Guardians and Wards Act, 1890. "
            "(3) Check if the court has specifically permitted the sale/mortgage of the minor's property. "
            "(4) Verify the transaction is demonstrably in the minor's interest (e.g., for maintenance, education). "
            "Legal Ref: Section 8 of the Hindu Minority and Guardianship Act, 1956 — guardian cannot mortgage minor's property without court permission. "
            "Risk: A transaction without proper court authorization is voidable at the minor's option upon attaining majority."
        ),
    },
    "easement": {
        "title": "Easement Right",
        "description": "An easement (right to use another's property for a specific purpose, such as right of way or drainage) exists. Usually low risk but may affect property value and usage.",
        "recommendation": (
            "Steps: (1) Identify the type of easement — right of way, light, air, water drainage, or support. "
            "(2) Check if the easement is documented (registered) or prescriptive (acquired by continuous use for 20+ years). "
            "(3) Verify the extent of the easement — how much of the property is affected. "
            "(4) Factor the easement into the property valuation (it may reduce the marketable area or restrict construction). "
            "Legal Ref: Indian Easements Act, 1882. "
            "Risk: Low impact on mortgage, but may reduce property marketability and value if the easement is significant (e.g., a road running through the plot)."
        ),
    },
    "tax arrears": {
        "title": "Tax Arrears Pending",
        "description": "There are pending property tax or revenue tax arrears on this property. Tax arrears create a first charge in favor of the government.",
        "recommendation": (
            "Steps: (1) Obtain a tax paid receipt and demand statement from the local municipal body (BBMP/Corporation/Panchayat). "
            "(2) Verify the total outstanding amount including penalties and interest. "
            "(3) Insist that the borrower clear ALL tax arrears before or at the time of loan disbursement. "
            "(4) Obtain a No Dues Certificate from the municipal authority after clearance. "
            "(5) Note: Government tax dues have priority over all other charges including bank mortgages. "
            "Legal Ref: Local municipal laws create a first charge for tax arrears (e.g., KMC Act in Karnataka). "
            "Risk: Tax arrears create a statutory first charge; the government can auction the property for recovery even over the bank's mortgage."
        ),
    },
    # --- ADDITIONAL COMMON KEYWORDS ---
    "requisition": {
        "title": "Requisition Reference",
        "description": "A requisition by a government authority has been referenced. Requisition is the temporary taking of property for public purpose.",
        "recommendation": (
            "Steps: (1) Check with the District Collector's office if a requisition order has been issued for this property. "
            "(2) Verify the duration and terms of the requisition. "
            "(3) Confirm whether compensation has been paid to the owner. "
            "(4) Distinguish between requisition (temporary) and acquisition (permanent). "
            "Legal Ref: Requisition and Acquisition of Immovable Property Act, 1952. "
            "Risk: Requisitioned property is under government control; the bank may not be able to enforce its charge until the requisition ends."
        ),
    },
    "registration fee": {
        "title": "Risk Indicator: 'registration fee'",
        "description": "A registration fee reference was detected in the document.",
        "recommendation": (
            "Steps: (1) Verify the registration fee paid matches the prescribed percentage of the property value (typically 1% of the market value in most states). "
            "(2) Cross-check with the stamp duty paid — underpayment of either may result in impounding of the document. "
            "(3) Obtain the registration receipt from the Sub-Registrar's office as proof of proper registration. "
            "Risk: Underpayment of registration fee can result in the document being challenged or impounded under the Registration Act."
        ),
    },
}

# Default explanation for keywords not in the detailed map
DEFAULT_EXPLANATIONS = {
    "high": {
        "description": "A high-risk legal indicator was found that may significantly affect property title or transferability.",
        "recommendation": (
            "Steps: (1) Obtain a certified copy of any referenced document from the Sub-Registrar's office. "
            "(2) Check the Encumbrance Certificate for related entries. "
            "(3) Search eCourts (ecourts.gov.in) for any pending litigation involving this property. "
            "(4) Consult the bank's panel advocate for a detailed legal opinion before proceeding. "
            "Risk: High-severity indicators can make the bank's security interest unenforceable."
        ),
    },
    "medium": {
        "description": "A medium-risk indicator was found that needs verification but may not block the transaction.",
        "recommendation": (
            "Steps: (1) Verify the indicator by cross-checking with the Encumbrance Certificate and revenue records. "
            "(2) Obtain supporting documentation to confirm whether the risk is active or resolved. "
            "(3) If unresolved, include as a condition precedent in the loan sanction letter. "
            "Risk: Unverified medium-risk indicators may escalate if not addressed before disbursement."
        ),
    },
    "low": {
        "description": "A minor risk indicator was found. Typically manageable with proper documentation.",
        "recommendation": (
            "Steps: (1) Note the indicator in the loan file for record. "
            "(2) Verify during the standard due diligence process. "
            "(3) Ensure the borrower provides an undertaking if applicable. "
            "Risk: Low-severity indicators generally do not block the transaction but should be documented."
        ),
    },
}


# Common OCR-corrupted legal terms → correct spelling
_OCR_LEGAL_CORRECTIONS = {
    # Common character substitutions in OCR
    "purchascrs": "purchasers", "purchascr": "purchaser", "purchascis": "purchasers",
    "naturc": "nature", "absoluic": "absolute", "absolutc": "absolute",
    "mcasuring": "measuring", "mcasured": "measured",
    "hercinafter": "hereinafter", "hercinbefore": "hereinbefore",
    "hercinabove": "hereinabove",
    "hereinalter": "hereinafter", "hereinatter": "hereinafter",
    "transler": "transfer", "translcr": "transfer", "transter": "transfer",
    "propcrty": "property", "propcity": "property",
    "rcgistered": "registered", "rcgistration": "registration",
    "rcgistrar": "registrar",
    "cxecuted": "executed", "cxecutor": "executor", "exccuted": "executed",
    "encumbrancc": "encumbrance", "encumbranccs": "encumbrances",
    "ccrtificate": "certificate", "certilicate": "certificate",
    "considcration": "consideration",
    "mortgagc": "mortgage", "mortgagcc": "mortgagee", "mortgagor": "mortgagor",
    "boundarics": "boundaries", "boundanes": "boundaries",
    "attcstation": "attestation", "attesfation": "attestation",
    "witnesscs": "witnesses", "witncss": "witness",
    "succcssors": "successors", "succcssor": "successor",
    "hcirs": "heirs", "hcir": "heir",
    "assignecs": "assignees", "assigncc": "assignee",
    "adminisfrators": "administrators", "administrafors": "administrators",
    "rcpresentatives": "representatives", "representativcs": "representatives",
    "immovablc": "immovable", "immoveable": "immovable",
    "posscssion": "possession", "possesssion": "possession",
    "enjoynicnt": "enjoyment", "enjoymcnt": "enjoyment",
    "whatsoever": "whatsoever", "whatsoevcr": "whatsoever",
    "resfrictions": "restrictions", "rcstrictions": "restrictions",
    "encroachnicnt": "encroachment", "encroachrnent": "encroachment",
    "rcsidence": "residence", "rcsidential": "residential",
    "schcdule": "schedule", "schedulc": "schedule",
    "govemment": "government", "governmcnt": "government", "govemrnent": "government",
    "documcnt": "document", "documcnts": "documents",
    "registcred": "registered",
    "rcceived": "received", "receivcd": "received",
    "vendcc": "vendee", "vcndor": "vendor",
    "tcrms": "terms", "tcrrns": "terms",
    "condifions": "conditions", "condilions": "conditions",
    "maintenancc": "maintenance", "maintcnance": "maintenance",
    "attachmcnt": "attachment", "attachrnent": "attachment",
    "judgmcnt": "judgment", "judgrnent": "judgment",
    "pendens": "pendens",
    "pcnding": "pending",
    "claimants": "claimants", "clairnants": "claimants",
    "partics": "parties", "partles": "parties",
    "existcnce": "existence",
    "paymcnt": "payment", "payrnent": "payment",
    "agrcement": "agreement", "agreernent": "agreement",
    "vitrilicd": "vitrified", "vitrificd": "vitrified",
    "flooring": "flooring", "tloor": "floor", "tlooring": "flooring",
    "hereinbcfore": "hereinbefore",
    "undcrsigned": "undersigned",
    "lcgal": "legal",
    "mutatcd": "mutated",
    "rcvenue": "revenue", "revcnue": "revenue",
    "tahsildar": "tahsildar",
    "assure": "assure", "assurc": "assure",
    "indcmnify": "indemnify",
}


def _clean_ocr_text(text: str) -> str:
    """Clean OCR artifacts from clause text for better readability."""
    if not text:
        return text

    # Apply legal term corrections (case-insensitive)
    for wrong, correct in _OCR_LEGAL_CORRECTIONS.items():
        pattern = re.compile(re.escape(wrong), re.IGNORECASE)
        text = pattern.sub(
            lambda m: correct.upper() if m.group().isupper()
            else correct.capitalize() if m.group()[0].isupper()
            else correct,
            text,
        )

    # Fix common single-character OCR swaps in context
    # "rn" misread as "m" — but only fix obvious cases
    text = re.sub(r'\bgoveiment\b', 'government', text, flags=re.IGNORECASE)
    text = re.sub(r'\bjudginent\b', 'judgment', text, flags=re.IGNORECASE)

    # Collapse multiple spaces and normalize whitespace
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)

    return text.strip()


class RiskEngine:
    """Detects risk indicators in property documents with multilingual support."""

    def __init__(self):
        self.keywords_high = settings.RISK_KEYWORDS_HIGH
        self.keywords_medium = settings.RISK_KEYWORDS_MEDIUM
        self.keywords_low = settings.RISK_KEYWORDS_LOW

        self.regional_keywords = {
            "kan": settings.RISK_KEYWORDS_KANNADA,
            "hin": settings.RISK_KEYWORDS_HINDI,
            "tam": settings.RISK_KEYWORDS_TAMIL,
            "tel": settings.RISK_KEYWORDS_TELUGU,
        }

    def analyze(
        self,
        text: str,
        fields: Dict[str, Any],
        languages: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Run all risk detection modules."""
        findings = []

        findings.extend(self._scan_english_keywords(text))

        if languages:
            findings.extend(self._scan_regional_keywords(text, languages))

        findings.extend(self._check_consistency(fields))
        findings.extend(self._check_missing_fields(fields))

        logger.info(f"Risk analysis complete: {len(findings)} findings")
        return findings

    def _get_explanation(self, keyword: str, severity: str) -> Dict[str, str]:
        """Get bank-friendly explanation for a keyword."""
        if keyword in KEYWORD_EXPLANATIONS:
            return KEYWORD_EXPLANATIONS[keyword]

        for key, explanation in KEYWORD_EXPLANATIONS.items():
            if key in keyword or keyword in key:
                return explanation

        default = DEFAULT_EXPLANATIONS.get(severity, DEFAULT_EXPLANATIONS["medium"])
        return {"title": f"Risk Indicator: '{keyword}'", **default}

    # Negation phrases that indicate a keyword is used in a safe/denial context.
    # If the text preceding a keyword match contains one of these, the keyword
    # is NOT a genuine risk indicator (e.g. "free from all encumbrances").
    _NEGATION_PHRASES = [
        "free from", "free of", "free from all", "free of all",
        "no pending", "no existing", "no outstanding",
        "without any", "without", "nil", "absence of",
        "no such", "not subject to", "not liable",
        "there is no", "there are no", "does not have",
        "no encumbrance", "no mortgage", "no charge", "no lien",
        "no litigation", "no dispute", "no court",
        "cleared of", "discharged", "clear of",
        "not subject matter of any", "not attached or sold",
        "shall not encumber", "shall not deal",
        "has not entered into any", "have not executed any",
        "not entered into any agreement",
        "including all claims by way of",
    ]

    # Clause boundary patterns — punctuation that typically ends a legal clause.
    _CLAUSE_BOUNDARY = re.compile(r'[.;:\n]')

    def _is_negated(self, text: str, match_start: int) -> bool:
        """Check if a keyword match is preceded by a negation phrase.

        Uses clause-level awareness: finds the start of the current clause
        (sentence/semi-colon segment) and checks for negation anywhere in that
        clause *before* the keyword.  This correctly handles long enumerations
        like "free from all encumbrances, mortgages, litigations, charges..."
        where the negation is far from the later items in the list.
        """
        # Find the start of the current clause (last sentence boundary before match)
        clause_start = 0
        for m in self._CLAUSE_BOUNDARY.finditer(text, 0, match_start):
            candidate = m.end()
            # Don't cross too far back — cap at 500 chars for safety
            if match_start - candidate < 500:
                clause_start = max(clause_start, candidate)

        # Also cap lookback at 500 chars regardless
        lookback_start = max(clause_start, match_start - 500)
        preceding = text[lookback_start:match_start].lower()
        # Normalize whitespace for matching
        preceding = re.sub(r'\s+', ' ', preceding)
        return any(neg in preceding for neg in self._NEGATION_PHRASES)

    def _scan_english_keywords(self, text: str) -> List[Dict[str, Any]]:
        """Scan text for English risk keywords with severity categories."""
        findings = []
        seen_keywords = set()

        for severity, keywords in [
            ("high", self.keywords_high),
            ("medium", self.keywords_medium),
            ("low", self.keywords_low),
        ]:
            for keyword in keywords:
                keyword_lower = keyword.lower()
                if keyword_lower in seen_keywords:
                    continue

                pattern = re.compile(re.escape(keyword_lower), re.IGNORECASE)
                match = pattern.search(text)

                if match:
                    seen_keywords.add(keyword_lower)

                    # Skip keywords that appear in a negation context
                    # (e.g. "free from all encumbrances" is safe language)
                    if self._is_negated(text, match.start()):
                        logger.debug(
                            f"Skipping negated keyword '{keyword}' at pos {match.start()}"
                        )
                        continue

                    start = max(0, match.start() - 150)
                    end = min(len(text), match.end() + 150)
                    clause_text = _clean_ocr_text(text[start:end].strip())
                    page_num = self._estimate_page(text, match.start())
                    explanation = self._get_explanation(keyword_lower, severity)

                    findings.append({
                        "finding_type": "keyword",
                        "severity": severity,
                        "title": explanation.get("title", f"Risk keyword: '{keyword}'"),
                        "description": explanation.get("description", ""),
                        "recommendation": explanation.get("recommendation", ""),
                        "page_number": page_num,
                        "clause_text": clause_text,
                        "metadata": {"keyword": keyword, "language": "en"},
                    })

        return findings

    # Regional-language terms that are purely informational (stamp duty,
    # registration fee, EC mention) and should never generate risk findings.
    _INFORMATIONAL_MEANINGS = {
        "stamp duty", "registration fee", "sale deed",
        "encumbrance certificate", "deed", "document",
    }

    def _scan_regional_keywords(self, text: str, languages: List[str]) -> List[Dict[str, Any]]:
        """Scan text for regional language risk keywords."""
        findings = []
        lang_names = {"kan": "Kannada", "hin": "Hindi", "tam": "Tamil", "tel": "Telugu"}

        for lang in languages:
            if lang == "eng" or lang not in self.regional_keywords:
                continue

            keyword_map = self.regional_keywords[lang]
            lang_name = lang_names.get(lang, lang)

            for regional_term, english_meaning in keyword_map.items():
                if regional_term in text:
                    # Skip purely informational terms that appear in every deed
                    base_meaning = english_meaning.split("/")[0].strip().lower()
                    if base_meaning in self._INFORMATIONAL_MEANINGS:
                        continue

                    idx = text.index(regional_term)
                    start = max(0, idx - 100)
                    end = min(len(text), idx + len(regional_term) + 100)
                    clause_text = _clean_ocr_text(text[start:end].strip())
                    page_num = self._estimate_page(text, idx)

                    severity = self._get_severity_for_keyword(base_meaning)
                    explanation = self._get_explanation(base_meaning, severity)

                    findings.append({
                        "finding_type": "keyword",
                        "severity": severity,
                        "title": f"{explanation.get('title', english_meaning)} [{lang_name}]",
                        "description": (
                            f"{lang_name} term '{regional_term}' (meaning: {english_meaning}) "
                            f"detected. {explanation.get('description', '')}"
                        ),
                        "recommendation": explanation.get("recommendation", ""),
                        "page_number": page_num,
                        "clause_text": clause_text,
                        "metadata": {
                            "keyword": regional_term,
                            "english_meaning": english_meaning,
                            "language": lang,
                        },
                    })

        return findings

    def _get_severity_for_keyword(self, keyword: str) -> str:
        """Determine severity by checking which category list a keyword belongs to."""
        keyword_lower = keyword.lower()
        for kw in self.keywords_high:
            if keyword_lower in kw.lower() or kw.lower() in keyword_lower:
                return "high"
        for kw in self.keywords_medium:
            if keyword_lower in kw.lower() or kw.lower() in keyword_lower:
                return "medium"
        for kw in self.keywords_low:
            if keyword_lower in kw.lower() or kw.lower() in keyword_lower:
                return "low"
        return "medium"

    def _estimate_page(self, text: str, position: int) -> Optional[int]:
        """Estimate page number from text position."""
        pages = re.split(r"---\s*Page\s+\d+\s*---", text)
        if len(pages) <= 1:
            pages = re.split(r"---\s*(?:sale_deed|encumbrance_certificate):", text)
        if len(pages) <= 1:
            return 1

        running_pos = 0
        for i, page in enumerate(pages):
            running_pos += len(page) + 15
            if position < running_pos:
                return i + 1
        return len(pages)

    def _check_consistency(self, fields: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Check for inconsistencies across extracted fields."""
        findings = []
        sale_deed = fields.get("sale_deed", {})
        ec = fields.get("encumbrance_certificate", {})

        if not sale_deed and not ec:
            return findings

        reg = sale_deed.get("registration", {})
        if reg:
            amount = reg.get("consideration_amount")
            amount_words = reg.get("consideration_amount_words")
            if amount and amount_words:
                amount_str = str(amount).replace(",", "")
                if amount_str.isdigit():
                    num = int(amount_str)
                    words_lower = str(amount_words).lower()
                    magnitude_mismatch = False
                    if num >= 10000000 and "crore" not in words_lower:
                        magnitude_mismatch = True
                    elif 100000 <= num < 10000000 and "lakh" not in words_lower and "lac" not in words_lower:
                        magnitude_mismatch = True

                    if magnitude_mismatch:
                        findings.append({
                            "finding_type": "inconsistency",
                            "severity": "high",
                            "title": "Consideration Amount Mismatch: Numbers vs Words",
                            "description": (
                                f"The consideration amount in figures ({amount}) does not appear to match "
                                f"the amount in words ('{amount_words}'). Amount discrepancies can indicate errors or potential fraud."
                            ),
                            "recommendation": "Cross-verify the amount with both parties. Check stamp duty calculation basis.",
                            "page_number": None,
                            "clause_text": None,
                            "metadata": {"amount": amount, "amount_words": amount_words},
                        })

        deed_property = sale_deed.get("property", {})
        ec_property = ec.get("property", {})
        if deed_property and ec_property:
            deed_survey = str(deed_property.get("survey_number", "")).strip()
            ec_survey = str(ec_property.get("survey_number", "")).strip()
            if deed_survey and ec_survey and deed_survey.lower() != ec_survey.lower():
                findings.append({
                    "finding_type": "inconsistency",
                    "severity": "high",
                    "title": "Survey Number Mismatch: Sale Deed vs EC",
                    "description": (
                        f"Sale Deed survey number '{deed_survey}' does not match "
                        f"EC survey number '{ec_survey}'. This is a critical discrepancy "
                        f"that may indicate the EC is for a different property."
                    ),
                    "recommendation": "Verify survey numbers with the Sub-Registrar office. Obtain fresh EC.",
                    "page_number": None,
                    "clause_text": None,
                    "metadata": {"deed_survey": deed_survey, "ec_survey": ec_survey},
                })

            deed_extent = str(deed_property.get("extent", "")).strip()
            ec_extent = str(ec_property.get("extent", "")).strip()
            if deed_extent and ec_extent and deed_extent.lower() != ec_extent.lower():
                findings.append({
                    "finding_type": "inconsistency",
                    "severity": "medium",
                    "title": "Property Extent Mismatch: Sale Deed vs EC",
                    "description": (
                        f"Sale Deed extent '{deed_extent}' differs from EC extent '{ec_extent}'. "
                        f"This may indicate partial sale, land subdivision, or measurement discrepancies."
                    ),
                    "recommendation": "Verify with revenue records. Consider professional land survey.",
                    "page_number": None,
                    "clause_text": None,
                    "metadata": {"deed_extent": deed_extent, "ec_extent": ec_extent},
                })

        ec_encumbrances = ec.get("encumbrances", [])
        if isinstance(ec_encumbrances, list):
            for enc in ec_encumbrances:
                if isinstance(enc, dict) and enc.get("status") == "active":
                    enc_type = enc.get("type", "unknown")
                    findings.append({
                        "finding_type": "keyword",
                        "severity": "high",
                        "title": f"Active Encumbrance in EC: {enc_type.title()}",
                        "description": (
                            f"An active {enc_type} encumbrance was found in the Encumbrance Certificate. "
                            f"Details: {enc.get('details', 'N/A')}. Active encumbrances must be cleared before transfer."
                        ),
                        "recommendation": f"Obtain release/discharge certificate for the {enc_type}.",
                        "page_number": None,
                        "clause_text": None,
                        "metadata": enc,
                    })

        # --- Cross-document validation checks ---

        # Check 1: Owner name in EC vs Seller name in Sale Deed
        if sale_deed and ec:
            deed_seller = sale_deed.get("parties", {}).get("seller_name", "")
            ec_transactions = ec.get("transactions", [])
            if deed_seller and isinstance(ec_transactions, list) and ec_transactions:
                last_txn = ec_transactions[-1] if ec_transactions else {}
                ec_owner = last_txn.get("in_favor_of", "") or last_txn.get("executed_by", "")
                if ec_owner and deed_seller:
                    deed_seller_norm = deed_seller.lower().strip()
                    ec_owner_norm = ec_owner.lower().strip()
                    if (deed_seller_norm and ec_owner_norm
                            and deed_seller_norm != ec_owner_norm
                            and deed_seller_norm not in ec_owner_norm
                            and ec_owner_norm not in deed_seller_norm):
                        findings.append({
                            "finding_type": "inconsistency",
                            "severity": "high",
                            "title": "Owner Name Mismatch: Sale Deed Seller vs EC Records",
                            "description": (
                                f"Sale Deed seller '{deed_seller}' does not match the last recorded "
                                f"owner in the EC ('{ec_owner}'). This may indicate an unregistered "
                                f"intermediate transfer or a title chain gap."
                            ),
                            "recommendation": (
                                "Verify the complete chain of ownership. Obtain all intermediate "
                                "sale deeds linking the EC owner to the current seller. Check with "
                                "the Sub-Registrar for any unrecorded transactions."
                            ),
                            "page_number": None,
                            "clause_text": None,
                            "metadata": {"deed_seller": deed_seller, "ec_owner": ec_owner},
                        })

        # Check 2: Property location mismatch (village/taluk/district)
        if deed_property and ec_property:
            for loc_field in ["village", "taluk", "district"]:
                deed_val = str(deed_property.get(loc_field, "")).strip().lower()
                ec_val = str(ec_property.get(loc_field, "")).strip().lower()
                if (deed_val and ec_val and deed_val != ec_val
                        and deed_val not in ec_val and ec_val not in deed_val):
                    findings.append({
                        "finding_type": "inconsistency",
                        "severity": "medium",
                        "title": f"{loc_field.title()} Mismatch: Sale Deed vs EC",
                        "description": (
                            f"Sale Deed {loc_field} '{deed_property.get(loc_field)}' differs from "
                            f"EC {loc_field} '{ec_property.get(loc_field)}'. "
                            f"This may indicate the EC covers a different jurisdiction."
                        ),
                        "recommendation": (
                            f"Verify the correct {loc_field} with revenue records. "
                            f"Obtain a fresh EC from the correct Sub-Registrar jurisdiction."
                        ),
                        "page_number": None,
                        "clause_text": None,
                        "metadata": {
                            f"deed_{loc_field}": deed_property.get(loc_field),
                            f"ec_{loc_field}": ec_property.get(loc_field),
                        },
                    })

        # Check 3: EC period coverage vs Sale Deed registration date
        if sale_deed and ec:
            from datetime import datetime as _dt
            ec_period = ec.get("period", {})
            deed_reg_date_str = sale_deed.get("registration", {}).get("date")
            ec_from_str = ec_period.get("from_date")
            ec_to_str = ec_period.get("to_date")
            if deed_reg_date_str and ec_from_str and ec_to_str:
                try:
                    deed_date = _dt.strptime(deed_reg_date_str, "%Y-%m-%d")
                    ec_from = _dt.strptime(ec_from_str, "%Y-%m-%d")
                    ec_to = _dt.strptime(ec_to_str, "%Y-%m-%d")
                    if deed_date < ec_from or deed_date > ec_to:
                        findings.append({
                            "finding_type": "inconsistency",
                            "severity": "medium",
                            "title": "EC Period Does Not Cover Sale Deed Date",
                            "description": (
                                f"The Sale Deed was registered on {deed_reg_date_str}, but the EC "
                                f"covers only {ec_from_str} to {ec_to_str}. The EC may not reflect "
                                f"encumbrances that existed at the time of the sale."
                            ),
                            "recommendation": (
                                "Obtain a fresh EC that covers the period including and after the "
                                "sale deed registration date up to the current date."
                            ),
                            "page_number": None,
                            "clause_text": None,
                            "metadata": {"deed_date": deed_reg_date_str, "ec_from": ec_from_str, "ec_to": ec_to_str},
                        })
                except (ValueError, TypeError):
                    pass

        # Check 4: Encumbrance contradiction — deed claims free but EC shows active
        if sale_deed and ec_encumbrances:
            deed_clauses = sale_deed.get("clauses", [])
            deed_text_combined = " ".join(
                c.get("text", "") for c in deed_clauses if isinstance(c, dict)
            ).lower()
            has_free_claim = any(
                phrase in deed_text_combined
                for phrase in [
                    "free from encumbrance", "free from all encumbrance",
                    "no encumbrance", "without any encumbrance", "free of encumbrance",
                ]
            )
            active_encs = [
                enc for enc in (ec_encumbrances if isinstance(ec_encumbrances, list) else [])
                if isinstance(enc, dict) and str(enc.get("status", "")).lower() == "active"
            ]
            if has_free_claim and active_encs:
                enc_types = [e.get("type", "unknown") for e in active_encs]
                findings.append({
                    "finding_type": "inconsistency",
                    "severity": "high",
                    "title": "Contradiction: Deed Claims Free but EC Shows Active Encumbrances",
                    "description": (
                        f"The Sale Deed claims the property is free from encumbrances, but the EC "
                        f"shows {len(active_encs)} active encumbrance(s): {', '.join(enc_types)}. "
                        f"This is a serious discrepancy that may indicate fraud or concealment."
                    ),
                    "recommendation": (
                        "CRITICAL: (1) Confront the seller with the EC findings. "
                        "(2) Demand discharge certificates for all active encumbrances. "
                        "(3) Obtain a latest EC directly from the Sub-Registrar's office. "
                        "(4) Consult the bank's legal panel before proceeding."
                    ),
                    "page_number": None,
                    "clause_text": None,
                    "metadata": {"deed_claims_free": True, "active_encumbrances": enc_types},
                })

        return findings

    def _check_missing_fields(self, fields: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Check for critically missing fields."""
        findings = []
        sale_deed = fields.get("sale_deed", {})
        if sale_deed:
            parties = sale_deed.get("parties", {})
            registration = sale_deed.get("registration", {})
            prop = sale_deed.get("property", {})

            critical_fields = {
                "Seller Name": parties.get("seller_name"),
                "Buyer Name": parties.get("buyer_name"),
                "Survey Number": prop.get("survey_number"),
                "Registration Number": registration.get("registration_number"),
                "Registration Date": registration.get("date"),
                "Consideration Amount": registration.get("consideration_amount"),
            }
            missing = [name for name, value in critical_fields.items() if not value]

            if missing:
                findings.append({
                    "finding_type": "missing_field",
                    "severity": "medium" if len(missing) <= 2 else "high",
                    "title": f"Missing Critical Fields in Sale Deed ({len(missing)})",
                    "description": (
                        f"Could not extract: {', '.join(missing)}. This may indicate poor document quality, "
                        f"an incomplete deed, or a document in a language that was not selected for OCR."
                    ),
                    "recommendation": "Try re-uploading with the correct language selected. If fields are genuinely absent, consult the original document.",
                    "page_number": None,
                    "clause_text": None,
                    "metadata": {"missing_fields": missing},
                })

        return findings
