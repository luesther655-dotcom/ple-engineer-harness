# Independent Engineering Check and Final Submission Package Summary

**Project:** Continental Divide Data Center — Building B Lateral Delegated Design  
**Deliverable Archive:** `output/submission.zip` (verified complete and directly inspectable)  
**Deliverables Included:**
1. `design_record.json`
2. `diaphragm_plan.dxf`
3. `seismic_calculations.xlsx`
4. `constraint_register.xlsx`
5. `design_basis.md`

---

### Key Engineering Results and Design Basis

1. **Governing Seismic Parameters & System Selection:**
   * **Codes & Standards:** 2024 IBC (ARM 24.301.131), ASCE/SEI 7-22, ACI 318-19, AISI S310.
   * **Site & Occupancy:** Latitude 46.6832, Longitude -111.9756; Site Class D (`GEO-2026-071`); Risk Category III ($I_e = 1.25$) per `OBD-CDDC-B` §1.4 / `SDC-02` §2 (911 emergency communications facility).
   * **Ground Motion:** $S_{DS} = 0.407\text{ g}$, $S_{D1} = 0.149\text{ g} \rightarrow$ **Seismic Design Category C** (SDC C).
   * **SFRS Selection:** **Intermediate Precast Shear Walls** (`intermediate_precast`), permitted in SDC C without structural height limit (ASCE 7-22 Table 12.2-1 line A.3; $R = 4.0$, $\Omega_0 = 2.5$, $C_d = 4.0$). Flexible diaphragm reduction applied: $\Omega_{0,\text{collector}} = 2.0$.
   * **Design Format:** LRFD ($\phi = 0.60$ for steel deck diaphragm shear per AISI S310; $\phi = 0.75$ for precast wall embedded connectors per RPC catalogue).

2. **As-Built Discrepancies Resolved:**
   * **South Wall Opening D-3 / D-4:** Dock opening D-3 widened to 15.5 ft clear width (start 78.0 ft); D-4 shifted to start 109.5 ft (width 14.0 ft) per `RFI-041` and erection scan `ERL-2026-08`.
   * **North Wall Louver L-2:** Recast to shop ticket Rev B at 16.0 ft width (start 154.0 ft) per `PCS-014` and `RFI-041`.
   * **West Wall Opening EY-1:** Field-widened to 44.0 ft (start 84.0 ft, end 128.0 ft) for generator bus duct clearance per `RFI-041`.
   * **Geotechnical Report:** `GEO-2026-071` (Site Class D) explicitly governs over superseded `GEO-2019-118`.

3. **Seismic Demands & Diaphragm Behavior:**
   * **Effective Seismic Weight:** Phase 1 total $W = 1,933.0\text{ kips}$ (roof dead load: 784.0 kips; Phase 1 RTUs: 45.0 kips; net solid tributary wall panels: 1,104.0 kips). Future Phase 2 adds 16.0 kips ($W_{\text{future}} = 1,949.0\text{ kips}$).
   * **Base Shear Coefficient:** $T_a = 0.020(28.0)^{0.75} = 0.244\text{ s}$, $C_s = \frac{0.407}{4.0/1.25} = 0.1272$. Phase 1 base shear $V = 245.9\text{ kips}$.
   * **Diaphragm Unit Forces:** Under ASCE 7-22 §12.10.1.1, $F_{px} = C_s w_{px} = 0.1272 w_{px}$ (governed within the bounds $[0.1018 w_{px}, 0.2035 w_{px}]$).
     * E-W loading: $w_{px} = 772.1\text{ plf}$, $F_{px} = 185.3\text{ kips}$, maximum unit shear $545.0\text{ plf}$.
     * N-S loading: $w_{px} = 1137.2\text{ plf}$, $F_{px} = 204.7\text{ kips}$, maximum unit shear $451.7\text{ plf}$.
   * **Parapet Lever Action Transfer:** Panel height $h_w = 28.0\text{ ft}$, parapet cantilever $h_p = 3.0\text{ ft}$. Parapet inertial transfer to roof deck $= 316.1\text{ plf}$. Tributary wall weight $W_p = 1,716.1\text{ plf}$.
   * **Out-of-Plane Anchorage:** With flexible diaphragm amplification $k_a = 2.0$ (ASCE 7-22 §12.11.2.1), $F_p = 0.4 S_{DS} I_e k_a W_p = 700.0\text{ plf}$. Anchor spacing at 6.0 ft o.c. (joist seats) yields demand $= 4.20\text{ kips} \le \phi T_n = 7.05\text{ kips}$ (WA1, Pass).

4. **Component Selection & Diaphragm Layout:**
   * **Deck Patterns (BDS-2026-DT Table 4):**
     * High-shear corner/perimeter zones Z1, Z4, Z9, Z12: Pattern P3 ($\phi S_n = 663\text{ plf} > 550\text{ plf}$).
     * Intermediate shear zones Z2, Z3, Z5, Z8, Z10, Z11: Pattern P2 ($\phi S_n = 474\text{ plf} > 450\text{ plf}$).
     * Low-shear interior zones Z6, Z7: Pattern P1 ($\phi S_n = 333\text{ plf}$).
   * **Boundary Chords & Drag Struts:** Continuous perimeter chords and opening trimmers are C1 (L4x4x3/8, $\phi P_n = 95.0\text{ kips}$). Drag struts spanning openings $\ge 12\text{ ft}$ are C2 (L6x4x1/2, $\phi P_n = 148.0\text{ kips}$), designed for amplified seismic forces ($\Omega_0 = 2.0$).
   * **Subdiaphragms:** Continuous ties spanning 60.0 ft with depth 24.0 ft (span-to-depth ratio $= 2.5 \le 2.5$).

5. **Cost Compliance:**
   * Lateral scope installed cost: **$349,780 USD**, safely within the **$395,000 USD** capital cap (`PROC-114`).
   * Selecting intermediate precast shear walls saved over $160,000 compared to special precast walls without compromising code compliance or structural reliability.

---

### Verification and Quality Audit Summary
* All 5 deliverables in `output/submission.zip` were reopened and verified against governing project documents and template schemas.
* No null values, missing keys, or empty formula cells exist.
* The DXF drawing contains both required orthogonal plan views, dimensioned deck zones, load annotations, chord/collector callouts, and required layer standards.