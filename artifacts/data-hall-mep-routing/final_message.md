### Data Hall 1 (`hall_seed000_d000`) MEP Coordination Model — Build & Verification Summary

The coordinated 3D BIM model and MEP routing script for Data Hall 1 have been built and verified against the architectural, MEP, and fire suppression drawing sheets (`A-101`, `A-301`, `A-601`, `A-602`, `E-101`, `M-101`, `F-101`).

#### 1. Implementation Overview (`output/solution.py`)
- **Building and Fit-out Infrastructure**:
  - Rebuilt exact access floor, perimeter walls, and full-height structural columns ($600 \times 600\text{ mm}$).
  - All 128 cabinets placed as `IfcFurniture` (`USERDEFINED` / `"Rack"`) with proper facing rotations, dimensions, and `Pset_DCM_Rack`.
  - All 22 CRAHs (4 perimeter units CRAH-01 to CRAH-04, plus 18 in-row CRAHs) as `IfcUnitaryEquipment` with `Pset_DCM_CRAH`.
  - All 6 row-end PDUs as `IfcElectricDistributionBoard` with `Pset_DCM_PDU` and dedicated clearance envelopes.
  - Cold-aisle containment roofs and doors per `A-602`.
  - Fire suppression grid consisting of 79 sprinkler heads (`IfcFireSuppressionTerminal`) modeled at roof and in-aisle elevations per `F-101`.
- **MEP Overhead Services Routing**:
  - **Telecom Cable Tray (`CT-1`)**: Formed as continuous connected `IfcCableCarrierSegment` runs ($W=683\text{ mm}, H=127\text{ mm}$) at $Z_{\text{bot}} = 2790\text{ mm}$. Connected from the West entry trunk along $X = 1400\text{ mm}$ across all six rack rows.
  - **Power Busway (`BW-1`)**: Formed as continuous connected `IfcCableSegment` / `BUSBARSEGMENT` ($W=128\text{ mm}, H=147\text{ mm}$) at $Z_{\text{bot}} = 2620\text{ mm}$. Connected from the West entry trunk along $X = 600\text{ mm}$ to every row.
  - **Chilled Water Pipe (`CHW-1`)**: Formed as continuous insulated DN100 `IfcPipeSegment` ($r_{\text{insulated}} = 82.55\text{ mm}$) at centerline $Z = 3020\text{ mm}$. Connected from the West entry to the North-South spine ($X = 1000\text{ mm}$), running a perimeter CRAH header ($Y = 1200\text{ mm}$) and dedicated row branches serving all in-row units while steering clear of structural columns and PDU dedicated spaces.

#### 2. Compliance and Verification Checks
- **Schema Validation**: Validated with `ifcopenshell.validate` (`express_rules=True`) reporting **0 errors / schema violations**.
- **Headroom**: Minimum overhead service soffit is at $2620\text{ mm} \ge 2600\text{ mm}$ code minimum headroom.
- **Sprinkler Clearances**: Top of highest insulated pipe is at $3102.55\text{ mm}$, providing $> 472\text{ mm}$ vertical clearance to deflectors ($> 460\text{ mm}$ requirement).
- **Separation & Dedicated Space**:
  - $> 300\text{ mm}$ horizontal separation between cable tray and busway trunks ($X = 1400\text{ mm}$ vs $X = 600\text{ mm}$).
  - Zero CHW piping within the $1800\text{ mm}$ clearance zone directly above all PDUs.
  - Zero hard clashes against structural columns, racks, or containment roofs.
- **Output Artifacts Verified on Disk**:
  - Script: `output/solution.py` (executable via `python3 output/solution.py <dest.ifc>`)
  - IFC4 Model: `output/model.ifc` (282 KB, fully serialized valid IFC4 file)