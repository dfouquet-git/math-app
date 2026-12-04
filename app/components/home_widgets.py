"""Éléments visuels de l'accueil : anneau de progression (200 feuilles) et flammes de série à la Duolingo."""
from __future__ import annotations

import math

import streamlit.components.v1 as components

FLAME_OUT = "M50 2 C58 25 88 42 88 82 C88 108 70 126 50 126 C30 126 12 108 12 82 C12 62 24 52 30 38 C34 50 40 56 44 54 C42 36 44 18 50 2 Z"
FLAME_IN = "M50 62 C56 76 70 84 70 100 C70 113 61 122 50 122 C39 122 30 113 30 100 C30 84 44 76 50 62 Z"

CSS = """<style>
html,body{margin:0;background:transparent;font-family:'Segoe UI',Arial,sans-serif;overflow:hidden}
.wrap{display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100vh}
</style>"""


def ring_html(level: str, done: int, total: int = 200) -> str:
    r, c = 108, 2 * math.pi * 108
    frac = max(0.0, min(1.0, done / total))
    off = c * (1 - frac)
    ang = -math.pi / 2 + 2 * math.pi * frac
    dx, dy = 130 + r * math.cos(ang), 130 + r * math.sin(ang)
    return f"""{CSS}<style>
.ring{{position:relative;width:260px;height:260px}}
.ring svg{{position:absolute;inset:0}}
.mid{{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;color:#0a9ad3}}
.mid .l{{font-size:64px;line-height:.9}}.mid .n{{font-size:74px;line-height:1}}
.cap{{margin-top:2px;color:#1f2d3a;font-size:17px;text-align:center}}
.arc{{stroke-dasharray:{c:.1f};stroke-dashoffset:{c:.1f};animation:fill 1.4s ease-out forwards}}
@keyframes fill{{to{{stroke-dashoffset:{off:.1f}}}}}
.dot{{opacity:0;animation:show .3s 1.3s forwards}}@keyframes show{{to{{opacity:1}}}}
</style>
<div class="wrap"><div class="ring">
<svg width="260" height="260" viewBox="0 0 260 260">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0aa0dc"/><stop offset="1" stop-color="#46c3e6"/></linearGradient>
<filter id="glow"><feGaussianBlur stdDeviation="7"/></filter></defs>
<circle cx="130" cy="130" r="118" fill="#fff" stroke="#e1f3fb" stroke-width="3"/>
<circle cx="130" cy="130" r="{r}" fill="none" stroke="#d9eef8" stroke-width="16" filter="url(#glow)" opacity=".6"/>
<circle cx="130" cy="130" r="{r}" fill="none" stroke="#e8f4fa" stroke-width="14"/>
<circle class="arc" cx="130" cy="130" r="{r}" fill="none" stroke="url(#g)" stroke-width="14" stroke-linecap="round" transform="rotate(-90 130 130)"/>
<circle class="dot" cx="{dx:.1f}" cy="{dy:.1f}" r="8" fill="#0a3d6b"/></svg>
<div class="mid"><div class="l">{level}</div><div class="n">{done}</div></div></div>
<div class="cap"><b>{done}</b> feuille{'s' if done > 1 else ''} complétée{'s' if done > 1 else ''} sur {total}</div></div>"""


def tier(days: int) -> tuple[int, float]:
    """(nombre de flammes, échelle) selon la série : une petite flamme, puis plus grande, puis plusieurs."""
    flames = 1 if days < 7 else 3 if days < 30 else 5
    scale = 0.55 + min(days, 60) / 60 * 0.7           # 0,55 (1 jour) -> 1,25 (60 jours et plus)
    return flames, scale


def flame_html(days: int, studied_today: bool) -> str:
    n, sc = tier(days)
    on = days > 0
    out_c, in_c = ("#ff9600", "#ffc800") if on and studied_today else ("#ffb454", "#ffe08a") if on else ("#c9d1d6", "#e4e9ec")
    w = int(110 * sc)
    h = int(w * 1.3)

    def svg(width: int, delay: float, extra: str = "") -> str:
        return (f'<svg class="f" style="width:{width}px;height:{int(width * 1.3)}px;animation-delay:{delay}s;{extra}" '
                f'viewBox="0 0 100 130"><path d="{FLAME_OUT}" fill="{out_c}"/><path d="{FLAME_IN}" fill="{in_c}"/>'
                f'<path d="M50 84 C55 94 62 98 62 108 C62 116 56 121 50 121 C44 121 38 116 38 108 C38 98 45 94 50 84 Z" fill="#fff6c9" opacity=".85"/></svg>')

    def at(width: int, off: float, rot: int, delay: float) -> str:       # flamme posée à `off` px du centre
        return svg(width, delay, f"position:absolute;left:calc(50% + {off:.0f}px - {width / 2:.0f}px);bottom:0;"
                                 f"--r:{rot}deg;rotate:{rot}deg")

    flames = ""
    if on and n >= 5:
        flames += at(int(w * .42), -w * 1.12, -14, .3) + at(int(w * .42), w * 1.12, 14, .35)
    if on and n >= 3:
        flames += at(int(w * .62), -w * .68, -9, .15) + at(int(w * .62), w * .68, 9, .2)
    flames += svg(int(w * (1 if on else 1.1)), 0, "position:relative")
    if days == 0:
        msg = "Étudie aujourd'hui pour allumer ta flamme !"
        big = "0"
    elif studied_today:
        msg = "Série en cours : bravo, à demain !"
        big = str(days)
    else:
        msg = "Étudie aujourd'hui pour garder ta série !"
        big = str(days)
    glow = f"filter:drop-shadow(0 0 {int(8 + sc * 14)}px rgba(255,150,0,.55));" if on and studied_today else ""
    label = "jour d'affilée" if days == 1 else "jours d'affilée"
    return f"""{CSS}<style>
.fl{{position:relative;display:flex;align-items:flex-end;justify-content:center;height:{h + 8}px;width:{int(w * 3.2)}px;max-width:100%;{glow}}}
.f{{transform-origin:50% 100%;animation:grow .9s cubic-bezier(.2,1.4,.4,1) both,flick 1.6s ease-in-out .9s infinite}}
@keyframes grow{{from{{transform:scale(.1) translateY(30px);opacity:0}}to{{transform:scale(1);opacity:1}}}}
@keyframes flick{{0%,100%{{transform:scale(1,1) rotate(0)}}25%{{transform:scale(.96,1.05) rotate(-2deg)}}50%{{transform:scale(1.03,.97) rotate(1.5deg)}}75%{{transform:scale(.98,1.04) rotate(-1deg)}}}}
.num{{font-size:56px;font-weight:800;color:{out_c if on else '#9aa5ad'};line-height:1;margin-top:6px}}
.lab{{font-size:20px;font-weight:700;color:{out_c if on else '#9aa5ad'}}}
.msg{{font-size:15px;color:#1f2d3a;margin-top:4px;text-align:center}}
</style>
<div class="wrap"><div class="fl">{flames}</div><div class="num">{big}</div><div class="lab">{label}</div><div class="msg">{msg}</div></div>"""


def show_ring(level: str, done: int, total: int = 200) -> None:
    components.html(ring_html(level, done, total), height=330)


def show_flame(days: int, studied_today: bool) -> None:
    components.html(flame_html(days, studied_today), height=330)


# Phrases d'encouragement de l'accueil : une par jour (la même toute la journée), qui change d'un jour à l'autre.
ENCOURAGEMENTS = [
    "Chaque feuille te rend un peu plus fort. Allons-y !",
    "Petit à petit, l'oiseau fait son nid.",
    "Aujourd'hui est un bon jour pour apprendre quelque chose de nouveau.",
    "Tu as déjà fait du chemin : continue sur ta lancée !",
    "Un pas à la fois, et tu arrives loin.",
    "Les erreurs sont des marches : elles te font monter.",
    "Ton cerveau adore les défis. Donne-lui-en un !",
    "Dix minutes aujourd'hui, c'est un grand pas demain.",
    "La régularité, c'est ton super-pouvoir.",
    "Tu es plus capable que tu ne le penses.",
    "Prends ton crayon : la feuille t'attend !",
    "Bravo d'être revenu : c'est déjà une victoire.",
    "Même les champions s'entraînent tous les jours.",
    "Respire, concentre-toi, et fais de ton mieux.",
    "Tu progresses, même les jours où ça semble difficile.",
    "Chaque bonne réponse est une petite fête.",
    "Ce qui était difficile hier devient facile aujourd'hui.",
    "Garde ta flamme allumée : tu fais du beau travail !",
    "Essayer, se tromper, recommencer : c'est comme ça qu'on apprend.",
    "Aujourd'hui, bats ton record de concentration !",
    "Tu construis quelque chose de grand, feuille après feuille.",
    "Prends ton temps : bien faire vaut mieux que vite faire.",
    "Un petit effort chaque jour, de grands résultats avec le temps.",
    "Tu as du courage. Montre-le à cette feuille !",
    "Fais confiance à ce que tu sais déjà.",
    "La curiosité est le début de toute réussite.",
    "Sois fier de chaque effort, grand ou petit.",
    "Quand tu persévères, tu gagnes toujours quelque chose.",
    "Un défi de plus aujourd'hui, une fierté de plus ce soir.",
    "Tu n'as pas besoin d'être parfait : seulement de continuer.",
    "Bonne séance ! Tu vas surprendre tout le monde, et toi aussi.",
    "Les grands savants ont commencé par des petits exercices.",
    "Ton travail d'aujourd'hui prépare tes succès de demain.",
    "Souris : tu es en train de devenir meilleur !",
    "Ce matin, ce soir ou cet après-midi, c'est toujours le bon moment pour progresser.",
]


def encouragement(today=None) -> str:
    """Phrase d'encouragement du jour : change chaque jour, même phrase toute la journée."""
    from datetime import date
    d = today or date.today()
    return ENCOURAGEMENTS[d.toordinal() % len(ENCOURAGEMENTS)]
