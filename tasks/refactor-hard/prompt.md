Adding a carrier to the `shipping` package means editing a long `if/elif` chain in `shipping/rates.py` and a hard-coded list in `shipping/compare.py`. Refactor it into a plugin registry, so that a new carrier can be added without touching the core modules.

## Target design

1. **Registry**, in `shipping/registry.py`:
   - `register` is a class decorator, used as plain `@register` (no arguments). It creates one instance of the class and registers it under the class's `name` attribute, then returns the class unchanged. Registering a name that is already registered raises `ValueError`.
   - `get(name)` returns the registered instance. An unknown name raises `ValueError`.
   - `names()` returns the registered names, sorted.
   - `unregister(name)` removes a carrier. An unknown name raises `ValueError`.
2. **Carriers** are classes with a `name` class attribute (a string) and a method `quote(self, weight_g, zone, express)` that returns the price in cents or raises `Unsupported`.
3. **One module per built-in carrier**: `shipping/carriers/postal.py`, `shipping/carriers/swiftship.py` and `shipping/carriers/cargo.py`. Each holds that carrier's class, decorated with `@register`.
4. **Built-in carriers are always available**: after `import shipping.rates` or `import shipping.compare` (in a fresh interpreter, with no other imports), all three are registered.
5. **Core modules contain no carrier-specific code**: `shipping/rates.py`, `shipping/compare.py` and `shipping/registry.py` don't mention any carrier by name. `compare.CARRIERS` goes away. `compare.quotes()` and `compare.cheapest()` use every registered carrier, including carriers registered later from outside the package.
6. **Public behaviour doesn't change**:
   - `shipping.rates.quote(carrier, weight_g, zone, express=False)` keeps its signature, prices and errors, and looks the carrier up in the registry.
   - `quotes` and `cheapest` keep theirs, including the tie rule.
   - `Unsupported` and `ZONES` stay importable from `shipping.rates`.

The existing tests must keep passing. They run with `python3 -m unittest`.
