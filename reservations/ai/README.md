# Recommended trips (story 4.6)

`models/recommend_model.json` is trained by us: `python manage.py train_recommender`. On 500 other **simulated** passengers who choose
one trip out of 25, the chosen trip is among our 3 recommendations 67% of the time, against 48% when only the usual route is used and
13% with the next 3 departures. These figures only compare the methods: real passengers may behave differently.

Privacy: only the passenger's own bookings and reviews are used, and only that passenger sees the result.
