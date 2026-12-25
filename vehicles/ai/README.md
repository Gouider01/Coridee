# Document reading (story 2.6), French, English and Arabic

| Part | Source | Licence |
|---|---|---|
| OCR networks PP-OCRv6 (small) | inside the [rapidocr](https://github.com/RapidAI/RapidOCR) package, by PaddleOCR | Apache 2.0 |
| Arabic letters: `models/arabic_rec.onnx`, PP-OCRv5 mobile (8 MB) | [RapidOCR models](https://www.modelscope.cn/models/RapidAI/RapidOCR), by PaddleOCR | Apache 2.0 |
| PDF pages | [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) | Apache 2.0 / BSD-3 |

Arabic text is cut into words at the white gaps and each word is read alone: when a whole line is read at once, the network loses the
spaces and the numbers.

## Measured quality, on documents we drew (no real one was used)

| Documents | Values found | Wrong values |
|---|---|---|
| French, three types: tilted up to 10°, in the four directions, small, blurred, dark, scanned PDF | all but the car model on one tilted picture | 0 |
| Arabic and bilingual, 7 documents written after the program: tables, blur, tilt, months in letters | 22 of 23 | 1, corrected since |

A document takes about 2 to 4 seconds, more when the photo is sideways.

## Limits

- Real cards have patterns, stamps, reflections and sometimes handwriting: results will be lower. The driver and the administrator check.
- Digits written ٠١٢٣ are not used: "٠" looks like a dot and is often lost. Tunisian documents use 0123.
- "98 تونس 441": both numbers are short and the order on paper varies, so no plate is suggested.
- In a table, a value is found under its label only when the row holds numbers.
