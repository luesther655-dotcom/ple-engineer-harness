Saved and reopened /filesystem/Municipal_Witness_Test_Package.docx. ### Final Engineering Summary & Package Filing Notification

**To:** Evan Solberg, Standards Engineer, Standards Engineering  
**From:** Senior Technical Reviewer, DER Program Office  
**Date of Record:** July 14, 2025  
**Subject:** Transmittal of Municipal Witness-Test Scope & Scheduling Package (`ENG-PKG-2025-MUNI-01`)  
**Filing Location:** `/Commissioning/Municipal/Municipal_Witness_Test_Package.docx`

---

### Executive Determination & Status of Municipal Arrays as of July 14, 2025

#### 1. Batch Scope Determination
As of July 14, 2025, the candidate batch covered by `Checklist_Cravenwood_High.pdf` through `Checklist_Tresbay_Community_Center.pdf` was audited against Program Office commissioning records and queue status:
* **In-Scope Arrays (5):**
  1. **Cravenwood High School Array** (860 kW)
  2. **Darnwick Elementary School Array** (640 kW)
  3. **Holcott Public Library Array** (510 kW)
  4. **Lockmere Middle School Array** (720 kW)
  5. **Marden Falls WRF Array** (980 kW)
* **Out-of-Scope Array (1):**
  * **Tresbay Community Center Array** (560 kW) withdrew its request on July 9, 2025, per official case tracking records, removing it from this active commissioning determination batch prior to the July 14, 2025 cutoff.

---

#### 2. Certified Equipment List (CEL) Carriage Determinations
Each in-scope facility was audited against the governing standard `ENG-PRC-014 Rev 3 §3` & `§4.1` and the active Certified Equipment List (`CEL-2025-Q2`, effective 04/30/2025):

* **Cravenwood High School Array:**
  * *Installed Inverter:* Solmery Power SM-215K-3P ($4 \times 215\text{ kW} = 860\text{ kW}$).
  * *Carriage Finding:* **CARRIED** (`CEL-2025-Q2`, Inverters Sheet, Row 6).
  * *Status:* Threshold eligible for witness-test waiver under `ENG-PRC-014 §4.1`. Referred to Standards Engineering for written Section 6 waiver disposition.
* **Darnwick Elementary School Array:**
  * *Installed Inverter:* Arvexa PV-750 ($640\text{ kW}$).
  * *Carriage Finding:* **NOT CARRIED** (Completely unlisted on `CEL-2025-Q2`; never listed on prior editions). Field checklist note citing "copy-forward" is procedurally void under `ENG-PRC-014 §3`.
  * *Status:* Strictly ineligible for waiver. Mandatory on-site IEEE 1547.1 witness test required prior to PTO.
* **Holcott Public Library Array:**
  * *Installed Inverter:* Selvix SV-720 ($510\text{ kW}$).
  * *Carriage Finding:* **NOT CARRIED** (Delisted upon republication of `CEL-2025-Q2` due to manufacturer discontinuance / non-renewal under UL 1741-SB; present only on superseded `CEL-2024-Q4`).
  * *Status:* Under `ENG-PRC-014 §3` Corollaries 3 & 5, superseded listings confer zero eligibility. Mandatory on-site IEEE 1547.1 witness test required prior to PTO.
* **Lockmere Middle School Array:**
  * *Installed Inverter:* Torvane Electric TE-180K ($4 \times 180\text{ kW} = 720\text{ kW}$).
  * *Carriage Finding:* **CARRIED** (`CEL-2025-Q2`, Inverters Sheet, Row 14).
  * *Status:* Threshold eligible for witness-test waiver. Referred to Standards Engineering for written Section 6 waiver disposition.
* **Marden Falls WRF Array:**
  * *Installed Inverter:* Solmery Power SM-245K-3P ($4 \times 245\text{ kW} = 980\text{ kW}$).
  * *Carriage Finding:* **CARRIED** (`CEL-2025-Q2`, Inverters Sheet, Row 7).
  * *Status:* Threshold eligible for witness-test waiver. Referred to Standards Engineering for written Section 6 waiver disposition.

---

#### 3. Witness-Test Package for Non-Carried Arrays (Darnwick Elementary & Holcott Library)
* **Governing Basis:** IEEE 1547.1-2020, `DIS-01 Rev 4 §6`, and `DPS-07 Rev 2 §6.2`.
* **Prerequisites on File Prior to Dispatch:**
  1. Approved site-specific IEEE 1547.1 test plan endorsed by Standards Engineering.
  2. Signed Protection Settings Sheet & Coordination Memo matching IEEE 1547-2018 Category II profiles.
  3. NIST/ISO 17025-traceable calibration certificates ($\le 12$ months) for all injection test sets and power quality analyzers.
  4. Manufacturer type-test evidence (UL 1741 NRTL laboratory reports).
  5. Local electrical AHJ inspection sign-off.
  6. Closed mechanical/grounding punch lists ($\le 5.0\,\Omega$ resistance).
* **Required Tests:**
  1. Over/Undervoltage trip threshold and clearing time tests (ANSI 27/59).
  2. Over/Underfrequency trip threshold and clearing time tests (ANSI 81O/81U).
  3. Anti-islanding loss-of-source trip test ($\le 2.0\text{ s}$ clearing time).
  4. Cease-to-energize, reconnect delay ($\ge 300\text{ s}$ stable grid hold), and ramped power restoration.
* **Roles:** Testing is performed by the Customer's certified commissioning contractor / NETA testing craft; independently observed, verified, and dispositioned by the Alleniom Field Commissioning Engineer.

---

#### 4. System Operations Center (SOC) Release Readiness as of 07/14/2025
Under `TCS-02 Rev 1 §5` and `DIS-01 Rev 4 §6`, live utility RTU telemetry to Alleniom SCADA is a non-waivable prerequisite for PTO on all DER $\ge 500\text{ kW}$:
* **Marden Falls WRF Array:** **Eligible for Immediate SOC Release.** RTU is installed, fully provisioned, and end-to-end verified live with the SOC. The facility is held solely pending Evan Solberg's written signature on the Section 6 waiver concurrence. Once signed and transmitted to Shift Supervisor Lena Kovalchuk, the SOC PTO hold will be lifted immediately.
* **Cravenwood High School & Lockmere Middle School:** Inverters carried; held by the SOC pending utility RTU delivery and commissioning under Operating Guideline `OG-17`.
* **Darnwick Elementary School & Holcott Public Library:** Held by the SOC on dual gating grounds: outstanding mandatory on-site witness tests and unprovisioned RTU telemetry.

---

#### 5. Case Tracking & Closure
* **Scheduling Items Logged:**
  * `SCHED-WT-2025-DARN-01` logged for Darnwick Elementary School Array.
  * `SCHED-WT-2025-HOLC-01` logged for Holcott Public Library Array.
* **Case Reconciliation:** Master Case `CASE-COMM-2025-MUNI-BATCH` (Work Package #45) has been updated with the complete batch determination. The in-scope arrays, waiver referrals, and standing witness-test scheduling items agree on the record, permitting formal case disposition.
* **Deliverable Verification:** The complete technical review and scheduling package has been compiled and saved directly into the Program Office document store as `/Commissioning/Municipal/Municipal_Witness_Test_Package.docx`.