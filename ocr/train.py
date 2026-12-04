"""Entraîne (ou ré-entraîne) le classifieur de chiffres.

    python -m ocr.train            # MNIST + chiffres de l'élève validés (data/glyphs.jsonl)

Si data/screens/real_digits.npz existe (python -m ocr.screens extract && python -m ocr.screens label, voir
ocr/screen_labels.py), les chiffres manuscrits des captures d'écran sont ajoutés ; la précision sur ceux qui sont
réservés à la mesure est affichée.

MNIST est téléchargé une fois dans data/cache/mnist.npz. Relancer après quelques semaines d'utilisation :
les chiffres des exercices validés justes s'ajoutent (poids x20) et le modèle s'adapte à l'écriture de l'élève.
"""
from __future__ import annotations

from . import classifier


def fetch_mnist() -> None:
    import numpy as np
    from sklearn.datasets import fetch_openml
    X, y = fetch_openml("mnist_784", version=1, return_X_y=True, as_frame=False,
                        data_home=str(classifier.MNIST.parent), parser="liac-arff")
    np.savez_compressed(classifier.MNIST, X=X.astype("uint8"), y=y.astype("uint8"))


if __name__ == "__main__":
    if not classifier.MNIST.exists():
        print("Téléchargement de MNIST…")
        fetch_mnist()
    Xu, _ = classifier.load_user_glyphs()
    print(f"{len(Xu)} chiffres de l'élève ajoutés")
    print(f"Précision MNIST (test) : {classifier.train():.3f}")
    acc, n = classifier.real_accuracy()
    if n:
        print(f"Précision sur {n} chiffres manuscrits réservés (captures) : {acc:.3f}")
