from src.rent.geo import DISTRICTS, GeoResolver, Place

RESOLVER = GeoResolver(
    streets={"ленина": "Центральный", "свободный": "Свердловский", "мира": "Центральный"},
    microdistricts={"солнечный": "Советский", "академгородок": "Октябрьский"},
    other_cities=("дивногорск", "сосновоборск", "емельяново"),
)


def test_explicit_district_wins():
    place = RESOLVER.resolve("Октябрьский р-н, мкр. Солнечный, ул. Ленина 12")
    assert place.district == "Октябрьский"
    assert place.microdistrict == "Солнечный"
    assert place.street == "Ленина"


def test_microdistrict_rolls_up():
    place = RESOLVER.resolve("Сдам студию, мкр. Солнечный")
    assert (place.district, place.microdistrict) == ("Советский", "Солнечный")


def test_street_dictionary():
    place = RESOLVER.resolve("1-к квартира, ул. Свободный 12")
    assert (place.district, place.street) == ("Свердловский", "Свободный")


def test_other_city():
    place = RESOLVER.resolve("Дивногорск, ул. Ленина 3")
    assert place.in_city is False and place.district == "пригород"


def test_no_address():
    place = RESOLVER.resolve("Сдам уютную квартиру, звоните")
    assert place == Place(district=None, microdistrict=None, street=None, in_city=None)


def test_street_adjective_is_not_a_district():
    place = RESOLVER.resolve("Сдам 1-к, ул. Октябрьская 5, 30 000")
    assert place.district != "Октябрьский"


def test_bare_word_in_prose_is_not_a_street():
    place = RESOLVER.resolve("Сдам квартиру, мира и добра, 30 000")
    assert (place.street, place.district, place.in_city) == (None, None, None)


def test_street_before_house_number_is_recognized():
    resolver = GeoResolver(streets={"семафорная": "Свердловский"}, microdistricts={})
    assert resolver.resolve("Семафорная, 335а. Сдается студия").district == "Свердловский"


def test_explicit_district_takes_first_mention():
    resolver = GeoResolver(streets={}, microdistricts={})
    place = resolver.resolve(
        "Железнодорожный р-н, ул. Дубровинского, квартира в центральном районе города"
    )
    assert place.district == "Железнодорожный"


def test_yo_is_normalized_in_dictionary_keys():
    resolver = GeoResolver(streets={"черёмушки": "Свердловский"}, microdistricts={})
    assert resolver.resolve("ул. Черемушки 5").district == "Свердловский"


def test_default_other_cities():
    resolver = GeoResolver(streets={}, microdistricts={})
    place = resolver.resolve("Железногорск, ул. Южная 39")
    assert place.in_city is False and place.district == "пригород"


def test_all_seven_districts_present():
    assert len(DISTRICTS) == 7 and "Центральный" in DISTRICTS


def test_from_csv(tmp_path):
    (tmp_path / "streets.csv").write_text("street,district\nленина,Центральный\n", encoding="utf-8")
    (tmp_path / "microdistricts.csv").write_text(
        "microdistrict,district\nсолнечный,Советский\n", encoding="utf-8"
    )
    resolver = GeoResolver.from_csv(tmp_path / "streets.csv", tmp_path / "microdistricts.csv")
    assert resolver.resolve("ул. Ленина").district == "Центральный"
