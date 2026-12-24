"""check_catalogue.py: the real catalogue passes, and each kind of mistake is caught."""
from datetime import date

import pytest
from conftest import read, write

import check_catalogue as cc

TODAY = date.today()  # the real catalogue is checked as of today, like the workflow
SOLSTICE = "TAS/SolsticeEnergy-SolsticeCircle-TAS-TasNetworks-20261003.json"


def errors(tariffs, brands=None):
    return [f"{f}: {m}" for f, m in cc.check_catalogue(tariffs, brands, TODAY).errors]


def edit_plan(tariffs, file, change):
    doc = read(tariffs / file)
    change(doc)
    write(tariffs / file, doc)


def test_catalogue_passes(tariffs, uta):
    assert errors(tariffs, cc.load_brands(str(uta))) == []


@pytest.mark.parametrize("change, expect", [
    (lambda d: d.update(effective_from="202x-10-03"), "202x-10-03"),
    (lambda d: d.update(provider="x"), "provider"),
    (lambda d: d.update(name="Refresh tariff catalogue"), "Refresh tariff catalogue"),
    (lambda d: d["entities"].update({"input_datetime.other_peak_1_start": "xx:xx:xx"}), "xx:xx:xx"),
    (lambda d: d["entities"].pop("input_number.other_peak_tariff"), "other_peak_tariff"),
    (lambda d: d["entities"].update({"input_number.other_shoulder_tariff": 25.5}), "range"),
    (lambda d: d["entities"].update({"input_boolean.other_export_1": "on"}), "other_export_1"),
    (lambda d: d["entities"].update({"input_number.other_bogus": 1}), "other_bogus"),
    (lambda d: d.update(format="something_else"), "format"),
])
def test_plan_mistakes(tariffs, change, expect):
    edit_plan(tariffs, SOLSTICE, change)
    found = errors(tariffs)
    assert any(expect in e for e in found), found


def test_gap_in_import_times(tariffs):
    def gap(d):
        e = d["entities"]
        on = [k for k, v in e.items() if k.startswith("input_boolean.other_") and v is True
              and k.split("other_")[1] in {f"{g}_{n}" for g in ("peak", "shoulder", "offpeak") for n in (1, 2, 3)}]
        slot = on[0].split("other_")[1]
        e[f"input_boolean.other_{slot}"] = False
    edit_plan(tariffs, SOLSTICE, gap)
    assert any("import" in e.lower() for e in errors(tariffs))


def test_network_must_be_em_and_serve_state(tariffs):
    edit_plan(tariffs, SOLSTICE, lambda d: d.update(dnsp="EssentialEnergy"))
    assert any("EssentialEnergy" in e for e in errors(tariffs))
    # A real network, but not in this state
    edit_plan(tariffs, SOLSTICE, lambda d: d.update(dnsp="Ausgrid"))
    assert any("TAS" in e and "Ausgrid" in e for e in errors(tariffs))


def test_index_must_match_file(tariffs):
    index = read(tariffs / "index.json")
    index["plans"][0]["plan"] += " changed"
    write(tariffs / "index.json", index)
    assert any('index "plan"' in e for e in errors(tariffs))


def test_duplicate_label_and_orphan_file(tariffs):
    index = read(tariffs / "index.json")
    index["plans"][1]["label"] = index["plans"][0]["label"]
    write(tariffs / "index.json", index)
    (tariffs / "NSW" / "Stray-Plan-NSW-Ausgrid-20260701.json").write_text("{}")
    found = errors(tariffs)
    assert any("Energy Manager rejects the catalogue" in e for e in found)
    assert any("isn't in index.json" in e for e in found)


def test_retailer_names(tariffs, uta):
    brands = cc.load_brands(str(uta))
    # A legacy file keeps its older spelling
    assert "NSW/Ovo-BasicEVPlan-NSW-Endeavour-20260701.json" in cc.RULES["legacy_retailer_names"]["files"]
    assert errors(tariffs, brands) == []
    # A new plan must use the AER's spelling, with a suggestion
    rep = cc.Report()
    doc = read(tariffs / SOLSTICE)
    doc["provider"] = "Globird"
    cc.check_plan("TAS/Globird-Test-TAS-TasNetworks-20261003.json", doc, rep, brands, TODAY, new=True)
    assert any("GloBird Energy" in m for _, m in rep.errors), rep.errors


def test_fillers_are_narrow():
    """Real names with an x in them aren't mistaken for template fillers."""
    assert not cc.FILLER.search("Flexx")
    assert not cc.FILLER.search("2x Rewards")
    assert cc.FILLER.search("x")
    assert cc.FILLER.search("{provider}")


@pytest.mark.parametrize("change, expect", [
    (lambda e: e.update({"input_select.other_export_1_limit_type": "capped"}), "must be one of"),
    (lambda e: e.update({"input_select.other_export_1_limit_reset": "monthly"}), "must be one of"),
    (lambda e: e.update({"input_select.other_export_1_limit_type": "fixed",
                         "input_boolean.other_export_1_limit": False, "input_number.other_export_1_kwh": 30}),
     "must be true"),
    (lambda e: e.update({"input_select.other_export_1_limit_type": "tiered", "input_boolean.other_export_1_limit": False,
                         "input_number.other_export_1_kwh": 0, "input_number.other_export_1_excess_tariff": 0.05}),
     "needs the allowance"),
    (lambda e: e.pop("input_number.other_export_2_excess_tariff"), "missing"),
])
def test_v2_feed_in_limits(tariffs, change, expect):
    edit_plan(tariffs, SOLSTICE, lambda d: change(d["entities"]))
    found = errors(tariffs)
    assert any(expect in e for e in found), found


def test_v2_tiered_passes(tariffs):
    def tiered(d):
        d["entities"].update({"input_select.other_export_1_limit_type": "tiered", "input_boolean.other_export_1_limit": False,
                              "input_number.other_export_1_kwh": 30, "input_number.other_export_1_excess_tariff": 0.05})
    edit_plan(tariffs, SOLSTICE, tiered)
    assert errors(tariffs) == []


def test_plan_must_be_in_its_state_folder(tariffs):
    index = read(tariffs / "index.json")
    entry = next(e for e in index["plans"] if e["file"] == SOLSTICE)
    flat = SOLSTICE.split("/")[1]
    (tariffs / SOLSTICE).rename(tariffs / flat)
    entry["file"] = flat
    write(tariffs / "index.json", index)
    assert any("isn't a safe file name" in e for e in errors(tariffs))


def test_same_plan_twice(tariffs):
    """Upstream's validator rejects two entries with one retailer, plan, state, network and start date."""
    index = read(tariffs / "index.json")
    entry = next(e for e in index["plans"] if e["file"] == SOLSTICE)
    twin = dict(entry, label=entry["label"] + " copy", file="TAS/SolsticeEnergy-SolsticeCircleCopy-TAS-TasNetworks-20261003.json")
    doc = read(tariffs / SOLSTICE)
    write(tariffs / twin["file"], dict(doc, name=twin["label"]))
    index["plans"].append(twin)
    write(tariffs / "index.json", index)
    assert any("same retailer, plan, state, network and start date" in e for e in errors(tariffs))


def test_free_excess_tariff(tariffs):
    # Required (v2, 2026-12-23), 0 to 1 like the other import rates
    edit_plan(tariffs, SOLSTICE, lambda d: d["entities"].pop("input_number.other_free_excess_tariff"))
    assert any("other_free_excess_tariff" in e for e in errors(tariffs))
    edit_plan(tariffs, SOLSTICE, lambda d: d["entities"].update({"input_number.other_free_excess_tariff": 1.5}))
    assert any("outside Energy Manager's range" in e for e in errors(tariffs))
    # Left over without a free allowance: a warning
    edit_plan(tariffs, SOLSTICE, lambda d: d["entities"].update({"input_number.other_free_excess_tariff": 0.2,
                                                                 "input_boolean.other_free_import_limit": False}))
    rep = cc.check_catalogue(tariffs, None, TODAY)
    assert not rep.errors and any("other_free_excess_tariff" in m for _, m in rep.warnings)


def test_negative_excess_feed_in_allowed(tariffs):
    """Upstream allows a negative rate after a feed-in allowance (-1 to 1)."""
    def change(d):
        e = d["entities"]
        e.update({"input_boolean.other_export_1": True, "input_select.other_export_1_limit_type": "tiered",
                  "input_boolean.other_export_1_limit": False, "input_number.other_export_1_kwh": 10,
                  "input_number.other_export_1_excess_tariff": -0.02})
    edit_plan(tariffs, SOLSTICE, change)
    assert not [e for e in errors(tariffs) if "excess" in e]


@pytest.mark.parametrize("value, expect", [
    (["2580", "2581"], None),
    ("2580", "non-empty list"),
    ([], "non-empty list"),
    (["258"], "non-empty list"),
    ([2580], "non-empty list"),
    (["2581", "2580"], "sorted"),
    (["2580", "2580"], "sorted"),
])
def test_excluded_postcodes_in_the_index(tariffs, value, expect):
    """Optional index field for Energy Manager's postcode filter: sorted, unique 4-digit postcodes."""
    index = read(tariffs / "index.json")
    index["plans"][0]["excluded_postcodes"] = value
    write(tariffs / "index.json", index)
    found = [e for e in errors(tariffs) if "excluded_postcodes" in e]
    assert (expect in found[0]) if expect else not found, found


@pytest.mark.parametrize("value, expect", [
    (["Time of Use", "EV Plan"], None),
    (["Single Rate", "Demand"], None),
    ([], "must be a list"),
    (["Time of use"], "must be a list"),          # the library's old spelling
    (["Controlled Load", "Single Rate"], "must be a list"),
    (["EV Plan", "Time of Use"], "in the order"),
    (["Demand"], "exactly one of Single Rate and Time of Use"),
    (["Single Rate", "Time of Use"], "exactly one of Single Rate and Time of Use"),
])
def test_plan_types_in_the_index(tariffs, value, expect):
    index = read(tariffs / "index.json")
    index["plans"][0]["plan_types"] = value
    write(tariffs / "index.json", index)
    found = [e for e in errors(tariffs) if "plan_types" in e]
    assert (expect in found[0]) if expect else not found, found


@pytest.mark.parametrize("value, expect", [
    (["weekend_rates", "demand_charge"], None),
    ([], "non-empty list"),
    (["weekends"], "non-empty list"),
    (["demand_charge", "weekend_rates"], "in the order"),
    (["demand_charge", "demand_charge"], "in the order"),
])
def test_limitations_in_the_index(tariffs, value, expect):
    """Optional index field: what Energy Manager can't hold exactly (weekend or seasonal rates, block tiers...)."""
    index = read(tariffs / "index.json")
    index["plans"][0]["limitations"] = value
    write(tariffs / "index.json", index)
    found = [e for e in errors(tariffs) if "limitations" in e]
    assert (expect in found[0]) if expect else not found, found


def test_max_export_rate():
    e = {f"input_boolean.other_export_{n}": False for n in (1, 2, 3)}
    assert cc.max_export_rate(e) == 0
    e |= {"input_boolean.other_export_1": True, "input_number.other_export_1_tariff": 0.29,
          "input_select.other_export_1_limit_type": "none", "input_number.other_export_1_excess_tariff": 0,
          "input_boolean.other_export_2": True, "input_number.other_export_2_tariff": 0.03,
          "input_number.other_export_3_tariff": 0.5}  # slot 3 is off, so its rate doesn't count
    assert cc.max_export_rate(e) == 0.29
    e |= {"input_select.other_export_2_limit_type": "tiered", "input_number.other_export_2_excess_tariff": 0.31}
    assert cc.max_export_rate(e) == 0.31


@pytest.mark.parametrize("change, expect", [
    (lambda e: e.pop("max_export_rate"), 'no "max_export_rate"'),
    (lambda e: e.update(max_export_rate=0.99), "isn't the plan's best feed-in rate"),
    (lambda e: e.update(max_export_rate="0.15"), "isn't the plan's best feed-in rate"),
])
def test_max_export_rate_in_the_index(tariffs, change, expect):
    index = read(tariffs / "index.json")
    change(index["plans"][0])
    write(tariffs / "index.json", index)
    assert any(expect in m for m in errors(tariffs))


def test_em_rules_charge_cost_from():
    import uta_to_em
    assert uta_to_em.CHARGE_COST_FROM in ("grid", "solar", "solar_when_no_grid_charging")
