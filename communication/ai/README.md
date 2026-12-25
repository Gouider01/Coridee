# Insult filter (story 5.5)

`models/insult_model.json` is trained by us (`python manage.py train_insult_filter`) on:

| Data | Size | Licence |
|---|---|---|
| [textdetox/multilingual_toxicity_dataset](https://huggingface.co/datasets/textdetox/multilingual_toxicity_dataset), English, French, Arabic | 15,000 comments | OpenRAIL++ |
| [T-HSAB](https://github.com/Hala-Mulki/T-HSAB-A-Tunisian-Hate-Speech-and-Abusive-Dataset), Tunisian (Haddad, Mulki & Oueslati, ICALP 2019) | 6,024 comments | none stated, published for research: cite the paper |
| `examples.py` | about 530 sentences | ours |

The public comments are downloaded for the training only and are not in this repository.

## Measured quality

128 sentences written after the training (`tests_sprint3.py`): **0 of 69 polite messages blocked, 54 of 59 insults found**. We wrote
both the examples and the test, so real messages may give lower figures.

Public comments kept out of the training:

| | Insulting comments found | Polite comments blocked |
|---|---|---|
| English | 80% | 1.5% |
| French | 73% | 1.1% |
| Arabic | 34% | 2.6% |
| Tunisian | 33% | 2.0% |

The last two are low: these comments are long political debates, where the insult is often implied. The limit is set to block
few polite messages, because refusing an ordinary message is worse than missing an insult. Administrators can still delete a review.
