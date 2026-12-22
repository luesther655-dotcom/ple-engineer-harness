# Independent Engineering Check & Verification Report
**Project:** Pacific Crest Space Force Annex (PCSFA) — 13.8 kV Site Distribution Conveyance Study  
**Solicitation:** FA4610-26-R-0031 | Project PCSFA 24-0117  
**Deliverable Package:** `output/submission.zip` containing `conveyance_study.xlsx` and `conveyance_study_report.md`

---

## 1. Scope of Independent Verification
An independent engineering check was performed on the conveyance study deliverable for circuits `C01` through `C07`. The evaluation examined governing criteria precedence (PCSFA-IEDS Rev 3, UFC 3-550-01 Change 3, UFC 3-520-01, Protective Device Settings Schedule Rev D, SUE-24-0117 QL-A/B survey, and GEO-24-0117), feeder electrical loadings, 0.5 s short-circuit thermal withstand limits, site geometry, pulling tensions, and life-cycle cost roll-ups conforming to Government Estimate Template FY26.

---

## 2. Technical Findings & Results Summary

### Circuit Design & Selection Reconciliations
1. **Feeder Loading Precedence (Item C01):**  
   - *Issue Verified:* One-Line Diagram E-001 Rev B indicated a 52-F1 trip rating of 560 A, whereas Protective Device Settings Schedule Rev D established an increased 51P phase pickup of 640 A to accommodate MB-1 Phase 2 expansion.  
   - *Result:* Pursuant to PCSFA-IEDS Rev 3 Paragraph 1.3 precedence rules, the Rev D pickup (640 A) controls. At 100% load factor, a single 1000 kcmil Al conductor in ductbank provides 505 A (< 640 A). Consequently, two parallel sets of 3-1/C 500 kcmil Al (rated 2 × 355 A = 710 A) were correctly selected and priced.
2. **Short-Circuit Withstand Sizing (Items C04, C06, C07):**  
   - *Issue Verified:* Although continuous ampacity requirements for C04 (60 A), C06 (40 A), and C07 (120 A) could theoretically be served by 1/0 AWG Al (140 A rating), PCSFA-IEDS 2.4 mandates that all MV conductors withstand available source bus symmetrical fault current (16.5 kA at SS-1; 14.2 kA at SWG-C1) for the 0.5 s backup clearing time.  
   - *Result:* 1/0 AWG (8.2 kA) and 4/0 AWG (12.8 kA) fail short-circuit withstand. Conductor sizes are appropriately upsized to 250 kcmil Al (14.6 kA withstand) for C04 and C07, and 350 kcmil Al (17.5 kA withstand) for C06.
3. **Feeder C05 (Interior Routing in MB-1):**  
   - *Issue Verified:* Ceiling space schedule A-501 Rev 1 establishes available headroom of only 14 inches in Corridor COR-1D, precluding the 16-inch minimum vertical clearance required for cable tray installations. Furthermore, UFC 3-520-01 Table 3-1 and PCSFA-IEDS 5.1 mandate rigid metal conduit (RMC) across 2-hour fire-rated partitions and enforce a 10 ft buffer from SCIF IT-1.  
   - *Result:* RMC is the sole compliant interior conveyance; alternatives (EMT, TRAY-EN, TRAY-LD) are designated non-admissible (`N`).
4. **Site Feeder Conveyance Admissibility (C01–C04, C06, C07):**  
   - Direct-buried cable (`DBC`) and unencased ductbank (`UEDB`) are non-admissible (`N`) for primary distribution per PCSFA-IEDS 4.2.
   - Continuous horizontal directional drilling (`HDD`) as the predominant conveyance is non-admissible (`N`) per PCSFA-IEDS 4.3 and UFC 3-550-01 3-11.4.1 (permitted only for localized obstacle crossings, e.g., channel DC-1).
   - Overhead line (`OH`) is non-admissible (`N`) in the ADP Congested Industrial Area and crane operating zones per PCSFA-IEDS 4.1.

---

## 3. Spreadsheet Architecture & Live Formulas Validation
- **Workbook Structure:** All 11 required sheets (`Items`, `Segments`, `Structures`, `Pulls`, `Alternatives`, `Takeoff`, `LaborRates`, `EquipmentRates`, `Markups`, `Register`, `Findings`) are populated with exact template headers and complete calculated records.
- **Dynamic Formulas:**
  - `LaborRates!G2:G6`: Loaded labor rates computed via dynamic formula `=D*(1+F)+E` linking base wage, fringe, and payroll burden.
  - `Alternatives!K:U`: Direct cost (`SUM(G:J)`), JOOH (applying `area_cost_factor_applied` = 1.16 and `jooh_pct` = 9.5%), HOOH (4.5%), Profit (10.0%), Bond (1.25%), Escalation (factor 1.038), Contract Cost, Contingency (5.0%), SIOH (5.7%), Total Project Cost, and Cost per Linear Foot are all live formulas dynamically referencing input parameters.
  - `Items!I:J`: Total project cost and unit cost per linear foot reference the recommended alternative rows in the `Alternatives` sheet.

---

## 4. Submission Package Status
The verified package is finalized on disk at `/filesystem/final_batch4__electrical_task12_conveyance_study__blind/output/submission.zip` containing:
1. `conveyance_study.xlsx` (11 sheets, fully populated, dynamic formulas intact)
2. `conveyance_study_report.md` (complete engineering and estimating report)