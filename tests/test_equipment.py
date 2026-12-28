import pytest

from vanmossel_mcp.equipment import flags


def f(title="", equipment=(), extras=()):
    return flags(title, list(equipment), list(extras))


def test_nothing_mentioned():
    r = f("Volkswagen ID.3 Pro", ["Bluetooth"])
    assert r == {
        "heat_pump": None, "heat_pump_evidence": None,
        "tow_hitch": None, "tow_hitch_evidence": None, "tow_hitch_type": None,
        "camera_360": None, "camera_360_evidence": None,
    }


@pytest.mark.parametrize("line", ["Warmtepomp", "Ventilatiesysteem ... en warmtepomp", "Heat pump", "Pompe à chaleur", "Wärmepumpe"])
def test_heat_pump_in_equipment(line):
    r = f(equipment=[line])
    assert r["heat_pump"] is True and r["heat_pump_evidence"] == f"equipment: {line}"


def test_heat_pump_in_title_abbreviated():
    r = f("Kia Niro EV | WP | Camera")
    assert r["heat_pump"] is True and r["heat_pump_evidence"] == "title: WP"


def test_heat_pump_explicitly_absent():
    assert f(equipment=["Zonder warmtepomp"])["heat_pump"] is False
    r = f("ID.3 geen warmtepomp")
    assert r["heat_pump"] is False and r["heat_pump_evidence"] == "title: geen warmtepomp"


def test_long_equipment_lines_are_clipped():
    line = "Warmtepomp " + "x" * 300
    ev = f(equipment=[line])["heat_pump_evidence"]
    assert len(ev) <= len("equipment: ") + 160 and ev.endswith("…")


@pytest.mark.parametrize(
    "line,kind,flag",
    [
        ("Trekhaak elektrisch uitklapbaar", "fitted", True),
        ("Afneembare trekhaak", "fitted", True),
        ("Voorbereiding trekhaak", "prepared", None),
        ("Voorbereid voor trekhaak", "prepared", None),
        ("Trekhaakvoorbereiding", "prepared", None),
        ("Trekhaak als optie mogelijk", "accessory", None),
        ("Optie: trekhaak", "fitted", True),
        ("Accessoire: trekhaak", "accessory", None),
        ("Pré-équipement attelage", "prepared", None),
    ],
)
def test_tow_hitch_kinds(line, kind, flag):
    r = f(equipment=[line])
    assert r["tow_hitch_type"] == kind and r["tow_hitch"] is flag
    assert r["tow_hitch_evidence"] == f"equipment: {line}"


def test_tow_hitch_in_title():
    r = f("VW ID.4 *TREKHAAK*PARKEERHULP*")
    assert r["tow_hitch"] is True and r["tow_hitch_type"] == "fitted" and r["tow_hitch_evidence"] == "title: TREKHAAK"


def test_tow_hitch_absent():
    r = f(equipment=["Geen trekhaak"])
    assert r["tow_hitch"] is False and r["tow_hitch_type"] is None


def test_tow_hitch_offered_as_extra():
    r = f(extras=["Accessoirepakket: trekhaak met montage € 750"])
    assert r["tow_hitch"] is None and r["tow_hitch_type"] == "accessory"
    assert r["tow_hitch_evidence"].startswith("offered as extra: ")


def test_extras_do_not_override_the_car_itself():
    r = f(equipment=["Trekhaak"], extras=["trekhaak als accessoire"])
    assert r["tow_hitch"] is True and r["tow_hitch_type"] == "fitted"


@pytest.mark.parametrize(
    "line",
    ["360° camera", "Camera 360", "Surround view", "Area View Monitor", "Omgevingscamera", "Rondomzichtcamera", "360 graden camera"],
)
def test_camera_360(line):
    assert f(equipment=[line])["camera_360"] is True


def test_camera_360_not_from_horsepower_or_plain_camera():
    assert f("Kia EV9 | 360 pk", ["Achteruitrijcamera"])["camera_360"] is None


def test_camera_360_in_title_and_absent():
    assert f("Ioniq 5 | 360° | WP")["camera_360"] is True
    assert f(equipment=["zonder 360° camera"])["camera_360"] is False


@pytest.mark.parametrize(
    "title,equipment,flag,value",
    [
        ("Renault Scenic E-Tech 87kWh techno pompe à chaleur", [], "heat_pump", True),
        ("", ["Techno trekhaak"], "tow_hitch", True),
        ("", ["Casino warmtepomp"], "heat_pump", True),
        ("", ["Techno", "Warmtepomp"], "heat_pump", True),
        ("", ["Pas de pompe à chaleur"], "heat_pump", False),
        ("", ["No heat pump"], "heat_pump", False),
    ],
)
def test_negation_words_are_whole_words(title, equipment, flag, value):
    assert f(title, equipment)[flag] is value


@pytest.mark.parametrize("line", ["360-graden camera", "360-gradencamera", "Caméra 360", "Caméra 360°", "camera's 360°"])
def test_more_360_camera_wordings(line):
    assert f(equipment=[line])["camera_360"] is True


@pytest.mark.parametrize(
    "line,kind,flag",
    [
        ("Kabelboom voor trekhaak", "prepared", None),
        ("Faisceau d'attelage", "prepared", None),
        ("Pré-câblage attelage", "prepared", None),
        ("Elektrische voorbereiding trekhaak (13-polig)", "prepared", None),
        ("Trekhaak, trekgewicht tot 1600 kg mogelijk", "fitted", True),
        ("Optie: trekhaak afneembaar", "fitted", True),
        ("Trekhaak als optie mogelijk", "accessory", None),
    ],
)
def test_tow_hitch_wiring_and_options(line, kind, flag):
    r = f(equipment=[line])
    assert (r["tow_hitch_type"], r["tow_hitch"]) == (kind, flag)


@pytest.mark.parametrize("line", ["Fietsdrager voor trekhaak", "Fietsdrager op trekhaak (accessoire)", "Porte-vélos sur attelage"])
def test_a_bike_carrier_is_not_a_tow_hitch(line):
    r = f(equipment=[line])
    assert r["tow_hitch"] is None and r["tow_hitch_type"] is None and r["tow_hitch_evidence"] is None
