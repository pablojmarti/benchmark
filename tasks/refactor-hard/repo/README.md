# shipping

Shipping quotes from several carriers.

```python
from shipping.rates import quote
from shipping.compare import cheapest

quote("postal", 750, "eu")          # 1000 (cents)
cheapest(750, "domestic")           # ('postal', 450)
```

Weights are grams, prices are integer cents, zones are `domestic`, `eu` and `world`.
A carrier that can't ship a parcel raises `shipping.rates.Unsupported`.

Run the tests with `python3 -m unittest`.
