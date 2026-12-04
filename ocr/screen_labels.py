"""Étiquettes vérifiées à la main pour les composantes extraites des captures (voir ocr.screens / ocr.review_sheets).

Chaque planche (chiffre prédit, n°) est une grille 20 colonnes (A..T) x lignes (1..12). Par défaut une cellule garde le
chiffre prédit ; `LABELS` donne les exceptions : « chiffre réel -> cellules », -1 = pas un chiffre exploitable
(×, +, lettre, trait coupé, gribouillis).  Pour les planches très polluées, "default": -1 : seules les cellules
listées sont gardées.  Les « 1 » (traits verticaux) sont jugés par règle de forme (keep_one)."""
from __future__ import annotations

import numpy as np

COLS = 20

# (chiffre prédit, n° de planche) -> {"default": -1 (optionnel), chiffre: "A1 B2 ..."}
LABELS: dict[tuple[int, int], dict] = {
    (0, 1): {-1: "A1 B1 C1 D1 G1 I1 K1 H2 T1 A2 S2 T3 Q7"},
    (2, 1): {
        -1: "A1 G1 I1 K1 L1 O1 Q1 D2 H2 L2 S2 A3 F3 Q3 R3 T3 B4 P4 L5 H6 G7 J7 K7 N7 Q7 I8 L8 T8 A9 D9 E11 N11 I12",
        7: "H1 O2 P2 Q2 J3 O3 S4 A5 D5 O5 F6 F7 E8 R8 E9 J9 T9 J10 F11 G11 T11 E12", 3: "S1 K3 C4 L6",
    },
    (2, 2): {-1: "P1 A2 D2 L4 T4 O5 P5 O6", 7: "C1 I1 L1"},
    (3, 1): {
        -1: "A1 D1 G1 H1 I1 J1 M1 Q1 A2 E2 J2 P2 R2 S2 T2 B3 D3 G3 H3 J3 L3 Q3 E4 D4 G4 I4 M4 O4 T4 A5 E5 P5 A6 F6 "
            "D8 T8 L9 K9 J11",
        5: "E1 G2 E3 B5 O6", 8: "O1 I2", 7: "R1 D2", 9: "K2",
    },
    (4, 1): {
        "default": -1,
        4: "H1 J1 N1 P1 G2 J2 T2 A3 B3 F3 A4 E4 H4 L4 P4 Q4 T4 D5 H5 N5 P5 S5 A6 B6 D6 E6 F6 J6 L6 R6 C7 D7 E7 H7 "
           "J7 N7 O7 P7 S7 T7 B8 C8 E8 G8 L8 M8 N8 P8 R8 S8 T8 A9 B9 D9 E9 G9 H9 O9 R9 S9 A10 C10 D10 E10 F10 G10 "
           "J10 K10 L10 O10 Q10 R10 S10 T10 A11 B11 C11 E11 G11 K11 L11 N11 O11 R11 S11 D12 E12 F12 H12 J12 K12 "
           "L12 M12 N12 O12 Q12 R12 S12",
        8: "B1", 0: "C1",
    },
    (4, 2): {-1: "J1 N1 P1 R1 S1 A2 D2 E2 H2 O2 S2 A3 E3 G3 H3 R3 S3 T3 G4 J4 N4 S4 B5 D5 E5"},
    (5, 1): {
        -1: "L1 R1 A2 B2 F2 I2 J2 L2 P2 T2 B3 E3 Q3 M4 O4 S4 L5 H6 I6 O6 F10 P8 T12",
        9: "A1", 3: "E1 H1 I1 N1 O1 P1 Q1 S1 C2 D2 E2 H2 R2 L3 C4 R4", 8: "J1", 6: "K1 J4", 4: "G2", 0: "K2",
    },
    (6, 1): {
        -1: "A1 B1 C1 D1 F1 G1 H1 I1 J1 K1 L1 S1 B2 D2 E2 F2 G2 I2 K2 L2 M2 N2 O2 P2 R2 T2 A3 B3 H3 N3 C4 I4 E5 G5 E7 E9",
        8: "E1 C2", 4: "M1",
    },
    (7, 1): {
        "default": -1,
        2: "A1 D1 E1 F1 J1 K1 L1 P1 Q1 R1 S1 C2 D2 I2 K2 L2 M2 Q2 F3 J3 K3 L3 N3 O3 Q3 R3 S3 T3 K4 R4 H5 L5 M5 N5 "
           "Q5 S5 B6 C6 O6 E7 H7 K7 O7",
        7: "H1 O1 T1 A2 B2 E2 G2 H2 N2 P2 S2 E3 G3 H3 P3 D4 E4 G4 H4 M4 N4 O4 P4 T4 B5 C5 F5 J5 O5 P5 T5 A6 D6 E6 F6 "
           "H6 J6 K6 N6 P6 S6 T6 A7 B7 C7 D7 F7 G7 J7 L7 N7 Q7 R7 S7 A8 B8 C8 D8 E8 F8 I8 J8 K8 L8 O8 P8 Q8 T8 "
           "A9 B9 C9 F9",
        1: "M1", 3: "J2 I4", 4: "F4",
    },
    (8, 1): {
        "default": -1,
        8: "K1 H2 I2 L2 E3 F3 H3 M3 R3 H4 A5 B5 T5 L5 C6 E6 G6 K6 L6 M6 N6 S6 D7 G7 H7 I7 K7 L7 M7 P7 Q7 R7 S7 D8 "
           "F8 G8 H8 J8 M8 N8 P8 Q8 R8 S8 A9 B9 C9 D9 F9 G9 H9 I9 J9 N9 P9 Q9 S9 B10 C10 D10 E10 F10 G10 H10 I10 "
           "J10 L10 M10 N10 O10 P10 Q10 S10 R10",
        2: "I1 L1 N1 R1 B2 D2 E2 G2 T3 G5",
    },
    (9, 1): {
        "default": -1,
        9: "I1 M1 O1 Q1 T2 A3 B3 D3 F3 G3 I3 K3 L3 N3 O3 R3 S3 T3 A4 C4 D4 E4 F4 G4 H4 I4 J4 K4 L4 M4 N4 O4 P4 Q4 "
           "R4 S4 T4 A5 B5 C5 D5 E5 F5 G5 H5 I5 J5 K5 M5 N5 O5 P5 Q5 R5 S5 T5 A6 B6 C6 D6 E6 F6 G6 H6 I6 J6 K6 "
           "L6 M6 N6 O6 P6 Q6 R6 S6 T6",
        5: "E1 H1 P1 S1 E3", 3: "J1 J3 M3", 2: "C3", 7: "B4",
    },
}


def cell_index(cell: str) -> int:
    col, row = ord(cell[0]) - 65, int(cell[1:])
    return (row - 1) * COLS + col


def keep_one(img: np.ndarray) -> bool:
    """Un « 1 » : trait allongé, vertical ou penché vers la droite (≤ ~35°), pas une barre ni une courbe."""
    ys, xs = np.nonzero(img > 0.3)
    if len(xs) < 10:
        return False
    h, w = ys.max() - ys.min() + 1, xs.max() - xs.min() + 1
    if h < 2.2 * w:
        return False
    var_y = ys.var() or 1.0
    tilt = -np.cov(xs, ys)[0, 1] / var_y        # >0 : « / »
    if not -0.15 <= tilt <= 0.7:
        return False
    # parenthèses : un « 1 » est droit ; on mesure l'écart des pixels à leur droite d'ajustement
    a, b = np.polyfit(ys, xs, 1)
    resid = xs - (a * ys + b)
    return float(np.abs(resid).max()) <= 0.075 * h


def build() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Applique les étiquettes. Retourne (images N x 784, étiquettes N, id de capture) pour les chiffres retenus."""
    from .screens import OUT
    d = np.load(OUT / "components.npz", allow_pickle=True)
    o = np.load(OUT / "order.npz")
    X, meta = d["X"], d["meta"]
    per_sheet = 240
    xs, ys, srcs = [], [], []
    for c in range(10):
        idx = o[str(c)]
        for k in range(0, len(idx), per_sheet):
            sheet = k // per_sheet + 1
            spec = LABELS.get((c, sheet), {})
            default = spec.get("default", c)
            lab = {}
            for lbl, cells in spec.items():
                if lbl == "default":
                    continue
                for cell in cells.split():
                    lab[cell_index(cell)] = lbl
            for j, i in enumerate(idx[k:k + per_sheet]):
                if c == 1:
                    y = 1 if keep_one(X[i]) else -1
                else:
                    y = lab.get(j, default)
                if y < 0:
                    continue
                xs.append(X[i].ravel())
                ys.append(y)
                srcs.append(meta[i][0])
    return np.array(xs, np.float32), np.array(ys), np.array(srcs)
