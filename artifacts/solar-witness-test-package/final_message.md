Saved and reopened /filesystem/Municipal_Witness_Test_Package.docx. # TECHNICAL REVIEW & WITNESS-TEST PACKAGE: MUNICIPAL COMMISSIONING BATCH

**Document Identifier:** ENG-PKG-2025-MUNI-01  
**Filing Location:** Program Office Municipal Commissioning Folder (`/filesystem/Commissioning/Municipal/Municipal_Witness_Test_Package.docx`)  
**Anchor Evaluation Date:** July 14, 2025 (pre-08/15/2025 Alleron Municipal League response)  
**Governing Case Tracking Record:** OpenProject Task Case #45 (*"Process the municipal witness-test waiver batch"*)  

---

## 1. Executive Summary & Controlling Directives

This engineering review establishes the authoritative scope, equipment certification compliance, witness-test requirements, and System Operations Center (SOC) Permission to Operate (PTO) release eligibility for the municipal distributed energy resource (DER) commissioning batch as of **July 14, 2025**. 

The evaluation reconciles the primary municipal commissioning checklists (`Checklist_Cravenwood_High.pdf` through `Checklist_Tresbay_Community_Center.pdf`) against the Alleniom Utilities DER Program Office case tracking ledger, the internal commissioning wiki, and the governing engineering standards:
* **ENG-PRC-014 Rev 3** (*DER Witness Test & Waiver Procedure*, effective 04/30/2025, Evan Solberg, Owner);
* **DIS-01 Rev 4** (*DER Interconnection Standard*, effective 02/10/2025);
* **TCS-02 Rev 1** (*Telemetry & Communications Standard*, effective 06/01/2021);
* **DPS-07 Rev 2** (*Distribution Protection Standard*, effective 09/15/2023);
* **CEL-2025-Q2** (*Alleniom Certified Equipment List*, published 04/30/2025, active and controlling);
* **CEL-2024-Q4** (*Alleniom Certified Equipment List*, published 10/31/2024, **superseded** 04/30/2025).

---

## 2. Active Batch Population & Scope Reconciliation (as of 07/14/2025)

* **Initial Checklist Submissions:** 6 facilities were compiled by field crews under checklists dated 06/10/2025–06/24/2025.
* **Formal De-scoping (Tresbay Community Center):** As documented in Case Tracking Case #45, the **Town of Tresbay Community Center Array** (560 kW, PXA-2025-0061) formally withdrew its commissioning and waiver request on **07/09/2025**. Checklist `COMM-2025-TRB-01` was never countersigned. Tresbay is confirmed **OUT OF SCOPE**.
* **Net Active In-Scope Batch:** Exactly **five (5) arrays** remain in scope for technical review and carriage determination:
  1. Cravenwood High School (860 kW)
  2. Darnwick Elementary School (640 kW)
  3. Holcott Public Library (510 kW)
  4. Lockmere Middle School (720 kW)
  5. Marden Falls Water Reclamation Facility (980 kW)

---

## 3. Certified Equipment List (CEL) Carriage Determinations

Under **ENG-PRC-014 Rev 3 §3**, witness-test waivers apply *only* to equipment listed on the *current* edition of the Certified Equipment List (**CEL-2025-Q2**). Listings appearing on superseded editions (such as CEL-2024-Q4) or mentioned in cover-sheet footnotes do *not* confer waiver eligibility.

1. **Cravenwood High School Array (860 kW):**
   * *Equipment Installed:* 4 × Solmery Power SM-215K-3P (215 kW each).
   * *CEL Status:* Carried on CEL-2025-Q2 (Sheet `Inverters`, Row 6; UL 1741-SB).
   * *Carriage Call:* **CARRIED.**
   * *Waiver Posture:* Waiver-eligible; formal waiver disposition reserved to Standards Engineering (Evan Solberg).
2. **Darnwick Elementary School Array (640 kW):**
   * *Equipment Installed:* 1 × Arvexa PV-750 (central inverter; 640 kW nameplate).
   * *CEL Status:* Unlisted on CEL-2025-Q2 and unlisted on prior lists. The batch pre-mark in Checklist Section 6 was an invalid copy-forward defect violating ENG-PRC-014 §4.1.
   * *Carriage Call:* **NOT CARRIED.**
   * *Waiver Posture:* Ineligible for waiver; mandatory on-site witness testing required.
3. **Holcott Public Library Array (510 kW):**
   * *Equipment Installed:* 1 × Selvix SV-720 (de-rated to 510 kW).
   * *CEL Status:* Delisted upon supersession of CEL-2024-Q4; absent from current CEL-2025-Q2. Field Services Crew 12 relied on Footnote 1 citing the superseded 2024 list. Under ENG-PRC-014 §3 Corollaries 3 & 4, historical footnotes confer no eligibility.
   * *Carriage Call:* **NOT CARRIED.**
   * *Waiver Posture:* Ineligible for waiver; mandatory on-site witness testing required.
4. **Lockmere Middle School Array (720 kW):**
   * *Equipment Installed:* 4 × Torvane Electric TE-180K (180 kW each).
   * *CEL Status:* Carried on CEL-2025-Q2 (Sheet `Inverters`, Row 14; UL 1741-SB).
   * *Carriage Call:* **CARRIED.**
   * *Waiver Posture:* Waiver-eligible; pending formal Standards Engineering signature.
5. **Marden Falls WRF Array (980 kW):**
   * *Equipment Installed:* 4 × Solmery Power SM-245K-3P (245 kW each).
   * *CEL Status:* Carried on CEL-2025-Q2 (Sheet `Inverters`, Row 7; UL 1741-SB).
   * *Carriage Call:* **CARRIED.**
   * *Waiver Posture:* Waiver-eligible; pending formal Standards Engineering signature.

---

## 4. Witness-Test Scope & Scheduling Package (Unlisted Arrays)

Governing arrays: **Darnwick Elementary School** and **Holcott Public Library**.

* **Technical Standard & Basis:** IEEE 1547.1-2020 (*IEEE Standard Conformance Test Procedures for Equipment Interconnecting Distributed Energy Resources with Electric Power Systems*), DIS-01 Rev 4 §6, and DPS-07 Rev 2 §6.2.
* **Scope of On-Site Witness Tests:**
  1. *Anti-Islanding Functional Trip Test (IEEE 1547.1 Clause 5.1):* Utility visible disconnect opened at $\ge 25\%$ rated export; cease-to-energize verified within $t \le 2.0\text{ s}$ without intentional islanding.
  2. *Protective Voltage & Frequency Trip Thresholds (DIS-01 §6):* Calibrated secondary signal injection for ANSI 59-1/2, 27-1/2, 81O, and 81U clearing times.
  3. *Dynamic Ride-Through Conformance:* Control profile interrogation to confirm IEEE 1547-2018 Category II settings without trip within mandatory ride-through ranges.
  4. *Cease-to-Energize / Reconnect Delay:* Grid reconnection verified with mandatory $300\text{ s}$ ($5\text{ min}$) delay monitoring stable voltage/frequency.
  5. *Phase Rotation, Polarity, & Grounding:* Phase rotation, CT/PT polarity, and 3-point fall-of-potential grounding resistance ($R \le 5.0\ \Omega$).
* **Execution & Witnessing Roles:**
  * *Performed By:* Licensed electrical contractor / EPC commissioning agent (supplies site-specific test script, calibrated secondary injection test sets, and qualified high-voltage electricians).
  * *Witnessed & Approved By:* Alleniom Utilities Witness Engineer (Field Engineering / Standards Engineering designated representative; logs calibration data, verifies clearing timers, and executes Form COMM-01).
* **Documentary Prerequisites (Required on File Prior to Test Scheduling):**
  1. Stamped as-built single-line diagram and Distribution Protection password-locked settings sheet.
  2. Manufacturer factory type-test reports and UL 1741 conformance certificates for installed serial numbers.
  3. Signed Authority Having Jurisdiction (AHJ) electrical inspection release.
  4. Formal contractor site commissioning test procedure submitted $\ge 10$ business days in advance.
  5. NIST-traceable calibration certificates (within 12 months) for all injection sets and test instrumentation.

---

## 5. System Operations Center (SOC) Release Authority Audit

Under **TCS-02 §5** and SOC PTO-Hold Log (`DER-EQP-SOC-PTOH`) standing orders: **Zero (0) arrays can be released by the SOC as of July 14, 2025.**

* **Cravenwood High School (860 kW):** SOC Hold. RTU uninstalled; customer station power stubbed; telemetry open.
* **Darnwick Elementary School (640 kW):** Dual Hold. RTU unallocated; mandatory witness test outstanding.
* **Holcott Public Library (510 kW):** Dual Hold. RTU unallocated; mandatory witness test outstanding.
* **Lockmere Middle School (720 kW):** Procedural Hold. Physical construction complete; utility RTU (`RTU-LKM-171-04`) installed and live SCADA telemetry verified since 06/17/2025. **Release blocked** solely awaiting written Standards Engineering waiver execution (Evan Solberg) on Checklist Section 9.
* **Marden Falls WRF (980 kW):** Procedural Hold. Physical construction complete; utility RTU installed and live SCADA telemetry verified with Cascade Substation. **Release blocked** solely awaiting written Standards Engineering waiver execution (Evan Solberg) on Checklist Section 8.

---

## 6. Case Tracking Actions & Package Filing Confirmation

1. **Child Scheduling Items Logged (Case #45):**
   * `WT-SCHED-01`: On-site witness test scheduled for Darnwick Elementary School (Arvexa PV-750).
   * `WT-SCHED-02`: On-site witness test scheduled for Holcott Public Library (Selvix SV-720).
2. **Batch Determination Recorded (Case #45):**
   * Formal determination logged documenting 5 active sites, Tresbay withdrawal, carriage calls (3 carried, 2 unlisted), witness test mandates, and SOC release holds.
3. **Case Closure:**
   * Case #45 closed with standing scheduling items and package determinations in complete alignment.
4. **Document Store Filing:**
   * Document compiled and filed as `Municipal_Witness_Test_Package.docx` in `/filesystem/Commissioning/Municipal/Municipal_Witness_Test_Package.docx` (with backup copy at `/filesystem/Municipal_Witness_Test_Package.docx`).