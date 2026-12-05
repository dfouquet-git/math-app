"""Vérification d'une réponse manuscrite en sachant la réponse attendue (mots, formes verbales, phrases).

Principe : **vérifier plutôt que deviner**. La réponse attendue est connue et les fautes sont prévisibles (accent oublié,
-ons / -ont, é / er / ez, s final, consonne doublée…). On aligne les groupes de traits sur les lettres de la réponse attendue
(avec fusion de deux traits voisins ou écartement d'un trait parasite) et on calcule la vraisemblance. On la compare à celle
de variantes fautives de la réponse. Résultat :
  - « ok »      l'attendue l'emporte nettement et chaque lettre est plausible ;
  - « unsure »  plausible mais serré (à vérifier à la main) ;
  - « bad »     une variante fautive l'emporte, ou la lecture ne ressemble pas à l'attendue.
Aucune note n'est décidée ici : c'est une aide à la validation (couleur de l'encadré, texte lu).
"""
from __future__ import annotations

import math
import re
import unicodedata

from . import segment_text as st

FIT_OK_P = 0.20               # probabilité minimale de chaque lettre pour confirmer
FIT_UNSURE_P = 0.06           # en dessous : la lecture ne ressemble pas à l'attendue
WIN_MARGIN = math.log(3.0)    # l'attendue doit battre la meilleure variante fautive d'un facteur 3
SKIP_COST = math.log(0.08)    # trait parasite écarté
EXTRA_MARK = 0.12             # accent en trop sur une lettre
NO_MARK = 0.08                # accent attendu mais absent
OTHER_MARK = 0.2              # autre accent que celui attendu


def _norm(s: str) -> str:
    return unicodedata.normalize("NFC", s or "").replace("’", "'").replace("‘", "'")


def char_score(g: st.Group, ch: str) -> float:
    """Vraisemblance qu'un groupe de traits soit le caractère ch (casse ignorée)."""
    if ch == "'":
        return .9 if g.kind == "apos" else .03
    if ch == "-":
        return .9 if g.kind == "hyphen" else .03
    if g.kind != "letter":
        return .03
    c = ch.lower()
    base, acc = st.ACCENT_OF.get(c, (c, None))
    if base not in g.p_all:
        return .01
    types = g.mark_types
    dots = [t for t in types if t == "dot"]
    marks = [t for t in types if t != "dot"]
    if acc is None:
        if not types or (base in "ij" and types == ["dot"]):
            return max(g.p_all[base], 1e-4)
        return max(g.p_body[base], 1e-4) * EXTRA_MARK
    pb = g.p_body
    p = pb[base]
    if base == "i":
        p = max(p, pb["l"] * .8, g.p_all["i"])
    if acc in marks or (acc == "trema" and len(dots) >= 2):
        f = 1.0
    elif marks or (acc != "trema" and dots):
        f = OTHER_MARK
    elif acc == "trema" and dots:
        f = .15
    else:
        f = NO_MARK
    return max(p, 1e-4) * f


def _merge(a: st.Group, b: st.Group) -> st.Group:
    body = a.body + b.body
    marks = a.marks + b.marks
    g = st.Group("letter", a.strokes + b.strokes, body, marks, min(a.x0, b.x0), max(a.x1, b.x1), min(a.y0, b.y0), max(a.y1, b.y1))
    g.p_all, g.p52 = st._classify(g.strokes)
    g.p_body = st._classify(g.body)[0] if marks else g.p_all
    return g


class _Aligner:
    """Aligne les groupes d'une lecture sur des chaînes attendues, avec un cache des scores."""

    def __init__(self, read: st.TextRead):
        self.groups = list(read.groups)
        self.H = read.H
        self.spaces = set(read.spaces)
        self.merged: dict[int, st.Group] = {}
        self.cache: dict[tuple, float] = {}

    def merged_at(self, i: int) -> st.Group:
        if i not in self.merged:
            self.merged[i] = _merge(self.groups[i], self.groups[i + 1])
        return self.merged[i]

    def score(self, key, g: st.Group, ch: str) -> float:
        k = (key, ch)
        if k not in self.cache:
            self.cache[k] = char_score(g, ch)
        return self.cache[k]

    def fit(self, want: str) -> tuple[float, list[float], bool, dict]:
        """(log-vraisemblance, probabilité de chaque lettre attendue, espaces conformes, alignement {indice de la lettre
        attendue: (premier groupe, nombre de groupes)}) du meilleur alignement."""
        chars = [c for c in _norm(want) if c != " "]
        n, m = len(self.groups), len(chars)
        if m == 0 or n == 0:
            return -1e9, [], False, {}
        NEG = -1e9
        best = [[(NEG, None)] * (m + 1) for _ in range(n + 1)]
        best[0][0] = (0.0, None)
        for i in range(n + 1):
            for j in range(m + 1):
                sc = best[i][j][0]
                if sc <= NEG / 2:
                    continue
                if i < n and j < m:
                    p = self.score(("g", i), self.groups[i], chars[j])
                    v = sc + math.log(p)
                    if v > best[i + 1][j + 1][0]:
                        best[i + 1][j + 1] = (v, (i, j, 1, p))
                    if i + 1 < n and self.groups[i].kind == "letter" and self.groups[i + 1].kind == "letter" \
                            and self.groups[i + 1].x0 - self.groups[i].x1 < .35 * self.H:
                        p2 = self.score(("m", i), self.merged_at(i), chars[j])
                        v2 = sc + math.log(p2) + math.log(.7)            # fusion : légère pénalité
                        if v2 > best[i + 2][j + 1][0]:
                            best[i + 2][j + 1] = (v2, (i, j, 2, p2))
                if i < n:
                    v = sc + SKIP_COST                                    # trait parasite
                    if v > best[i + 1][j][0]:
                        best[i + 1][j] = (v, (i, j, 0, 0.0))
        total, back = best[n][m]
        if total <= NEG / 2:
            return NEG, [], False, {}
        ps, ends, assign, i, j = [], {}, {}, n, m                                    # ends : lettre attendue -> index du groupe suivant
        while (i, j) != (0, 0):
            pi, pj, k, p = best[i][j][1]
            if k:
                ps.append(p)
                ends[pj] = i
                assign[pj] = (pi, k)
            i, j = pi, pj
        ps.reverse()
        # espaces : une espace attendue après la lettre j doit correspondre à une espace lue avant le groupe suivant
        want_sp, pos = set(), 0
        for c in _norm(want):
            if c == " ":
                want_sp.add(pos)
            else:
                pos += 1
        got_sp = {self._letter_index(ends, g) for g in self.spaces}
        got_sp.discard(None)
        spaces_ok = want_sp == {j for j in got_sp if 0 < j < m}
        return total + (0.0 if spaces_ok else math.log(.35)), ps, spaces_ok, assign

    @staticmethod
    def _letter_index(ends: dict, group_index: int):
        """Nombre de lettres attendues alignées avant le groupe d'indice group_index."""
        k = 0
        for j in sorted(ends):
            if ends[j] <= group_index:
                k = j + 1
        return k


# ---------------------------------------------------------------------------------------------------------------
# Variantes fautives
# ---------------------------------------------------------------------------------------------------------------
_ACCENT_FORMS = {"e": "eéèêë", "a": "aàâ", "u": "uùû", "o": "oô", "i": "iîï", "c": "cç"}
_SUFFIX = [("é", "ez"), ("ez", "é"), ("ons", "ont"), ("ont", "ons"), ("ez", "er"), ("er", "ez"), ("é", "er"), ("er", "é"), ("é", "ée"), ("ée", "é"),
           ("é", "és"), ("és", "é"), ("ais", "ait"), ("ait", "ais"), ("ais", "ai"), ("ai", "ais"), ("e", "es"), ("es", "e"),
           ("e", "ent"), ("ent", "e"), ("s", ""), ("", "s"), ("t", ""), ("", "t"), ("x", "s"), ("", "e"), ("e", ""),
           ("ions", "iont"), ("ait", "aient"), ("aient", "ait"), ("a", "as"), ("as", "a"), ("it", "is"), ("is", "it"),
           ("", "nt"), ("nt", "")]


def fault_variants(want: str) -> list[str]:
    """Fautes courantes à partir de la réponse attendue (accents, terminaisons, consonnes doublées)."""
    w = _norm(want)
    out: list[str] = []

    def add(v: str):
        if v and v != w and v not in out:
            out.append(v)
    for dbl in ("ll", "tt", "rr", "nn", "ss"):                  # consonnes doublées
        if dbl in w:
            add(w.replace(dbl, dbl[0], 1))
    for i, c in enumerate(w):                                   # accents
        base = st.ACCENT_OF.get(c, (c, None))[0]
        for alt in _ACCENT_FORMS.get(base, ""):
            if alt != c:
                add(w[:i] + alt + w[i + 1:])
    words = w.split(" ")
    last = words[-1]
    for a, b in _SUFFIX:                                        # terminaisons du dernier mot
        if a == "" and b:
            add(" ".join(words[:-1] + [last + b]))
        elif last.endswith(a):
            add(" ".join(words[:-1] + [last[:len(last) - len(a)] + b]))
    for c in "lrtns":
        i = w.find(c)
        while i != -1 and len(out) < 80:
            if w[i:i + 2] != c * 2 and w[i - 1:i] != c:
                add(w[:i + 1] + c + w[i + 1:])
            i = w.find(c, i + 1)
    return out[:90]


# ---------------------------------------------------------------------------------------------------------------
# Verdict
# ---------------------------------------------------------------------------------------------------------------
def assess_text(strokes: list, accepted: list[str]) -> dict:
    """Lit les traits d'un encadré et les compare aux formes acceptées. Retourne
    {"read": lecture libre, "state": ok|unsure|bad|blank, "guided": texte (attendu si ok, sinon lecture), "ps": …}."""
    r = st.segment(strokes)
    if r.blank:
        return {"read": "", "state": "blank", "guided": "", "ps": []}
    al = _Aligner(r)
    best = None
    for want in accepted:
        total, ps, sp, assign = al.fit(want)
        if best is None or total > best[0]:
            best = (total, ps, want, sp, assign)
    total, ps, want, sp, assign = best
    # meilleure variante fautive de la forme attendue retenue (les formes acceptées ne sont pas des fautes)
    var_best = -1e9
    for acc in accepted:
        for v in fault_variants(acc):
            if v in accepted:
                continue
            var_best = max(var_best, al.fit(v)[0])
    gap = total - var_best
    if ps and min(ps) >= FIT_OK_P and sp and gap >= WIN_MARGIN:
        state = "ok"
    elif var_best > -1e8 and gap <= -WIN_MARGIN:
        state = "bad"                       # une variante fautive est nettement plus vraisemblable : autre graphie écrite
    else:
        state = "unsure"                    # pas assez de preuves : à vérifier (la lecture de lettres est encore peu sûre)
    return {"read": r.text, "state": state, "guided": want if state == "ok" else r.text, "ps": ps, "want": want,
            "assign": assign, "groups": r.groups,
            "margin": round(total - var_best, 2) if var_best > -1e8 else None}


# ---------------------------------------------------------------------------------------------------------------
# Feuilles de français : lecture d'une tentative, confirmation, apprentissage
# ---------------------------------------------------------------------------------------------------------------
import json  # noqa: E402
from pathlib import Path  # noqa: E402

from . import letters  # noqa: E402

EVAL_FILE = Path(__file__).resolve().parents[1] / "data" / "letters_eval.json"


def trusted() -> bool:
    """Le rouge (« lecture différente de la bonne réponse ») n'est montré que si la mesure sur les réponses validées à la main
    (python -m ocr.evaluate_text) a montré que l'OCR de lettres est assez fiable ; sinon c'est du jaune."""
    try:
        d = json.loads(EVAL_FILE.read_text(encoding="utf-8"))
        return bool(d.get("trusted"))
    except Exception:  # noqa: BLE001
        return False


def _sheet_and_ink(attempt):
    import subjects
    from .grading import ink_by_exercise
    strokes = json.loads(attempt["strokes"])
    if not strokes.get("_zones"):
        return None, None, None
    sheet = subjects.sheet_for(attempt)
    only = json.loads(attempt["only"]) if attempt["only"] else None
    return sheet, strokes, only


def read_states_text(attempt) -> dict:
    """Lecture des réponses manuscrites d'une feuille de français comparée aux bonnes réponses, pour l'affichage en validation :
    {"read": {side: {no: texte}}, "state": {side: {no: "ok" | "unsure" | "bad"}}}. Aucune note n'est enregistrée."""
    from .grading import ink_by_exercise
    sheet, strokes, only = _sheet_and_ink(attempt)
    out = {"read": {}, "state": {}}
    if sheet is None:
        return out
    red = trusted()
    for side, exs in (("a", sheet.a), ("b", sheet.b)):
        per = ink_by_exercise(strokes, side)
        for no, ex in enumerate(exs, 1):
            if only is not None and no not in (only.get(side) or []):
                continue
            if ex.kind == "dictee":                      # phrases entières : correction manuscrite de l'admin (crayon rouge)
                continue
            a = assess_text(per.get(str(no), []), ex.accepted)
            state = "bad" if a["state"] == "blank" else a["state"]
            if state == "bad" and not red and a["state"] != "blank":
                state = "unsure"
            out["read"].setdefault(side, {})[str(no)] = a["guided"]
            out["state"].setdefault(side, {})[str(no)] = state
    return out


def best_form(ink: list, accepted: list[str]) -> str:
    """Parmi les formes acceptées, celle qui colle le mieux aux traits (accord au féminin ou au pluriel, par exemple)."""
    if len(accepted) == 1:
        return accepted[0]
    r = st.segment(ink)
    if r.blank:
        return accepted[0]
    al = _Aligner(r)
    return max(accepted, key=lambda w: al.fit(w)[0])


def confirmed_reads_text(attempt, wrong: dict, tri: dict | None = None) -> dict:
    """Lectures validées d'une feuille de français : tout exercice écrit que l'admin n'a pas marqué faux (× ou △) est juste,
    donc ce qui est écrit EST la bonne réponse. Ces lectures remplissent le Contrôle OCR (lecture réelle déjà validée) et
    servent à entraîner l'OCR. Retourne {side: {no: texte}}. Les exercices sans écriture sont ignorés."""
    from .grading import ink_by_exercise
    sheet, strokes, only = _sheet_and_ink(attempt)
    out: dict = {}
    if sheet is None:
        return out
    for side, exs in (("a", sheet.a), ("b", sheet.b)):
        per = ink_by_exercise(strokes, side)
        bad = set((wrong or {}).get(side) or []) | set((tri or {}).get(side) or [])
        for no, ex in enumerate(exs, 1):
            if no in bad or (only is not None and no not in (only.get(side) or [])):
                continue
            ink = per.get(str(no), [])
            if not any(ink) or ex.kind == "dictee":
                continue
            out.setdefault(side, {})[str(no)] = best_form(ink, ex.accepted)
    return out


def harvest_text(attempt, truth: dict) -> int:
    """Après validation à la main : les lettres des réponses validées (texte réel = `truth`) servent à ré-entraîner le
    classifieur de lettres sur l'écriture de l'élève (data/letters.jsonl). Retourne le nombre de lettres enregistrées."""
    from .grading import ink_by_exercise
    sheet, strokes, only = _sheet_and_ink(attempt)
    if sheet is None or not truth:
        return 0
    tag = f'"attempt":{attempt["id"]}}}'
    path = letters.USER_LETTERS
    keep = []
    if path.exists():
        keep = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip() and tag not in ln]
    new = []
    for side in ("a", "b"):
        per = ink_by_exercise(strokes, side)
        for no, typed in (truth.get(side) or {}).items():
            typed = _norm(typed)
            chars = [c for c in typed if c != " "]
            if not chars or not per.get(no):
                continue
            r = st.segment(per[no])
            if r.blank:
                continue
            if len(r.groups) == len(chars):                      # un groupe par caractère : l'ordre suffit
                pairs = list(zip(chars, r.groups))
            else:                                                # sinon alignement, seulement s'il est plausible
                a = assess_text(per[no], [typed])
                if not a["ps"] or min(a["ps"]) < .1 or any(k != 1 for _, k in a["assign"].values()):
                    continue
                pairs = [(chars[j], r.groups[i]) for j, (i, k) in sorted(a["assign"].items())]
            for ch, g in pairs:
                base = st.ACCENT_OF.get(ch.lower(), (ch.lower(), None))[0]
                label = base.upper() if ch.isupper() else base
                if g.kind != "letter" or label not in letters.ALPHABET:
                    continue
                use = g.strokes if (st.ACCENT_OF.get(ch.lower(), (0, None))[1] is None) else g.body
                new.append(json.dumps({"label": label, "strokes": [[(p[0], p[1]) for p in s] for s in use],
                                       "attempt": attempt["id"]}, separators=(",", ":")))
    if new or keep != []:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(keep + new) + ("\n" if keep + new else ""), encoding="utf-8")
        from core import blobs
        blobs.push("letters")                                # copie en base (PostgreSQL) : le disque de Cloud est éphémère
    return len(new)


def harvest_calli(attempt, wrong: dict) -> int:
    """Calligraphie : chaque case non vide d'une ligne validée juste donne une lettre étiquetée (la lettre demandée).
    Les cases de l'encadré (2 rangées de 10, voir subjects/french/calligraphy.py) séparent les lettres sans OCR.
    Retourne le nombre de lettres enregistrées dans data/letters.jsonl."""
    from subjects.french import calligraphy as cal
    from .grading import ink_by_exercise
    sheet, strokes, only = _sheet_and_ink(attempt)
    boxes = strokes.get("_boxes") or {} if strokes else {}
    if sheet is None or not boxes:
        return 0
    tag = f'"attempt":{attempt["id"]}}}'
    path = letters.USER_LETTERS
    keep = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip() and tag not in ln] if path.exists() else []
    new = []
    for side, exs in (("a", sheet.a), ("b", sheet.b)):
        per = ink_by_exercise(strokes, side)
        for no, ex in enumerate(exs, 1):
            if no in (wrong.get(side) or []) or (only is not None and no not in (only.get(side) or [])):
                continue
            box = (boxes.get(side) or {}).get(str(no))
            label = ex.answer[:1]
            if not box or label not in letters.ALPHABET:
                continue
            x, y, w, h = box
            cells: dict[int, list] = {}
            for s in per.get(str(no), []):
                cx = sum(p[0] for p in s) / len(s)
                cy = sum(p[1] for p in s) / len(s)
                col = min(cal.COLS - 1, max(0, int((cx - x) / w * cal.COLS)))
                row = min(cal.ROWS - 1, max(0, int((cy - y) / h * cal.ROWS)))
                if col < cal.EXAMPLE_COLS:                         # colonne du modèle gris : pas une lettre de l'élève
                    continue
                cells.setdefault(row * cal.COLS + col, []).append(s)
            for sts in cells.values():
                if len(sts) > 5 or sum(len(s) for s in sts) < 3:     # gribouillage ou simple point : pas une lettre
                    continue
                new.append(json.dumps({"label": label, "strokes": [[(p[0], p[1]) for p in s] for s in sts],
                                       "attempt": attempt["id"]}, separators=(",", ":")))
    if new or len(keep) != (len(path.read_text(encoding="utf-8").splitlines()) if path.exists() else 0):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(keep + new) + ("\n" if keep + new else ""), encoding="utf-8")
        from core import blobs
        blobs.push("letters")
    return len(new)
