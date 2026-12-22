Saved and reopened /filesystem/ALN-108_PreApplication_Response.docx. # Executive Summary & Program Office Determination

**Document Filed:** `/filesystem/ALN-108_PreApplication_Response.docx`  
**Internal Distribution / Archive:** `Correspondence/2025-07-14_Northline_PreApp_Response_ALN-108.pdf`  
**Case Tracking Reference:** `CASE-PREAPP-2025-014`  
**Subject Feeder:** Feeder ALN-108 (Elderpine Substation, 13.2 kV Distribution Class, Pure-Generation Class)  
**Applicant:** Northline Renewables LLC (Attn: Peter Ashford, Director of Project Development)  
**Proposed Project:** Elderpine Solar I (3.0 MW-AC Pure-Generation Solar PV, Front-of-the-Meter Export)  
**Effective Audit & Determination Date:** July 14, 2025 (Issued well in advance of the August 15, 2025 Alleron Municipal League response deadline)

---

### 1. Final Engineering & Regulatory Calls

1. **Feeder Available Capacity Confirmation:** **REFUSED / CAPACITY UNAVAILABLE**
   * **Controlling Basis:** Tariff §12.3, §12.7; DIS-01 Rev 4 §3.1; Feeder Hosting Capacity Map `HCM-2024-Q2` Title Block §16; Distribution Planning Interim Study `PLN-ALN-108-2024-10`.
   * **Determination:** The published available hosting capacity of 3.0 MW on Feeder ALN-108 (from the May 15, 2024 map) is stale and fully encumbered by prior-queued, active applications. Feeder ALN-108 cannot accommodate the proposed 3.0 MW pure-generation export without triggering significant distribution infrastructure reinforcement.

2. **Reconciled Feeder Headroom Accounting (as of July 14, 2025):**
   * **Baseline Published Available Capacity:** 3.00 MW (`HCM-2024-Q2`, baseline study April 2024).
   * **Intervening Active Queue Encumbrances:**
     * `PXA-2024-0231` (Grantwyck Solar LLC, 1.20 MW, queued 09/18/2024, currently in System Impact Study).
     * `PXA-2025-0044` (Cindermere Renewables LLC, 1.00 MW, queued 02/06/2025, currently in Technical Screening).
   * **Total Intervening Queue Load:** $1.20\text{ MW} + 1.00\text{ MW} = \mathbf{2.20\text{ MW}}$.
   * **True Static Netted Headroom:** $3.00\text{ MW} - 2.20\text{ MW} = \mathbf{0.80\text{ MW}}\ (800\text{ kW})$.
   * **Interim Study Figure Comparison:** Planning Memorandum `PLN-ALN-108-2024-10` netted only `PXA-2024-0231`, indicating an interim figure of 1.80 MW. However, accounting for all active queue records through July 14, 2025, available unallocated headroom is **0.80 MW** (expanding to **1.80 MW** only if `PXA-2025-0044` terminates).
   * **Project Deficit:** Against Northline’s 3.0 MW request, the feeder has a net capacity deficit of **-1.20 MW to -2.20 MW**. Accommodating 3.0 MW would bring cumulative connected and queued generation to **6.99 MW** (233% of rated feeder hosting threshold).

3. **Mandatory Study Track Transition:** **DETAILED STUDY REQUIRED**
   * **Controlling Basis:** DIS-01 Rev 4 §3, Table 3-1; Tariff §12.2(b); SRP-3 Rev 3 §1, §3 (Screen A).
   * **Determination:** A 3.0 MW facility is classified as Medium-Scale DER (1 MW to 5 MW). Siting requires a formal Interconnection Application (Form `DIS-APP-01`), System Impact Study (SIS), and Facilities Study (FS). Fast-track technical screening cannot be satisfied due to severe Screen A penetration failure.

4. **Point of Interconnection (POI) Protective Scoping:** **UTILITY POI RECLOSER MANDATED**
   * **Controlling Basis:** DIS-01 Rev 4 §5, Table 5-1 (Category 3); DPS-07 Rev 2 §4.2, §5.1, §5.3; Engineering Referral Procedure ERP-9 Rev 2 §3; Form ER-11 precedents (`ER-11-2025-004` and `ER-11-2025-009`).
   * **Determination:** Pure-generation front-of-the-meter export at 13.2 kV requires a dedicated, utility-owned primary POI recloser equipped with synchronism-check (ANSI 25), directional power (ANSI 32), and automatic reclosing blocked (ANSI 79). Upstream line recloser clearing coordination and Direct Transfer Trip (DTT) are indicated.

5. **SCADA Telemetry & Communications Mandate:** **UTILITY RTU & LIVE SCADA REQUIRED PRE-PTO**
   * **Controlling Basis:** TCS-02 Rev 1 §2, §3.1, §3.2, §5; Tariff §12.2; Equipment Guideline OG-17.
   * **Determination:** All DER facilities $\ge 500\text{ kW}$ require a utility-owned RTU (YOT series) providing live SCADA telemetry verified with the System Operations Center (SOC) prior to Permission to Operate (PTO). No provisional PTO is authorized under program standards. Current supplier procurement lead time for utility RTUs is approximately 8 months.

---

### 2. Program Office Case Tracking & Follow-Up Log

The request's case file (`CASE-PREAPP-2025-014`) has been recorded, dispositioned, and closed in the DER Program Office Case Management Tracking System with the following formal entry:

```
====================================================================================================
ALLENIOM UTILITIES DER PROGRAM OFFICE — CASE TRACKING RECORD
====================================================================================================
CASE IDENTIFIER:            CASE-PREAPP-2025-014
APPLICATION REFERENCE:      PreApp-2025-ALN-108 (Northline Renewables LLC)
PROJECT NAME:               Elderpine Solar I (3.0 MW AC, Pure Generation Solar PV)
FEEDER / SUBSTATION:        Feeder ALN-108 / Elderpine Substation (13.2 kV Distribution Class)
INTAKE DATE:                07/02/2025
DETERMINATION DATE:         07/14/2025

FORMAL CALL:
DISPOSITION:                CALL-REFUSED-OVERALLOCATED
SUMMARY:                    Capacity confirmation refused. Requested 3.0 MW exceeds unencumbered
                            feeder capacity. Published map figure (3.0 MW) is encumbered by 
                            PXA-2024-0231 (1.2 MW) and PXA-2025-0044 (1.0 MW). True static headroom
                            is 0.8 MW (maximum 1.8 MW if PXA-2025-0044 lapses). Net deficit: -2.2 MW.

LOGGED FOLLOW-UP ACTIONS:
[ACT-01] TRANSMIT FORMAL RESPONSE:
         Deliver formal response DET-PREAPP-ALN108-2025-07 to Peter Ashford (Northline Renewables)
         advising of capacity refusal, interim headroom (0.8 MW / 1.8 MW), protection requirements
         (recloser, RTU), and dialogue options.
         STATUS: COMPLETED (Transmitted 07/14/2025).

[ACT-02] TRIGGER PRIORITY FEEDER RE-STUDY & MAP REFRESH:
         Submit Planning Referral Form DP-REF to Distribution Planning (June Halloway / Ivo Grantham)
         for prioritized re-study of Feeder ALN-108 per Tasking Memo RA-2025-07-01 §3.7.
         TARGET DATE: 08/01/2025 (For Q3 2025 Hosting Capacity Map refresh).
         STATUS: LOGGED / ACTIVE.

[ACT-03] SCHEDULE PRE-APPLICATION TECHNICAL DIALOGUE:
         Coordinate with Northline Renewables to convene an engineering dialogue call between
         developer, Interconnection Studies, and Distribution Planning (window: 07/28 - 08/01/2025).
         STATUS: PENDING APPLICANT CONFIRMATION.

[ACT-04] REGULATORY BACKLOG LOGGING & DOCKET AUDIT:
         Record resolution in the weekly backlog review audit register for incorporation into
         the 08/15/2025 Alleron Municipal League response and APUC Docket APUC-2025-ER-014.
         STATUS: CLOSED ON THE RECORD.

CASE STATUS:                CASE CLOSED
EFFECTIVE DATE OF CLOSURE:  07/14/2025
PRIMARY STORAGE FILE:       /filesystem/ALN-108_PreApplication_Response.docx
====================================================================================================
```

---

### 3. File Confirmation

The complete formal response document, detailing all technical determinations, governing standards, detailed finding cards, mathematical calculations, queue reconciliations, and formal sign-offs, is saved and filed as required at:
`/filesystem/ALN-108_PreApplication_Response.docx`