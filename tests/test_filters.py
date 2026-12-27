"""catalogue_filters.json: which converted plans the import leaves out, and the checks on the file itself."""
import json

import pytest
from conftest import REPO, read, write

from import_uta import filtered_out, load_filters

RULES = json.loads((REPO / "scripts" / "catalogue_rules.json").read_text(encoding="utf-8"))
LIMITS = RULES["limitations"]["values"]
TYPES = RULES["plan_types"]["values"]


def load(path):
    return load_filters(path, LIMITS, TYPES)


def test_real_file_loads():
    load(REPO / "scripts" / "catalogue_filters.json")


@pytest.fixture
def filters(tmp_path):
    path = tmp_path / "catalogue_filters.json"
    write(path, read(REPO / "scripts" / "catalogue_filters.json"))
    return path


@pytest.mark.parametrize("change, expect", [
    (lambda d: d.update(version=2), "version 1"),
    (lambda d: d.pop("leave_out_plan_types"), "leave_out_plan_types is missing"),
    (lambda d: d["leave_out_plan_types"].update({"Weekend Rate": True}), "isn't one of"),
    (lambda d: d["leave_out_plan_types"].update({"Weekend Rates": "yes"}), "true or false"),
    (lambda d: d["leave_out_plan_types"].update({"Controlled load": True}), "isn't one of"),
    (lambda d: d["leave_out_plan_types"].update({"demand_charge": True}), "isn't one of"),
    (lambda d: d["leave_out_plan_types"].pop("Block Tiers"), "Block Tiers is missing"),
    (lambda d: d["leave_out_plan_ids"].update(list=["ABC1"]), "reason"),
])
def test_mistakes_stop_the_import(filters, change, expect):
    doc = read(filters)
    change(doc)
    write(filters, doc)
    with pytest.raises(SystemExit, match=expect):
        load(filters)


def test_what_is_left_out(filters):
    doc = read(filters)
    doc["leave_out_plan_types"]["Block Tiers"] = False
    doc["leave_out_plan_types"]["EV Plan"] = True
    doc["leave_out_plan_types"]["Weekend Rates"] = True  # main-v3 lets them in; the test sets what it checks
    doc["leave_out_retailers"]["list"] = {"Example Energy": "test"}
    doc["leave_out_plan_ids"]["list"] = {"OUT1": "test"}
    doc["always_include_plan_ids"]["list"] = {"IN1": "test"}
    write(filters, doc)
    f = load(filters)
    plain = ("P1", "AGL", ["Time of Use"], [])
    assert filtered_out(f, *plain) is None
    assert filtered_out(f, "P1", "AGL", ["Time of Use"], ["weekend_rates"]) == "Weekend Rates"
    assert filtered_out(f, "P1", "AGL", ["Time of Use"], ["block_tiers"]) is None  # switched off above
    assert filtered_out(f, "P1", "AGL", ["Time of Use", "EV Plan"], []) == "EV Plan"
    assert filtered_out(f, "P1", "Example Energy", ["Single Rate"], []) == "retailer"
    assert filtered_out(f, "OUT1", "AGL", ["Single Rate"], []) == "plan ID"
    assert filtered_out(f, "IN1", "AGL", ["Time of Use"], ["weekend_rates", "demand_charge"]) is None


def test_catalogue_matches_the_filters():
    """No converted plan in tariffs/ carries a limitation or type the committed filters leave out."""
    f = load(REPO / "scripts" / "catalogue_filters.json")
    index = read(REPO / "tariffs" / "index.json")
    for e in index["plans"]:
        if e.get("source") == "uta":
            why = filtered_out(f, e["plan_id"], e["provider"], e.get("plan_types", []), e.get("limitations", []))
            assert why is None, f"{e['file']} should have been left out ({why})"


def test_demand_is_one_switch(filters):
    """The Demand plan type and the demand_charge limitation are the same plans: one switch covers both."""
    doc = read(filters)
    doc["leave_out_plan_types"]["Demand"] = True
    write(filters, doc)
    f = load(filters)
    assert filtered_out(f, "P1", "AGL", ["Time of Use", "Demand"], ["demand_charge"]) == "Demand"
    assert filtered_out(f, "P1", "AGL", ["Time of Use"], ["demand_charge"]) == "Demand"
    doc["leave_out_plan_types"]["Demand"] = False
    write(filters, doc)
    f = load(filters)
    assert filtered_out(f, "P1", "AGL", ["Time of Use", "Demand"], ["demand_charge"]) is None


def test_every_type_and_limitation_has_a_switch():
    from import_uta import PLAN_KINDS, SAME_AS
    covered = {v for _, v in PLAN_KINDS.values()} | set(SAME_AS)
    assert set(TYPES) | set(LIMITS) <= covered


def test_business_and_controlled_load(filters):
    """Decided from the library plan before converting it: on main-v2 both stay out."""
    from import_uta import plan_kinds
    f = load(filters)
    business = plan_kinds({"customer_type": "business"})
    controlled = plan_kinds({"customer_type": "residential", "controlled_load": [{"rate": 0.15}]})
    assert business == {"Business"} and controlled == {"Controlled Load"}
    assert plan_kinds({"customer_type": "residential", "controlled_load": []}) == set()
    assert filtered_out(f, "P1", "", [], [], business) == "Business"
    assert filtered_out(f, "P1", "", [], [], controlled) == "Controlled Load"
    doc = read(filters)
    doc["leave_out_plan_types"]["Business"] = False
    write(filters, doc)
    assert filtered_out(load(filters), "P1", "", [], [], business) is None


def test_controlled_load_is_never_converted():
    import uta_to_em
    with pytest.raises(uta_to_em.Unsupported, match="controlled load"):
        uta_to_em.convert({"controlled_load": [{"rate": 0.15}]}, 12)
