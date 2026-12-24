"""uta_to_em.tidy_plan: the plan part of a label without what the rest of the label already says."""
import pytest

from uta_to_em import em_filename, em_path, split_plan, tidy_plan


@pytest.mark.parametrize("plan, retailer, uta_retailer, state, network, expect", [
    ("SolarMax NSW Essential Residential TOU", "CovaU", "CovaU", "NSW", "Essential Energy", "SolarMax TOU"),
    ("CovaU Solar Sharer Offer NSW Ausgrid Residential TOU", "CovaU", "CovaU", "NSW", "Ausgrid",
     "Solar Sharer Offer TOU"),
    ("FOUR4FREE Residential (Flexible Rate)-Essential", "GloBird Energy", "Globird Energy", "NSW",
     "Essential Energy", "FOUR4FREE (Flexible Rate)"),
    ("Residential Solar Savers", "AGL", "AGL", "QLD", "Energex", "Solar Savers"),
    ("FOUR4FREE Residential (Flexible Rate CTL)-SAPN", "GloBird Energy", "Globird Energy", "SA",
     "SA Power Networks", "FOUR4FREE (Flexible Rate CTL)"),
    ("Combo FOUR4FREE (Two Rate - Residential)", "GloBird Energy", "Globird Energy", "VIC", "CitiPower",
     "Combo FOUR4FREE (Two Rate)"),
    ("The EV Plan", "OVO Energy", "OVO Energy", "NSW", "Endeavour Energy", "The EV Plan"),
    ("Essentials Saver", "AGL", "AGL", "NSW", "Essential Energy", "Essentials Saver"),  # whole words only
    ("Residential", "AGL", "AGL", "NSW", "Ausgrid", "Residential"),  # never empty
    ("aurora+ on Time of Use", "Aurora Energy", "Aurora Energy", "TAS", "TasNetworks",
     "aurora+ on Time of Use"),  # "aurora+" is the product's name, not the retailer's
    ("NSW_ ENGIE -GreenPower Elec", "ENGIE", "ENGIE", "NSW", "Ausgrid", "GreenPower Elec"),  # no "_ -" left
])
def test_tidy_plan(plan, retailer, uta_retailer, state, network, expect):
    assert tidy_plan(plan, retailer, uta_retailer, state, network) == expect


def test_file_name_carries_the_plan_id():
    doc = {"provider": "CovaU", "plan": "SolarMax TOU (COV1117612MRE3)", "state": "NSW", "dnsp": "Essential Energy",
           "effective_from": "2026-07-01",
           "name": "CovaU - SolarMax TOU (COV1117612MRE3) - NSW - Essential Energy - 2026-07-01"}
    assert em_filename(doc) == "CovaU-SolarMaxTOU-COV1117612MRE3-NSW-EssentialEnergy-20260701.json"
    assert em_path(doc) == "NSW/" + em_filename(doc)  # the state folder (upstream's layout)


@pytest.mark.parametrize(("plan", "expect"), [
    ("SolarMax TOU (COV1117612MRE3)", ("SolarMax TOU", "COV1117612MRE3")),
    ("FOUR4FREE (Flexible Rate) (GLO1221662MRE1)", ("FOUR4FREE (Flexible Rate)", "GLO1221662MRE1")),
    ("Flexi (LU2745626MS FiT B)", ("Flexi", "LU2745626MS FiT B")),
    ("FOUR4FREE (Flexible Rate)", ("FOUR4FREE (Flexible Rate)", "")),   # a name's own brackets aren't a plan ID
])
def test_split_plan(plan, expect):
    assert split_plan(plan) == expect


def test_engine_found_whatever_the_integration_is_called(tmp_path):
    from uta_to_em import engine_root
    engine = tmp_path / "custom_components" / "utility_tariff_assistant" / "engine"
    engine.mkdir(parents=True)
    (engine / "__init__.py").write_text("")
    assert engine_root(tmp_path) == str(engine.parent)


def test_limitations_from_the_converter_notes():
    from uta_to_em import limitations
    issues = ["weekends differ: weekday schedule used", "import block tiers on Peak: first-tier rate used",
              "tiered feed-in: 0.05 for 10 kWh a day, then 0"]
    assert limitations({"demand": [{"rate": 0.1}]}, issues) == ["weekend_rates", "block_tiers", "demand_charge"]
    assert limitations({}, ["flat import: mapped to an all-day shoulder period"]) == []
