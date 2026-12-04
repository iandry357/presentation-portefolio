"""OCR local RapidOCR (ONNX Runtime, CPU) : image -> lignes (texte, boîte, score, mots positionnés par la
reconnaissance). Configuration K0 dans ml/config.py."""
from dataclasses import dataclass
from pathlib import Path

from ml.config import (OCR_BOITES_MOTS, OCR_COTE_MAX, OCR_DET_PARAMS, OCR_DET_TAILLE, OCR_DET_VERSION, OCR_LANGUE,
                       OCR_MODELES_DIR, OCR_REC_TAILLE, OCR_REC_VERSION, OCR_SCORE_MIN)


@dataclass
class Ligne:
    texte: str
    boite: list[float]          # [x0, y0, x1, y1] en pixels de l'image d'origine
    score: float
    mots: tuple | None = None   # ((texte, [x0, y0, x1, y1]), ...) fournis par RapidOCR (return_word_box), sinon None


def _boite(poly) -> list[float]:
    xs, ys = [float(p[0]) for p in poly], [float(p[1]) for p in poly]
    return [min(xs), min(ys), max(xs), max(ys)]


class MoteurOCR:
    def __init__(self):
        from rapidocr import EngineType, LangDet, LangRec, ModelType, OCRVersion, RapidOCR
        onnx = EngineType("onnxruntime")
        OCR_MODELES_DIR.mkdir(parents=True, exist_ok=True)
        params = {
            "Global.use_cls": False,
            "Global.log_level": "warning",
            "Global.max_side_len": OCR_COTE_MAX,
            "Global.model_root_dir": str(OCR_MODELES_DIR),
            "Det.engine_type": onnx,
            "Det.lang_type": LangDet(OCR_LANGUE),
            "Det.model_type": ModelType(OCR_DET_TAILLE),
            "Det.ocr_version": OCRVersion(OCR_DET_VERSION),
            "Rec.engine_type": onnx,
            "Rec.lang_type": LangRec(OCR_LANGUE),
            "Rec.model_type": ModelType(OCR_REC_TAILLE),
            "Rec.ocr_version": OCRVersion(OCR_REC_VERSION),
            **{f"Det.{cle}": valeur for cle, valeur in OCR_DET_PARAMS.items()},
        }
        self._moteur = RapidOCR(params=params)

    def lire(self, image) -> list[Ligne]:
        """image : chemin (str ou Path), ou tableau / image PIL acceptés par RapidOCR."""
        avec_mots = OCR_BOITES_MOTS == "rapidocr"
        r = self._moteur(str(image) if isinstance(image, (str, Path)) else image, return_word_box=avec_mots)
        if getattr(r, "boxes", None) is None or getattr(r, "txts", None) is None:
            return []
        scores = getattr(r, "scores", None)
        if scores is None:
            scores = [1.0] * len(r.txts)
        mots_lignes = getattr(r, "word_results", None) if avec_mots else None
        lignes = []
        for i, (texte, poly, score) in enumerate(zip(r.txts, r.boxes, scores)):
            texte = texte.strip()
            if not texte or score < OCR_SCORE_MIN:
                continue
            mots = None
            if mots_lignes is not None and i < len(mots_lignes) and mots_lignes[i]:
                mots = tuple((str(t).strip(), _boite(p)) for t, _s, p in mots_lignes[i])
            lignes.append(Ligne(texte, _boite(poly), round(float(score), 4), mots))
        return lignes
