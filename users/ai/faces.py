"""Module 1 - User management · Sprint 3 · story 1.8  ·  Owner: Alaaeddine Guouider

Is the person on the selfie the person on the ID document?

1. YuNet (a small neural network) finds the face and its eyes, nose and mouth.
2. The face is straightened and cropped to 112 x 112 pixels.
3. SFace (a face-recognition network) turns it into 128 numbers.
4. The two lists are compared (cosine similarity): 1 = same face, around 0 = strangers.

Both networks are pre-trained and come from the OpenCV Zoo (see models/README.md).
The result only advises the administrator, who always takes the decision. The 128
numbers are never stored: only the result and the score are.
"""
import logging
import threading
from pathlib import Path

from django.db import models

logger = logging.getLogger(__name__)

MODELS = Path(__file__).resolve().parent / "models"

# Limits on the similarity, measured on the public LFW test set (figures in models/README.md).
MATCH_FROM = 0.40       # from here: the same person
NO_MATCH_BELOW = 0.25   # under this: two different people; in between, the machine is not sure
SAME_PHOTO_FROM = 0.95  # two real photos of one person stay under 0.91: here one photo was sent twice

MAX_SIDE = 1280         # bigger photos are reduced first: same result, much faster
MIN_CONFIDENCE = 0.7    # YuNet's own confidence that it found a face


class FaceResult(models.TextChoices):
    MATCH = "MATCH", "Faces match"
    UNSURE = "UNSURE", "Not sure"
    NO_MATCH = "NO_MATCH", "Faces do not match"
    SAME_PHOTO = "SAME_PHOTO", "Same photo sent twice"
    NO_FACE_ID = "NO_FACE_ID", "No face found on the ID document"
    NO_FACE_SELFIE = "NO_FACE_SELFIE", "No face found on the selfie"
    ERROR = "ERROR", "The check could not run"


_lock = threading.Lock()     # the OpenCV objects keep a state: one comparison at a time
_networks = None


def _load():
    """Load the two networks once, at the first comparison."""
    global _networks
    if _networks is None:
        import cv2
        import numpy as np

        cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
        # Read by Python: OpenCV cannot open a path with accents on Windows.
        detector, recognizer = (np.fromfile(MODELS / name, dtype=np.uint8)
                                for name in ("yunet.onnx", "sface_int8.onnx"))
        no_config = np.empty(0, dtype=np.uint8)
        _networks = (
            cv2.FaceDetectorYN.create("onnx", detector, no_config, (320, 320), MIN_CONFIDENCE),
            cv2.FaceRecognizerSF.create("onnx", recognizer, no_config),
        )
    return _networks


def _read(file):
    """An uploaded image as an OpenCV array, turned the way the phone was held."""
    import numpy as np
    from PIL import Image, ImageOps

    with file.open("rb") as handle, Image.open(handle) as photo:
        photo = ImageOps.exif_transpose(photo).convert("RGB")
        photo.thumbnail((MAX_SIDE, MAX_SIDE))
        return np.ascontiguousarray(np.asarray(photo)[:, :, ::-1])      # RGB -> BGR


def _is_upright(face):
    """The mouth is under the eyes. (YuNet also finds faces lying on their side, but SFace needs them upright.)"""
    right_eye, left_eye, _nose, right_mouth, left_mouth = face[4:14].reshape(5, 2)
    across, down = (right_mouth + left_mouth - right_eye - left_eye) / 2
    return down > abs(across)


def _describe(image):
    """The 128 numbers of the biggest face of the photo, or None if there is no face."""
    import numpy as np

    detector, recognizer = _load()
    best = None
    for turns in range(4):                           # ID cards are often photographed sideways: try all directions
        turned = np.ascontiguousarray(np.rot90(image, turns))
        height, width = turned.shape[:2]
        detector.setInputSize((width, height))
        _, faces = detector.detect(turned)
        if faces is None or not len(faces):
            continue
        face = max(faces, key=lambda f: f[2] * f[3])       # biggest: an ID card may carry a small ghost photo
        if not _is_upright(face):
            continue
        confidence = float(face[-1])
        if best is None or confidence > best[0]:
            best = (confidence, turned, face)
    if best is None:
        return None
    _, turned, face = best
    return recognizer.feature(recognizer.alignCrop(turned, face)).copy()


def similarity(a, b):
    import cv2
    return float(_load()[1].match(a, b, cv2.FaceRecognizerSF_FR_COSINE))


def verdict(score):
    if score >= SAME_PHOTO_FROM:
        return FaceResult.SAME_PHOTO
    if score >= MATCH_FROM:
        return FaceResult.MATCH
    return FaceResult.UNSURE if score >= NO_MATCH_BELOW else FaceResult.NO_MATCH


def compare(id_photo, selfie):
    """(FaceResult, similarity or None). Never raises: a sign-up must not fail because of the AI."""
    try:
        with _lock:
            on_id = _describe(_read(id_photo))
            if on_id is None:
                return FaceResult.NO_FACE_ID, None
            on_selfie = _describe(_read(selfie))
            if on_selfie is None:
                return FaceResult.NO_FACE_SELFIE, None
            score = similarity(on_id, on_selfie)
        return verdict(score), round(score, 3)
    except Exception:
        logger.exception("Face comparison failed")
        return FaceResult.ERROR, None
