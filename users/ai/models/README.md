# AI models of the Users module (Sprint 3)

| File | What it does | Source | Licence |
|---|---|---|---|
| `yunet.onnx` | finds a face on a photo | [OpenCV Zoo, YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) (2023mar) | MIT |
| `sface_int8.onnx` | turns a face into 128 numbers | [OpenCV Zoo, SFace](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface) (2021dec, int8) | Apache 2.0 |
| `risk_model.json` | weights of the fake-account model | trained by us: `python manage.py train_risk_model` | ours |
| `sentences.onnx`, `sentences_tokenizer.json` | turn a question into 384 numbers | [paraphrase-multilingual-MiniLM-L12-v2](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2) | Apache 2.0 |

The last two are not on GitHub (118 MB, the limit is 100 MB): `python manage.py download_ai_models`.

## Face check: measured quality

Public LFW test set, 1,000 pairs of photos (500 of the same person, 500 of two different people):

| Our verdict | Same person | Different people |
|---|---|---|
| Faces match (0.40 and more) | 96.2% | 0% |
| Not sure (0.25 to 0.40) | 2.4% | 3.8% |
| Do not match (under 0.25) | 1.4% | 96.2% |

The closest pair of different photos of one person scored 0.91, so 0.95 and more means "the same photo was sent twice".

LFW contains press photos, not ID cards. We also pasted LFW faces on a drawn card, in the four directions: 40 same-person pairs out
of 40 matched each time, and none of the 40 other pairs did. Results on real, old or blurred ID cards may be lower.

## Fake-account model: measured quality

On 10,000 other **simulated** accounts, a "High" score is right 97% of the time and finds 88% of the fakes.
This says nothing about real accounts: CoRide has no real fake accounts to learn from yet (see `train_risk_model.py`).

## Chatbot: measured quality

56 questions written after the bot's examples (`UNSEEN_QUESTIONS` in `users/tests_sprint3.py`), 48 about CoRide and 8 off topic.
Run `python manage.py test users.tests_sprint3` to check the limits: at least 75% answered correctly or offered as a choice,
at most 10% answered wrongly.
