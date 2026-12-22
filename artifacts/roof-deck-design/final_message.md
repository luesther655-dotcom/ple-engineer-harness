An independent engineering check has been performed on the submitted roof deck design package for Building A of the DC-2 Helena Data Centre.

### 1. Verification and Results
* **Deliverable Structure & Integrity**: The archive `output/submission.zip` is complete and contains all four mandatory deliverable files at its root: `deck_design.xlsx`, `roof_deck_plan.dxf`, `constraint_register.xlsx`, and `design_basis.md`.
* **Design Basis & Environmental Loading**:
  * Ground snow $p_g = 63.0\text{ psf}$ per site-specific study `SNOW-2026-014`; with $C_e = 0.90$, $C_t = 1.0$, and Risk Category III importance factor $I_s = 1.10$, flat roof snow load $p_f = 43.66\text{ psf}$, snow density $\gamma = 22.19\text{ pcf}$, and balanced depth $h_b = 1.968\text{ ft}$.
  * Unreduced roof live load $L_r = 20.0\text{ psf}$ governed by UFC 3-301-01 Table E-1 due to small deck panel tributary area ($A_t = 18\text{ sq ft} \le 200\text{ sq ft}$).
  * Wind velocity pressure $q_h = 29.93\text{ psf}$ ($V = 115\text{ mph}$, Exp C, $h = 32\text{ ft}$, $K_z = 1.04$, $K_d = 0.85$); characteristic dimension $a = 12.8\text{ ft}$.
  * Effective seismic weight $W = 26.73\text{ psf}$ includes roof dead load ($18.0\text{ psf}$) plus 20% of flat roof snow ($0.20 \times 43.66 = 8.73\text{ psf}$) per EOR-DC-RD-01 §7.2 ($p_f > 30\text{ psf}$). Lateral diaphragm demand $F_{px} = 195.5\text{ kips}$, lateral wind forces $W_x = 114.9\text{ kips}$ and $W_y = 153.2\text{ kips}$.
  * In-plane diaphragm deflections ($\Delta_{dia} \approx 0.28\text{ in}$ to $0.42\text{ in}$) compared against story frame drifts confirm `SEMI-RIGID` classification.
* **Snow Drift Geometry & Surcharges**:
  * `MEP-PH-1` Face `W`: Leeward fetch $l_u = 120.0\text{ ft}$ governs over windward $60.0\text{ ft}$, yielding $h_d = 4.702\text{ ft} \le h_c = 10.032\text{ ft}$, peak surcharge of $104.3\text{ psf}$, width $18.81\text{ ft}$, bounding coordinates $x = 60.0\text{ ft}$ to $41.2\text{ ft}$.
  * `SCR-N` Face `S`: Evaluated with minimum fetch threshold ($l_u = 20.0\text{ ft}$), giving $h_d = 1.913\text{ ft} \le h_c = 4.032\text{ ft}$, peak surcharge of $42.4\text{ psf}$, bounding coordinates $y = 166.0\text{ ft}$ to $158.4\text{ ft}$.
  * `PARAPET` Face `N`: North parapet windward drift $h_{d,ww} = 4.199\text{ ft} > h_c = 1.532\text{ ft}$ is truncated at the top of parapet; peak surcharge $= h_c \gamma = 34.0\text{ psf}$, width $= 12.26\text{ ft}$, bounding coordinates $y = 180.0\text{ ft}$ to $167.7\text{ ft}$.
  * `RTU-1` Face `E`: Obstruction height $h = 7.0\text{ ft}$ ($h_c = 5.032\text{ ft} > 2.0\text{ ft}$) triggers drift; windward fetch $l_u = 204.0\text{ ft}$ yields $h_{d,ww} = 4.418\text{ ft} \le h_c$, peak surcharge of $98.0\text{ psf}$, bounding coordinates $x = 36.0\text{ ft}$ to $53.7\text{ ft}$.
* **Deck Constructability & Framing Takeoff**:
  * Procurement compliance: 16 gage steel deck is excluded due to its 14-week mill lead time exceeding the 9-week project allowance. The design utilizes only 18 gage and 20 gage Nordeck B-36 deck (2 gages $\le 2$).
  * Attachment patterns: Limited to 2 patterns ($\le 3$), utilizing `36/7` fastening with `SCREW-10` sidelap screws at 4/span in high-uplift/drift perimeter zones and 3/span elsewhere, satisfying §10.4 minimum attachment rules along perimeter edges and framed openings `RO-1`, `RO-2`, and `RO-3`.
  * Geometry: 7 deck zones defined by 14 non-overlapping rectangles ($\le 12$ zones, $\le 14$ rectangles), with all boundaries aligned with the $6.0\text{ ft} \times 6.0\text{ ft}$ joist and sidelap grid. Framed openings and their enclosing framing cells are excluded from deck coverage.
  * Bill of Materials: Accurately reconciles $21,600\text{ sf}$ of 18 gage deck, $20,592\text{ sf}$ of 20 gage deck, 50,630 support fasteners, and 23,200 sidelap screws.
* **CAD Plan & Constraint Register**:
  * `roof_deck_plan.dxf` contains closed `LWPOLYLINE` boundaries on `S-DECK-ZONE`, zone labels on `S-DECK-TEXT`, grid framing on `S-FRAMING`, and framed openings on `S-OPENING`.
  * `constraint_register.xlsx` contains 91 verified governing citations without superseded documents, cross-document contamination, or unsupported numerical values.

### 2. Unresolved Issues / Field Follow-ups
* None. All hard governing limits, procurement lead-time restrictions, drift surcharges, and constructability rules are satisfied and documented.