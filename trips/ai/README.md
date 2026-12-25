# Fair price (story 3.7)

- `models/price_model.json`: trained by us, `python manage.py train_price_model`. On 1,200 other **simulated** trips the average error
  is 2.42 TND (11.6%), close to the randomness we put in the simulation. This says nothing about real prices yet.
- `models/road_km.json`: road distances between our 52 cities, from OSRM. Data © OpenStreetMap contributors, ODbL.
- Assumptions, in `training.py`: petrol 2.53 TND a litre (October 2026), 7 litres per 100 km, 0.14 TND per km of wear.
  Change them and train again when the price of petrol changes.
