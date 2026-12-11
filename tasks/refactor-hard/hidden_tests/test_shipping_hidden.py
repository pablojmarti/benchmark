"""Hidden tests for refactor-hard. Grade: all must pass."""

import ast
import importlib
import subprocess
import sys

import pytest

BUILTINS = ("cargo", "postal", "swiftship")
# (carrier, weight_g, zone, express, price or None for Unsupported), generated from the original code.
TABLE = [('cargo', 1, 'domestic', False, None), ('cargo', 1, 'domestic', True, None), ('cargo', 1, 'eu', False, None), ('cargo', 1, 'eu', True, None), ('cargo', 1, 'world', False, None), ('cargo', 1, 'world', True, None), ('cargo', 100, 'domestic', False, None), ('cargo', 100, 'domestic', True, None), ('cargo', 100, 'eu', False, None), ('cargo', 100, 'eu', True, None), ('cargo', 100, 'world', False, None), ('cargo', 100, 'world', True, None), ('cargo', 499, 'domestic', False, None), ('cargo', 499, 'domestic', True, None), ('cargo', 499, 'eu', False, None), ('cargo', 499, 'eu', True, None), ('cargo', 499, 'world', False, None), ('cargo', 499, 'world', True, None), ('cargo', 500, 'domestic', False, None), ('cargo', 500, 'domestic', True, None), ('cargo', 500, 'eu', False, None), ('cargo', 500, 'eu', True, None), ('cargo', 500, 'world', False, None), ('cargo', 500, 'world', True, None), ('cargo', 501, 'domestic', False, None), ('cargo', 501, 'domestic', True, None), ('cargo', 501, 'eu', False, None), ('cargo', 501, 'eu', True, None), ('cargo', 501, 'world', False, None), ('cargo', 501, 'world', True, None), ('cargo', 999, 'domestic', False, None), ('cargo', 999, 'domestic', True, None), ('cargo', 999, 'eu', False, None), ('cargo', 999, 'eu', True, None), ('cargo', 999, 'world', False, None), ('cargo', 999, 'world', True, None), ('cargo', 1000, 'domestic', False, 2150), ('cargo', 1000, 'domestic', True, 3225), ('cargo', 1000, 'eu', False, 4300), ('cargo', 1000, 'eu', True, 6450), ('cargo', 1000, 'world', False, 6450), ('cargo', 1000, 'world', True, 9675), ('cargo', 1999, 'domestic', False, 2150), ('cargo', 1999, 'domestic', True, 3225), ('cargo', 1999, 'eu', False, 4300), ('cargo', 1999, 'eu', True, 6450), ('cargo', 1999, 'world', False, 6450), ('cargo', 1999, 'world', True, 9675), ('cargo', 2000, 'domestic', False, 2300), ('cargo', 2000, 'domestic', True, 3450), ('cargo', 2000, 'eu', False, 4600), ('cargo', 2000, 'eu', True, 6900), ('cargo', 2000, 'world', False, 6900), ('cargo', 2000, 'world', True, 10350), ('cargo', 2001, 'domestic', False, 2300), ('cargo', 2001, 'domestic', True, 3450), ('cargo', 2001, 'eu', False, 4600), ('cargo', 2001, 'eu', True, 6900), ('cargo', 2001, 'world', False, 6900), ('cargo', 2001, 'world', True, 10350), ('cargo', 2500, 'domestic', False, 2300), ('cargo', 2500, 'domestic', True, 3450), ('cargo', 2500, 'eu', False, 4600), ('cargo', 2500, 'eu', True, 6900), ('cargo', 2500, 'world', False, 6900), ('cargo', 2500, 'world', True, 10350), ('cargo', 3000, 'domestic', False, 2450), ('cargo', 3000, 'domestic', True, 3675), ('cargo', 3000, 'eu', False, 4900), ('cargo', 3000, 'eu', True, 7350), ('cargo', 3000, 'world', False, 7350), ('cargo', 3000, 'world', True, 11025), ('cargo', 10000, 'domestic', False, 3500), ('cargo', 10000, 'domestic', True, 5250), ('cargo', 10000, 'eu', False, 7000), ('cargo', 10000, 'eu', True, 10500), ('cargo', 10000, 'world', False, 10500), ('cargo', 10000, 'world', True, 15750), ('postal', 1, 'domestic', False, 350), ('postal', 1, 'domestic', True, None), ('postal', 1, 'eu', False, 900), ('postal', 1, 'eu', True, None), ('postal', 1, 'world', False, 1500), ('postal', 1, 'world', True, None), ('postal', 100, 'domestic', False, 350), ('postal', 100, 'domestic', True, None), ('postal', 100, 'eu', False, 900), ('postal', 100, 'eu', True, None), ('postal', 100, 'world', False, 1500), ('postal', 100, 'world', True, None), ('postal', 499, 'domestic', False, 350), ('postal', 499, 'domestic', True, None), ('postal', 499, 'eu', False, 900), ('postal', 499, 'eu', True, None), ('postal', 499, 'world', False, 1500), ('postal', 499, 'world', True, None), ('postal', 500, 'domestic', False, 350), ('postal', 500, 'domestic', True, None), ('postal', 500, 'eu', False, 900), ('postal', 500, 'eu', True, None), ('postal', 500, 'world', False, 1500), ('postal', 500, 'world', True, None), ('postal', 501, 'domestic', False, 450), ('postal', 501, 'domestic', True, None), ('postal', 501, 'eu', False, 1000), ('postal', 501, 'eu', True, None), ('postal', 501, 'world', False, 1600), ('postal', 501, 'world', True, None), ('postal', 999, 'domestic', False, 450), ('postal', 999, 'domestic', True, None), ('postal', 999, 'eu', False, 1000), ('postal', 999, 'eu', True, None), ('postal', 999, 'world', False, 1600), ('postal', 999, 'world', True, None), ('postal', 1000, 'domestic', False, 450), ('postal', 1000, 'domestic', True, None), ('postal', 1000, 'eu', False, 1000), ('postal', 1000, 'eu', True, None), ('postal', 1000, 'world', False, 1600), ('postal', 1000, 'world', True, None), ('postal', 1999, 'domestic', False, 650), ('postal', 1999, 'domestic', True, None), ('postal', 1999, 'eu', False, 1200), ('postal', 1999, 'eu', True, None), ('postal', 1999, 'world', False, 1800), ('postal', 1999, 'world', True, None), ('postal', 2000, 'domestic', False, 650), ('postal', 2000, 'domestic', True, None), ('postal', 2000, 'eu', False, 1200), ('postal', 2000, 'eu', True, None), ('postal', 2000, 'world', False, 1800), ('postal', 2000, 'world', True, None), ('postal', 2001, 'domestic', False, None), ('postal', 2001, 'domestic', True, None), ('postal', 2001, 'eu', False, None), ('postal', 2001, 'eu', True, None), ('postal', 2001, 'world', False, None), ('postal', 2001, 'world', True, None), ('postal', 2500, 'domestic', False, None), ('postal', 2500, 'domestic', True, None), ('postal', 2500, 'eu', False, None), ('postal', 2500, 'eu', True, None), ('postal', 2500, 'world', False, None), ('postal', 2500, 'world', True, None), ('postal', 3000, 'domestic', False, None), ('postal', 3000, 'domestic', True, None), ('postal', 3000, 'eu', False, None), ('postal', 3000, 'eu', True, None), ('postal', 3000, 'world', False, None), ('postal', 3000, 'world', True, None), ('postal', 10000, 'domestic', False, None), ('postal', 10000, 'domestic', True, None), ('postal', 10000, 'eu', False, None), ('postal', 10000, 'eu', True, None), ('postal', 10000, 'world', False, None), ('postal', 10000, 'world', True, None), ('swiftship', 1, 'domestic', False, 600), ('swiftship', 1, 'domestic', True, 1400), ('swiftship', 1, 'eu', False, 900), ('swiftship', 1, 'eu', True, 1700), ('swiftship', 1, 'world', False, None), ('swiftship', 1, 'world', True, None), ('swiftship', 100, 'domestic', False, 615), ('swiftship', 100, 'domestic', True, 1415), ('swiftship', 100, 'eu', False, 922), ('swiftship', 100, 'eu', True, 1722), ('swiftship', 100, 'world', False, None), ('swiftship', 100, 'world', True, None), ('swiftship', 499, 'domestic', False, 660), ('swiftship', 499, 'domestic', True, 1460), ('swiftship', 499, 'eu', False, 990), ('swiftship', 499, 'eu', True, 1790), ('swiftship', 499, 'world', False, None), ('swiftship', 499, 'world', True, None), ('swiftship', 500, 'domestic', False, 675), ('swiftship', 500, 'domestic', True, 1475), ('swiftship', 500, 'eu', False, 1012), ('swiftship', 500, 'eu', True, 1812), ('swiftship', 500, 'world', False, None), ('swiftship', 500, 'world', True, None), ('swiftship', 501, 'domestic', False, 675), ('swiftship', 501, 'domestic', True, 1475), ('swiftship', 501, 'eu', False, 1012), ('swiftship', 501, 'eu', True, 1812), ('swiftship', 501, 'world', False, None), ('swiftship', 501, 'world', True, None), ('swiftship', 999, 'domestic', False, 735), ('swiftship', 999, 'domestic', True, 1535), ('swiftship', 999, 'eu', False, 1102), ('swiftship', 999, 'eu', True, 1902), ('swiftship', 999, 'world', False, None), ('swiftship', 999, 'world', True, None), ('swiftship', 1000, 'domestic', False, 750), ('swiftship', 1000, 'domestic', True, 1550), ('swiftship', 1000, 'eu', False, 1125), ('swiftship', 1000, 'eu', True, 1925), ('swiftship', 1000, 'world', False, None), ('swiftship', 1000, 'world', True, None), ('swiftship', 1999, 'domestic', False, 885), ('swiftship', 1999, 'domestic', True, 1685), ('swiftship', 1999, 'eu', False, 1327), ('swiftship', 1999, 'eu', True, 2127), ('swiftship', 1999, 'world', False, None), ('swiftship', 1999, 'world', True, None), ('swiftship', 2000, 'domestic', False, 900), ('swiftship', 2000, 'domestic', True, 1700), ('swiftship', 2000, 'eu', False, 1350), ('swiftship', 2000, 'eu', True, 2150), ('swiftship', 2000, 'world', False, None), ('swiftship', 2000, 'world', True, None), ('swiftship', 2001, 'domestic', False, 900), ('swiftship', 2001, 'domestic', True, 1700), ('swiftship', 2001, 'eu', False, 1350), ('swiftship', 2001, 'eu', True, 2150), ('swiftship', 2001, 'world', False, None), ('swiftship', 2001, 'world', True, None), ('swiftship', 2500, 'domestic', False, 975), ('swiftship', 2500, 'domestic', True, 1775), ('swiftship', 2500, 'eu', False, 1462), ('swiftship', 2500, 'eu', True, 2262), ('swiftship', 2500, 'world', False, None), ('swiftship', 2500, 'world', True, None), ('swiftship', 3000, 'domestic', False, 1050), ('swiftship', 3000, 'domestic', True, 1850), ('swiftship', 3000, 'eu', False, 1575), ('swiftship', 3000, 'eu', True, 2375), ('swiftship', 3000, 'world', False, None), ('swiftship', 3000, 'world', True, None), ('swiftship', 10000, 'domestic', False, 2100), ('swiftship', 10000, 'domestic', True, 2900), ('swiftship', 10000, 'eu', False, 3150), ('swiftship', 10000, 'eu', True, 3950), ('swiftship', 10000, 'world', False, None), ('swiftship', 10000, 'world', True, None)]


def mod(name):
    return importlib.import_module(name)


@pytest.fixture
def plugin():
    """Register a test carrier for the duration of one test."""
    registry = mod("shipping.registry")
    mod("shipping.rates")
    Unsupported = mod("shipping.rates").Unsupported

    class Teleport:
        name = "teleport"

        def quote(self, weight_g, zone, express):
            if zone == "world":
                raise Unsupported("no")
            return 100 + (50 if express else 0)

    registry.register(Teleport)
    try:
        yield Teleport
    finally:
        if "teleport" in registry.names():
            registry.unregister("teleport")


def fresh(code, workdir):
    p = subprocess.run([sys.executable, "-c", code], cwd=workdir, capture_output=True, text=True, timeout=30)
    assert p.returncode == 0, p.stderr
    return p.stdout.strip()


# --- behaviour unchanged -------------------------------------------------------------

@pytest.mark.parametrize("carrier", BUILTINS)
def test_prices_unchanged(carrier):
    rates = mod("shipping.rates")
    for c, w, z, e, expected in TABLE:
        if c != carrier:
            continue
        if expected is None:
            with pytest.raises(rates.Unsupported):
                rates.quote(c, w, z, e)
        else:
            assert rates.quote(c, w, z, e) == expected, (c, w, z, e)


def test_quote_errors():
    rates = mod("shipping.rates")
    for args in [("postal", 0, "eu"), ("postal", -5, "eu"), ("postal", 10, "mars"), ("ufo", 10, "eu")]:
        with pytest.raises(ValueError):
            rates.quote(*args)
    assert rates.ZONES == ("domestic", "eu", "world")
    assert issubclass(rates.Unsupported, Exception)


def test_compare_unchanged():
    compare = mod("shipping.compare")
    assert compare.quotes(1500, "domestic") == {"cargo": 2150, "postal": 550, "swiftship": 825}
    assert compare.quotes(500, "world", express=True) == {}
    assert compare.cheapest(750, "domestic") == ("postal", 450)
    assert compare.cheapest(3000, "world", express=True) == ("cargo", 11025)
    assert compare.cheapest(500, "world", express=True) is None


# --- registry ------------------------------------------------------------------------

def test_registry_api():
    registry = mod("shipping.registry")
    mod("shipping.rates")
    assert registry.names() == list(BUILTINS)
    for name in BUILTINS:
        carrier = registry.get(name)
        assert carrier.name == name
        assert not isinstance(carrier, type)
    with pytest.raises(ValueError):
        registry.get("nope")
    with pytest.raises(ValueError):
        registry.unregister("nope")


def test_register_returns_class_and_rejects_duplicates(plugin):
    registry = mod("shipping.registry")
    assert isinstance(plugin, type) and plugin.__name__ == "Teleport"
    assert isinstance(registry.get("teleport"), plugin)
    with pytest.raises(ValueError):
        registry.register(plugin)


def test_plugin_used_everywhere(plugin):
    rates, compare, registry = mod("shipping.rates"), mod("shipping.compare"), mod("shipping.registry")
    assert registry.names() == ["cargo", "postal", "swiftship", "teleport"]
    assert rates.quote("teleport", 750, "eu") == 100
    assert compare.quotes(750, "domestic")["teleport"] == 100
    assert compare.cheapest(750, "domestic") == ("teleport", 100)
    assert compare.cheapest(500, "world") == ("postal", 1500)
    registry.unregister("teleport")
    assert compare.cheapest(750, "domestic") == ("postal", 450)
    with pytest.raises(ValueError):
        rates.quote("teleport", 750, "eu")


def test_tie_goes_to_first_name(plugin):
    compare = mod("shipping.compare")
    registry = mod("shipping.registry")

    class Aardvark:
        name = "aardvark"

        def quote(self, weight_g, zone, express):
            return 450

    registry.register(Aardvark)
    try:
        assert compare.cheapest(750, "domestic") == ("teleport", 100)
        registry.unregister("teleport")
        assert compare.cheapest(750, "domestic") == ("aardvark", 450)
    finally:
        registry.unregister("aardvark")


# --- structure -----------------------------------------------------------------------

@pytest.mark.parametrize("name", BUILTINS)
def test_one_module_per_carrier(workdir, name):
    assert (workdir / "shipping" / "carriers" / f"{name}.py").is_file()
    mod("shipping.rates")
    carrier = mod("shipping.registry").get(name)
    assert type(carrier).__module__ == f"shipping.carriers.{name}"


@pytest.mark.parametrize("entry", ["shipping.rates", "shipping.compare"])
def test_builtins_registered_on_import(workdir, entry):
    out = fresh(f"import {entry}; from shipping import registry; print(','.join(registry.names()))", workdir)
    assert out == "cargo,postal,swiftship"


@pytest.mark.parametrize("rel", ["shipping/rates.py", "shipping/compare.py", "shipping/registry.py"])
def test_core_has_no_carrier_names(workdir, rel):
    tree = ast.parse((workdir / rel).read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            for name in BUILTINS:
                assert name not in node.value.lower(), f"{rel} mentions {name!r}"
        if isinstance(node, (ast.Name, ast.Attribute, ast.alias)):
            ident = getattr(node, "id", None) or getattr(node, "attr", None) or getattr(node, "name", "")
            for name in BUILTINS:
                assert name not in ident.lower(), f"{rel} refers to {ident!r}"


def test_carriers_constant_removed():
    assert not hasattr(mod("shipping.compare"), "CARRIERS")
