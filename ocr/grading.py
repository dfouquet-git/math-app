"""Correction automatique d'une tentative : traits -> texte par exercice -> verdict (juste / faux / incertain)."""
from __future__ import annotations

import json
import math
import re

from subjects.math.answer_checker import answer_status, parse_answer
from subjects.math.sheets.builder import build_sheet

from . import classifier
from .glyphs import rasterize
from .segment import recognize

CORRECT_CONF = 0.6      # lecture identique à l'attendu : on accepte dès cette confiance
WRONG_CONF = 0.85       # lecture différente : on ne conclut « faux » que si on est sûr de ce qu'on lit
PAD = 6                 # marge autour d'une zone d'exercice (px de page)


def _dist(zone, pt) -> float:
    x, y, w, h = zone
    dx = max(x - pt[0], 0, pt[0] - (x + w))
    dy = max(y - pt[1], 0, pt[1] - (y + h))
    return (dx * dx + dy * dy) ** .5


def assign(strokes: list, zones: dict[str, list]) -> dict[str, list]:
    """Chaque trait va à l'exercice dont la zone est la plus proche de son centre."""
    out: dict[str, list] = {k: [] for k in zones}
    for st in strokes:
        if not st:
            continue
        cx = sum(p[0] for p in st) / len(st)
        cy = sum(p[1] for p in st) / len(st)
        best = min(zones, key=lambda k: _dist(zones[k], (cx, cy)))
        out[best].append(st)
    return out


def _created(attempt):
    """Date de la tentative (None si absente) : les maths reconstruisent la feuille telle qu'elle était à cette date."""
    return attempt["created_at"] if "created_at" in attempt.keys() else None


def ink_by_exercise(strokes: dict, side: str) -> dict[str, list]:
    """Encre de chaque exercice. Avec les encadrés de réponse (`_boxes`), seule l'encre dont le centre est dans
    l'encadré compte : la démarche, écrite librement ailleurs, est ignorée. Sans encadrés (anciennes feuilles),
    on retombe sur la zone entière de l'exercice."""
    zones = (strokes.get("_zones") or {}).get(side) or {}
    boxes = (strokes.get("_boxes") or {}).get(side) or {}
    sts = strokes.get(side, [])
    if not boxes:
        return assign(sts, zones) if zones else {}
    out: dict[str, list] = {k: [] for k in boxes}
    pad = 8
    for st in sts:
        if not st:
            continue
        cx = sum(p[0] for p in st) / len(st)
        cy = sum(p[1] for p in st) / len(st)
        for k, (x, y, w, h) in boxes.items():
            if x - pad <= cx <= x + w + pad and y - pad <= cy <= y + h + pad:
                out[k].append(st)
                break
    return out


SIMILAR_P = 0.08       # un chiffre lu « autre » reste plausible si le classifieur donnait au moins cette probabilité au chiffre attendu


def similar_to_expected(r, ex) -> bool:
    """La lecture n'est pas la bonne réponse mais lui ressemble : mêmes chiffres à 1-2 près (chiffre plausible pour le
    classifieur), ou un « 1 » en trop (barre de fraction oblique lue comme un 1)."""
    want = re.sub(r"\D", "", ex.answer)
    got = re.sub(r"\D", "", r.text or "")
    if not want or not got or len(r.probs) != len(got):
        return False

    def fits(idx_got, w):              # chiffres lus aux positions idx_got contre les chiffres attendus w
        diff = [(i, c) for i, c in zip(idx_got, w) if got[i] != c]
        return len(diff) <= 2 and all(r.probs[i][int(c)] >= SIMILAR_P for i, c in diff)
    if len(got) == len(want):
        return fits(range(len(got)), want)
    if len(got) == len(want) + 1:
        return any(got[i] == "1" and fits([j for j in range(len(got)) if j != i], want) for i in range(len(got)))
    return False


FIT_OK_P = 0.30          # chiffre attendu accepté « sûr » : probabilité >= 0,30 ET >= 60 % de celle du meilleur choix
FIT_OK_RATIO = 0.6
FIT_UNSURE_P = 0.08      # sinon, plausible (jaune) à partir de 8 %
SKIP_ONE_COST = math.log(0.3)   # un « 1 » en trop (barre oblique lue comme un chiffre) : on l'écarte avec cette pénalité


def _skeleton(s: str) -> str:
    return re.sub(r"[^\-/.]", "", s or "")


def guided_fit(r, ex) -> tuple[str | None, list]:
    """Comme `expected_fit`, mais retourne aussi le découpage retenu : un groupe de traits par chiffre attendu
    (deux traits fusionnés comptent pour un seul chiffre). Lit les traits EN SACHANT la bonne réponse : cherche le meilleur découpage des traits en autant de chiffres que
    la réponse attendue (fusion de 2 traits voisins, ou écartement d'un « 1 » parasite) et regarde si chaque chiffre
    attendu est plausible pour le classifieur. Retourne "ok" (l'élève a très probablement écrit la bonne réponse),
    "unsure" (plausible, à vérifier) ou None (autre chose)."""
    want = re.sub(r"\D", "", ex.answer)
    G, P = list(r.glyphs), list(r.probs)
    if not want or len(G) != len(P) or len(G) < len(want):
        return None, []
    n, m = len(G), len(want)
    NEG = -1e9
    ext_cache: dict[tuple[int, int], list[float]] = {}

    def probs(i: int, k: int) -> list[float]:       # probabilités du groupe de traits i..i+k-1 (fusionnés)
        if k == 1:
            return P[i]
        if (i, k) not in ext_cache:
            strokes = [s for g in G[i:i + k] for s in g]
            ext_cache[(i, k)] = classifier.proba(rasterize(strokes))
        return ext_cache[(i, k)]

    # programmation dynamique : best[i][j] = meilleur log-score pour ranger les i premiers glyphes sur les j premiers chiffres
    best = [[(NEG, None)] * (m + 1) for _ in range(n + 1)]
    best[0][0] = (0.0, None)
    for i in range(n + 1):
        for j in range(m + 1):
            sc = best[i][j][0]
            if sc <= NEG / 2:
                continue
            if i < n and j < m:
                for k in (1, 2):
                    if i + k <= n:
                        pv = probs(i, k)
                        v = sc + math.log(max(pv[int(want[j])], 1e-6))
                        if v > best[i + k][j + 1][0]:
                            best[i + k][j + 1] = (v, (i, j, k, pv))
            if i < n and P[i][1] >= 0.5 and P[i][1] == max(P[i]):   # « 1 » parasite écarté
                v = sc + SKIP_ONE_COST
                if v > best[i + 1][j][0]:
                    best[i + 1][j] = (v, (i, j, 0, None))
    if best[n][m][0] <= NEG / 2:
        return None, []
    chosen, groups, skipped, i, j = [], [], 0, n, m   # chosen : (proba du chiffre attendu, meilleure proba du groupe)
    while (i, j) != (0, 0):
        pi, pj, k, pv = best[i][j][1]
        if k:
            chosen.append((pv[int(want[pj])], max(pv)))
            groups.append([s for g in G[pi:pi + k] for s in g])
        else:
            skipped += 1
        i, j = pi, pj
    groups.reverse()
    if min(a for a, _ in chosen) < FIT_UNSURE_P:
        return None, []
    ok = all(a >= FIT_OK_P and a >= FIT_OK_RATIO * b for a, b in chosen)
    # la mise en forme (barre de fraction, « - », « . ») doit aussi correspondre, sinon on ne confirme pas
    same_form = _skeleton(r.text) == _skeleton(ex.answer)
    return ("ok" if ok and same_form and not skipped else "unsure"), groups


def expected_fit(r, ex) -> str | None:
    """"ok" (l'élève a très probablement écrit la bonne réponse), "unsure" (plausible, à vérifier) ou None."""
    return guided_fit(r, ex)[0]


def guided_text(r, ex) -> str:
    """Lecture affichée : la bonne réponse quand les traits y correspondent très probablement (le « 4 » ouvert lu
    « 2 » puis « 1 » redevient un 4), sinon la lecture libre."""
    return ex.answer if not r.blank and expected_fit(r, ex) == "ok" else r.text

def assess(r, ex) -> str:
    """Verdict d'une lecture complète. Lecture libre d'abord (`verdict`) ; puis lecture guidée par la bonne réponse :
    si les traits sont très compatibles avec elle, on la confirme ; si elle est seulement plausible, ou si la lecture
    fausse lui ressemble, la décision reste « incertaine » (vérification manuelle) plutôt que « fausse »."""
    v = verdict(r.text, r.conf, r.blank, ex)
    if r.blank or v in ("correct", "tri"):
        return v
    fit = expected_fit(r, ex)
    if fit == "ok":
        return "correct"
    if fit == "unsure" or (v == "wrong" and similar_to_expected(r, ex)):
        return "unsure"
    return v


def read_states(attempt) -> dict:
    """Lecture OCR comparée à la bonne réponse, pour l'affichage en validation (aucune note n'est enregistrée) :
    {"read": {side: {no: texte}}, "state": {side: {no: "ok" | "unsure" | "bad"}}}."""
    strokes = json.loads(attempt["strokes"])
    if not strokes.get("_zones"):
        return {"read": {}, "state": {}}
    sheet = build_sheet(attempt["level"], attempt["sheet"], at=_created(attempt))
    only = json.loads(attempt["only"]) if attempt["only"] else None
    out = {"read": {}, "state": {}}
    for side, exs in (("a", sheet.a), ("b", sheet.b)):
        per = ink_by_exercise(strokes, side)
        for no, ex in enumerate(exs, 1):
            if only is not None and no not in (only.get(side) or []):
                continue
            r = recognize(per.get(str(no), []))
            out["read"].setdefault(side, {})[str(no)] = guided_text(r, ex)
            out["state"].setdefault(side, {})[str(no)] = {"correct": "ok", "wrong": "bad"}.get(assess(r, ex), "unsure")
    return out


def verdict(text: str, conf: float, blank: bool, ex) -> str:
    if blank:
        return "wrong"
    st = answer_status(text, ex.value, ex.reduced_required, ex.answer)
    if st != "wrong":
        if conf < CORRECT_CONF:
            return "unsure"
        return "correct" if st == "ok" else "tri"     # « tri » : bonne valeur, pas assez réduite (△)
    if parse_answer(text) is not None and conf >= WRONG_CONF:
        return "wrong"
    return "unsure"


def auto_grade(attempt) -> dict | None:
    """Retourne {"wrong": {side:[no]}, "tri": {...}, "unsure": {...}, "read": {side:{no:texte}}} ou None si pas de zones."""
    strokes = json.loads(attempt["strokes"])
    zones = strokes.get("_zones")
    if not zones:
        return None
    sheet = build_sheet(attempt["level"], attempt["sheet"], at=_created(attempt))
    only = json.loads(attempt["only"]) if attempt["only"] else None
    res = {"wrong": {}, "tri": {}, "unsure": {}, "read": {}}
    for side, exs in (("a", sheet.a), ("b", sheet.b)):
        zs = zones.get(side) or {}
        if not zs:
            continue
        per = ink_by_exercise(strokes, side)
        for no, ex in enumerate(exs, 1):
            if only is not None and no not in (only.get(side) or []):
                continue
            r = recognize(per.get(str(no), []))
            v = assess(r, ex)
            res["read"].setdefault(side, {})[str(no)] = r.text
            if v != "correct":
                res[{"wrong": "wrong", "tri": "tri"}.get(v, "unsure")].setdefault(side, []).append(no)
    return res


def _norm(t: str) -> str:
    return "".join(str(t).split()).replace(",", ".")


def confirmed_reads(attempt, wrong: dict, tri: dict | None = None) -> dict:
    """Après décision de l'admin : les exercices jugés justes que l'OCR a lus exactement comme la bonne réponse sont
    des lectures déjà confirmées ({side: {no: texte}}). Restent à contrôler : les faux et les justes mal lus."""
    strokes = json.loads(attempt["strokes"])
    if not strokes.get("_zones"):
        return {}
    sheet = build_sheet(attempt["level"], attempt["sheet"], at=_created(attempt))
    only = json.loads(attempt["only"]) if attempt["only"] else None
    out: dict = {}
    for side, exs in (("a", sheet.a), ("b", sheet.b)):
        per = ink_by_exercise(strokes, side)
        bad = set((wrong or {}).get(side) or []) | set((tri or {}).get(side) or [])
        for no, ex in enumerate(exs, 1):
            if no in bad or (only is not None and no not in (only.get(side) or [])):
                continue
            r = recognize(per.get(str(no), []))
            if not r.blank and _norm(r.text) == _norm(ex.answer):
                out.setdefault(side, {})[str(no)] = ex.answer
    return out


def merge_truth(prop: dict, new: dict) -> None:
    """Ajoute des lectures confirmées sans écraser celles que l'admin a saisies."""
    t = prop.setdefault("truth", {})
    for side, d in new.items():
        for no, txt in d.items():
            t.setdefault(side, {}).setdefault(no, txt)


def harvest(attempt, wrong: dict, truth: dict | None = None, only_truth: bool = False) -> int:
    """Après validation manuelle : les exercices jugés justes donnent des chiffres étiquetés (réponse attendue)
    qui servent à ré-entraîner le classifieur sur l'écriture réelle de l'élève."""
    from .classifier import USER_GLYPHS
    strokes = json.loads(attempt["strokes"])
    zones = strokes.get("_zones")
    if not zones:
        return 0
    tag = f'"attempt":{attempt["id"]}}}'
    removed = False
    if USER_GLYPHS.exists() and tag in USER_GLYPHS.read_text(encoding="utf-8"):
        if not truth:
            return 0                              # déjà appris (validation refaite)
        keep = [ln for ln in USER_GLYPHS.read_text(encoding="utf-8").splitlines() if tag not in ln]
        USER_GLYPHS.write_text("\n".join(keep) + ("\n" if keep else ""), encoding="utf-8")   # lectures corrigées : on réapprend
        removed = True
    sheet = build_sheet(attempt["level"], attempt["sheet"], at=_created(attempt))
    only = json.loads(attempt["only"]) if attempt["only"] else None
    truth = truth or {}
    lines = []
    for side, exs in (("a", sheet.a), ("b", sheet.b)):
        zs = zones.get(side) or {}
        if not zs:
            continue
        per = ink_by_exercise(strokes, side)
        for no, ex in enumerate(exs, 1):
            typed = (truth.get(side) or {}).get(str(no))       # lecture validée par l'admin : étiquette sûre
            if only_truth and typed is None:
                continue
            if typed is None and (no in (wrong.get(side) or []) or (only is not None and no not in (only.get(side) or []))):
                continue
            r = recognize(per.get(str(no), []))
            src = typed if typed is not None else ex.answer
            want = re.sub(r"\D", "", src)
            if r.blank or "." in src.replace(",", "."):
                continue
            glyphs = r.glyphs
            if len(glyphs) != len(want):       # trait coupé ou chiffre éclaté : on cherche le découpage compatible avec la réponse
                from types import SimpleNamespace
                state, glyphs = guided_fit(r, SimpleNamespace(answer=src))
                if state is None:
                    continue                   # on n'apprend que des segmentations cohérentes avec la réponse
            for label, g in zip(want, glyphs):
                lines.append(json.dumps({"label": int(label), "strokes": g, "attempt": attempt["id"]},
                                        separators=(",", ":")))
    if lines:
        USER_GLYPHS.parent.mkdir(parents=True, exist_ok=True)
        with USER_GLYPHS.open("a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    if lines or removed:
        from core import blobs
        blobs.push("glyphs")                                 # copie en base (PostgreSQL) : le disque de Cloud est éphémère
    return len(lines)
