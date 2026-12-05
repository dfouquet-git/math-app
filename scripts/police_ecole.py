"""Fabrique assets/fonts/MonkuEcole-Bold.woff : sous-ensemble (lettres latines, accents du français, chiffres,
ponctuation) de la police Andika Bold de SIL International, sous licence SIL Open Font License 1.1.

« Andika » est un nom réservé par la licence : une version modifiée (ici, réduite) doit porter un autre nom,
d'où « monKu École ». Licence : assets/fonts/OFL.txt.

    python scripts/police_ecole.py CHEMIN/Andika-Bold.ttf     (nécessite : pip install fonttools)
Source : https://github.com/google/fonts/tree/main/ofl/andika
"""
import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "fonts" / "MonkuEcole-Bold.woff"
FAMILY = "monKu Ecole"
TEXT = ("".join(chr(c) for c in range(0x20, 0x7F))
        + "àâäæçéèêëîïôöùûüÿœÀÂÄÆÇÉÈÊËÎÏÔÖÙÛÜŸŒ«»’‘“”–—…·×")


def main(src: str) -> None:
    opts = subset.Options()
    opts.flavor = "woff"
    opts.layout_features = ["kern", "liga"]
    opts.name_IDs = [0, 1, 2, 3, 4, 5, 6, 13, 14]       # garder copyright et licence
    font = TTFont(src)
    sub = subset.Subsetter(opts)
    sub.populate(text=TEXT)
    sub.subset(font)
    names = font["name"]
    for rec in list(names.names):
        if rec.nameID in (1, 3, 4, 6, 16):
            val = {1: FAMILY, 3: FAMILY + " Bold", 4: FAMILY + " Bold", 6: "MonkuEcole-Bold", 16: FAMILY}[rec.nameID]
            names.setName(val, rec.nameID, rec.platformID, rec.platEncID, rec.langID)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    subset.save_font(font, str(OUT), opts)
    print(f"{OUT} : {OUT.stat().st_size} octets")


if __name__ == "__main__":
    main(sys.argv[1])
