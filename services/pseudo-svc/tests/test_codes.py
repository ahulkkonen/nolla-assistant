import re

import pytest

from app.detect import gazetteer
from app.detect.codes import detect, hetu_valid, iban_valid


def kinds(text):
    return [(c.kind, c.surface) for c in detect(text)]


@pytest.mark.parametrize("code", ["131052-913A", "010594Y9032", "010100A9237", "290200B902D", "010105F956K",
                                  "311299U933A", "150387-9451", "131052-913a"])
def test_hetu_valid(code):
    assert hetu_valid(code)


@pytest.mark.parametrize("code", [
    "131052-913X",  # wrong check character
    "131052-000V",  # individual number 000
    "131052-0014",  # 001 is never issued
    "290201B002C",  # 29 Feb 2001 does not exist
    "290200+002C",  # 1800 group: 29 Feb 1800 does not exist
    "131052G308T",  # G is no separator
])
def test_hetu_invalid(code):
    assert not hetu_valid(code)


def test_hetu_in_text_and_decoy():
    assert kinds("Hetu 150387-9451 ja väärä 150387-9452.") == [("HETU", "150387-9451"), ("HETU", "150387-9452")]
    assert kinds("Tilausnumero 150387-9452 on matkalla.") == []


def test_invalid_hetu_next_to_a_hetu_word_scores_below_a_valid_one():
    found = [(c.surface, c.score) for c in detect('{"henkilötunnus": "150387-9452"} ja sotu: 150387-9451')]
    assert found == [("150387-9452", 0.9), ("150387-9451", 1.0)]


@pytest.mark.parametrize("text", ['{"henkilötunnus": "150387-9452"}', "[hetu] 150387-9452",
                                  '{"nimi":"Aino","henkilotunnus":"150387-9452"}', "Lapsi_1_henkilötunnus: 150387-9452"])
def test_invalid_hetu_after_a_wrapped_or_glued_hetu_word(text):
    assert kinds(text) == [("HETU", "150387-9452")]


def test_iban():
    assert iban_valid("FI21 1234 5600 0007 85") and not iban_valid("FI21 1234 5600 0007 86")
    assert iban_valid("DE35370400445242731672")
    assert ("IBAN", "FI21 1234 5600 0007 85") in kinds("Tili FI21 1234 5600 0007 85, kiitos.")
    assert ("IBAN", "12345600000785") in kinds("Tilinumero on 12345600000785.")
    assert ("IBAN", "123456-785") in kinds("Vanha muoto 123456-785 vielä.")
    assert not [k for k in kinds("Tilausnumero 12345600000785.") if k[0] == "IBAN"]


def test_phones():
    found = kinds("Soita 040 123 4567, +358 50 1234567, (09) 310 4471 tai +46 70 123 45 67.")
    assert [s for k, s in found if k == "PHONE"] == ["040 123 4567", "+358 50 1234567", "(09) 310 4471", "+46 70 123 45 67"]
    assert not kinds("Tilausnumero 4501 234 5678 ja arkistotunnus 0401-2025-117.")


@pytest.mark.parametrize("text", ["Käynti 02.03.2024.", "Loma 01.4.2024–05.4.2024.", "Rokote 09/2023.",
                                  "Muutto 01.06.19.", "Muutto 09.2023.", "Rokote (09/2023).", "Jakso 06-12/2023.",
                                  "Loma 1-15.3.2024."])
def test_dates_are_not_phones(text):
    assert not [s for k, s in kinds(text) if k == "PHONE"]


def test_area_codes_stay_phones():
    assert [s for k, s in kinds("Soita 09 310 4471 tai 02 123 4567.") if k == "PHONE"] == ["09 310 4471", "02 123 4567"]


def test_plates_need_context():
    assert ("PLATE", "ABC-123") in kinds("Auton rekisterinumero on ABC-123.")
    assert ("PLATE", "ÅL-12345") in kinds("Ahvenanmaan kilpi ÅL-12345 näkyi.")
    assert not kinds("Tuotekoodi SKU-123 on loppu.")
    assert not kinds("ABC-012 auto")  # numbers never start with 0


def test_addresses_and_postcodes():
    found = kinds("Asun Hämeenkadulla 21 A 4, 33100 Tampereella. Paketti Asema-aukiolta 1 ja Kalevankaari 11 as 3.")
    assert ("ADDRESS", "Hämeenkadulla 21 A 4") in found
    assert ("POSTCODE_CITY", "33100") in found
    assert ("ADDRESS", "Asema-aukiolta 1") in found
    assert ("ADDRESS", "Kalevankaari 11 as 3") in found
    assert not kinds("Remontti maksoi 12500 euroa.")


def test_email():
    assert kinds("Posti matti.v@example.com nyt") == [("EMAIL", "matti.v@example.com")]


def test_phase12_streets():
    found = kinds("Asumme Lehtikaarteella 4, Sepänpiha 3 A 5 ja Sammonportilla 7. Mökki: Strandvägen 12.")
    assert [s for k, s in found] == ["Lehtikaarteella 4", "Sepänpiha 3 A 5", "Sammonportilla 7", "Strandvägen 12"]
    assert not kinds("Ruuhka alkaa Valtatie 4:llä, käänny Kantatie 51:lle.")  # road numbers
    assert not kinds("asun koivukuja 7 b 12")  # lower case only in plain text


def test_phase12_lowercase_street_in_plain_text():
    from app.mask import Ctx

    found = [(c.kind, c.surface, c.canonical) for c in detect("asun koivukuja 7 b 12 33100 tampere", Ctx(None, "u", lower=True))]
    assert found == [("ADDRESS", "koivukuja 7 b 12", "Koivukuja 7 b 12"), ("POSTCODE_CITY", "33100", "33100")]
    assert not [c for c in detect("maksoin 12500 euroa", Ctx(None, "u", lower=True))]  # a number, no street before


def test_phase12_emails():
    assert kinds("Kuva logo@2x.png ja ikoni@3x.webp") == []
    assert kinds("Kirjoitin x.y@firma.fi:hin ja a@b.com:iin, c@d.fi:xyz") == [
        ("EMAIL", "x.y@firma.fi:hin"), ("EMAIL", "a@b.com:iin"), ("EMAIL", "c@d.fi")]


def test_phase12_lowercase_street_needs_an_address_shape():
    from app.mask import Ctx

    def found(text):
        return [c.surface for c in detect(text, Ctx(None, "u", lower=True)) if c.kind == "ADDRESS"]

    for decoy in ["mennään uimaranta 2 kertaa viikossa", "kuntotie 5 km on kevyt", "lasiportti 3 metriä leveä",
                  "Kuntotie 5 km on kevyt"]:
        assert found(decoy) == [], decoy
    assert found("oon koulutiellä 3") == ["koulutiellä 3"]  # the number at a phrase end
    assert found("asun koivukuja 7 e 12 jos tuut") == ["koivukuja 7 e 12"]  # staircase e, not euros
    assert found("rantatie 22 40100 jyväskylä") == ["rantatie 22"]  # before a postcode


@pytest.mark.skipif(gazetteer._voikko() is None, reason="the counted-word check needs Voikko (the Docker image)")
def test_phase33_lowercase_street_with_a_house_number_mid_phrase():
    from app.mask import Ctx

    def found(text):
        return [c.surface for c in detect(text, Ctx(None, "u", lower=True)) if c.kind == "ADDRESS"]

    for text, street in [("paketti pitää hakea kauppakadulta 14 ennen kuutta", "kauppakadulta 14"),
                         ("oon koulutiellä 3 odottamassa", "koulutiellä 3"),
                         ("tuu puistokatu 12 ovikoodi on 1234", "puistokatu 12"),
                         ("kerhohuone on myllypiha 2 sisäpihan perällä", "myllypiha 2")]:
        assert found(text) == [street], text
    # the number counts the next word (a partitive or a translative): no address
    for decoy in ["takapihalla 3 lasta leikkii", "kauppatorilla 2 kojua myi mansikoita", "otin kahvia 2 kuppia",
                  "artistien 3 levyä soi", "mennään uimarannalle 2 tunniksi"]:
        assert found(decoy) == [], decoy


def test_phase36_street_suffixes_raitio_silta_puisto():
    from app.mask import Ctx

    assert kinds("Toimisto on Pasilanraitio 11, ja varasto Pitkäsilta 3 B 2.") == [
        ("ADDRESS", "Pasilanraitio 11"), ("ADDRESS", "Pitkäsilta 3 B 2")]
    assert kinds("Tavataan Koivupuistossa 7.") == [("ADDRESS", "Koivupuistossa 7")]
    for decoy in ["puisto 3 kertaa", "kävin koirapuistossa 3 kertaa viikolla"]:
        assert not detect(decoy, Ctx(None, "u", lower=True)), decoy


def test_phase12_suffix_classes_keep_their_case_index():
    from app.detect.codes import STREET_SUFFIX, SUFFIX_CASE

    old = ("katu", "tie", "kuja", "polku", "väylä", "kaari", "rinne", "raitti", "ranta", "tori", "aukio")
    before = {f: (c, i) for c in old for i, f in enumerate(STREET_SUFFIX[c].split())}  # the phase-3 table
    assert all(SUFFIX_CASE[f] == v for f, v in before.items())


@pytest.mark.parametrize("text", ["hlö-tunnus 150387-9452", "htunnus: 150387-9452", "mun henkkari on 150387-9452",
                                  "Henkilönumero 150387-9452", '{"national_id": "150387-9452"}',
                                  "personal_id=150387-9452", '"tax_id": "150387-9452"', "SSN: 150387-9452"])
def test_phase38_hetu_cue_words(text):
    assert kinds(text) == [("HETU", "150387-9452")]


@pytest.mark.parametrize("text", ["taxidermy 150387-9452", "Social security number 150387-9452",
                                  "tax id 150387-9452", "ssnet 150387-9452"])
def test_phase38_english_words_are_no_hetu_cue(text):
    assert kinds(text) == []


def test_phase38_hetu_word_further_back_needs_a_real_date():
    filler = " ".join(["sana"] * 12)
    assert kinds(f"SSN {filler} 150387-9452") == [("HETU", "150387-9452")]
    assert kinds(f"Henkilötunnus, {filler}: 150387-9452") == [("HETU", "150387-9452")]
    assert kinds(f"Henkilötunnus, {filler}: 310287-9452") == []  # 31 February
    assert kinds("Henkilötunnus " + "sana " * 30 + "150387-9452") == []  # more than 150 characters back
    assert kinds("Order 150387-9452 shipped") == []


def test_phase38_look_back_starts_at_a_whole_word():
    text = "kassahetu " + "sana " * 29 + "150387-9452"
    assert text.index("hetu") == len(text) - len("150387-9452") - 150  # the window starts inside "kassahetu"
    assert kinds(text) == []


def test_phase38_housing_company_is_its_own_span():
    assert kinds("Osoite: As Oy Kuusikallio, Haapakuja 3 B 9, 02180 Espoo.") == [
        ("ADDRESS", "Haapakuja 3 B 9"), ("ADDRESS", "As Oy Kuusikallio"), ("POSTCODE_CITY", "02180")]
    assert ("ADDRESS", "Asunto Oy Pihlajarinne") in kinds("Asunto Oy Pihlajarinne\nLehtikuja 2 A 4\n33720 Tampere")
    assert not [k for k in kinds("As Oy Pajulinna piti yhtiökokouksen.") if k[0] == "ADDRESS"]


def test_phase38_multi_word_street():
    found = [(c.surface, c.canonical) for c in detect("Kokous on Elias Lönnrotin kadulla 6.")]
    assert found == [("Elias Lönnrotin kadulla 6", "Elias Lönnrotin katu 6")]
    assert kinds("Asun Lönnrotin katu 4 ja työskentelen Albert Edelfeltin katu 2 vieressä.") == [
        ("ADDRESS", "Lönnrotin katu 4"), ("ADDRESS", "Albert Edelfeltin katu 2")]  # a verb is no first name
    assert not [k for k in kinds("Valtatie 4, 99870 Inari") if k[0] == "ADDRESS"]


@pytest.mark.skipif(gazetteer._voikko() is None, reason="the counted-word check needs Voikko (the Docker image)")
def test_phase38_multi_word_street_before_a_counted_word():
    assert not kinds("Kuljimme Pyhiinvaeltajien tietä 3 päivää.")


def test_phase38_street_without_a_suffix_needs_a_postcode():
    assert kinds("Postiosoite: Ruusula 4 C 11, 02200 Espoo.") == [
        ("ADDRESS", "Ruusula 4 C 11"), ("POSTCODE_CITY", "02200")]
    assert kinds("Ruusula 4 C 11 on kaunis.") == []


@pytest.mark.skipif(gazetteer._voikko() is None, reason="the common-word check needs Voikko (the Docker image)")
@pytest.mark.parametrize("text", ["Kerroin 5, 00100 Helsinki", "Summa 100, 00100 Helsinki",
                                  "Pekka Virtanen 3, 00100 Helsinki"])
def test_phase38_street_without_a_suffix_decoys(text):
    assert not [k for k in kinds(text) if k[0] == "ADDRESS"]


@pytest.mark.parametrize("text", ["Muutan: As Oy Kuusikallio, Haapakujalle 3 B 9.",
                                  "As Oy Kuusikallio\nHaapakuja 3 B 9\n02180 Espoo",
                                  "As Oy Kuusikallio,   Haapakuja 3 B 9  ja Elias Lönnrotin kadulla 6."])
def test_phase38_housing_company_and_multi_word_street_round_trip(vault, text):
    from app import mask as M

    masked, spans = M.mask(vault, "u", "s", text)
    assert not [w for w in ("Kuusikallio", "Haapakuja 3 B 9", "Haapakujalle 3 B 9", "Lönnrot") if w in masked], masked
    assert re.search(r"As Oy [A-ZÅÄÖ]\w+(,|\n)", masked), masked
    assert M.unmask(vault, "u", masked)[0] == text
    if "kujalle" in text:
        assert re.search(r"[A-ZÅÄÖ]\w+kujalle \d+ B \d+\.", masked), masked
    if "kadulla" in text:
        assert re.search(r"[A-ZÅÄÖ]\w+kadulla \d+\.", masked), masked


@pytest.mark.parametrize("text, date", [
    ("Hän syntyi 7.11.1964 Kuopiossa.", "7.11.1964"), ("Syntymäaika: 03.02.1957", "03.02.1957"),
    ('{"dob": "1990-08-27"}', "1990-08-27"), ("born on 19/10/1972 in Oulu", "19/10/1972"),
    ("on syntynyt 4. kesäkuuta 1949.", "4. kesäkuuta 1949"), ("Date of birth: 21 March 2003", "21 March 2003"),
    ("Mummo (s. 9.1.1931) muisti.", "9.1.1931"), ("Hakija (synt. 28.6.1979)", "28.6.1979"),
    ("user=4471 birthdate=1988-01-30", "1988-01-30"), ("Lapsi_2_syntymäaika: 16.10.2012", "16.10.2012"),
    ("SYNTYMAPAIVA: 12.11.1978 |", "12.11.1978"), ("date-of-birth 5/4/1968", "5/4/1968"),
])
def test_phase38_date_next_to_a_birth_word_is_dob(text, date):
    assert kinds(text) == [("DOB", date)]


@pytest.mark.parametrize("text", [
    "Laskun eräpäivä on 28.2.2025.", "Palaveri siirtyy päivälle 2025-03-14.", "Katso ohje s. 14, tehty 3.5.2024.",
    "Syntymäpäiväjuhlat pidetään kerhotalolla, ja ilmoittautuminen päättyy viimeistään 20.4.2025.",
    "Syntymäaika 31.2.1990 on väärin.", "Syntymäaika 12.13.1990", "dobermann 3.5.2020", "Kys. 3.5.2020",
    "syntaksi 3.5.2020", "Syntymäaika 1.2.19901", "3.5.2020 on hänen syntymäpäivänsä",
    "Pojan syntymäpäivä on 14.12.2999", "birth_year=1990 updated=2024-05-03",
    "syntymävuosi 1990, päivitetty 3.5.2024",
    "Syntymäpaikka: Oulu, muuttanut 3.5.2024", "Syntymäaika 34.7.1990", "syntynyt 36. syyskuuta 1949",
])
def test_phase38_dob_decoys(text):
    assert not [k for k in kinds(text) if k[0] == "DOB"]


def test_phase38_birth_word_counts_before_the_date_or_directly_after_it():
    assert kinds("Aloituspäivä 1.9.2024, syntymäaika 3.3.1990") == [("DOB", "3.3.1990")]
    assert kinds("Hän on 6.7.1983 syntynyt.") == [("DOB", "6.7.1983")]
    assert kinds("Hakija syntynyt 3.3.1990, työsuhde alkoi 1.9.2024") == [("DOB", "3.3.1990")]
    assert kinds("syntymäaika 3.3.1990 tai 4.4.1990") == [("DOB", "3.3.1990")]


@pytest.mark.parametrize("text, code", [
    ("login ok ip=10.23.4.117 user=4471", "10.23.4.117"), ("IP-osoite on 100.64.17.36.", "100.64.17.36"),
    ('{"ip_address": "172.16.40.9"}', "172.16.40.9"), ("http://192.168.1.254:8080/", "192.168.1.254"),
    ("Passinumero: XR4417730", "XR4417730"), ("Hänen passinsa numero on FP8820513 ja", "FP8820513"),
    ('{"passport_number": "KM2209174"}', "KM2209174"),
    ("Maksoin Visa-kortilla 4440 6024 5812 2606, ja", "4440 6024 5812 2606"),
    ("Luottokortin numero 5876-6294-7477-9770 on suljettu.", "5876-6294-7477-9770"),
    ("Amex 3724 122454 56329 expires", "3724 122454 56329"), ("card_number=4115647113546297 x", "4115647113546297"),
    ("Pankkikortin numero on 4345769274569.", "4345769274569"), ("Y-tunnus 9628332-3, eräpäivä", "9628332-3"),
    ("y-tunnuksen 9501828-8 löydät", "9501828-8"), ('{"y_tunnus": "9434364-4"}', "9434364-4"),
    ("Business ID 9606796-2 must", "9606796-2"), ("Supplier VAT: 9398473-0", "9398473-0"),
    ("Kohteen IP-osoite on 10.1.2.3.", "10.1.2.3"), ("passin numero XR4417730", "XR4417730"),
    ("passissa lukee XR4417730", "XR4417730"), ("Passports: XR4417730", "XR4417730"),
    ("Mastercard 5876 6294 7477 9770 x", "5876 6294 7477 9770"), ("credit_card=4115647113546297", "4115647113546297"),
    ("two cards: 4115647113546297", "4115647113546297"),
])
def test_phase38_id_codes(text, code):
    assert kinds(text) == [("ID", code)]


@pytest.mark.parametrize("text", [
    "Päivitä versioon v1.2.3.4 heti.", "Asennettu versio 10.4.2.1 toimii.", "build version: 2.11.0.7 (stable)",
    "ver 4.3.2.1", "app_version=1.0.0.12", "osoitteet 0.0.0.0 ja 127.0.0.1", "OID 1.3.6.1.4.1.311 on",
    "luku 1.2.3.4.5", "10.0.0.256 ei ole osoite", "Lahjakortin tilausnumero 4117 5204 4910 6699 on vahvistettu.",
    "Seurantakoodi 4117520449106698 on lähetetty.", "Arkistotunnus 9518444-6 on tallessa.",
    "Y-tunnus 9512345-8 on väärin.", "Tuotekoodi AB1234567 on loppu.", "Tili on passiivinen, viite KL4410287.",
    "Kortti 4117-5204-49 on uusi.", "passinumero ABC1234567",
    "netmask 255.255.255.0", "reitti 0.1.2.3", "verkko 10.0.0.0/24", "release 1.2.3.4", "build 4.3.2.1",
    "chapter 2.1.3.4", "luku 2.1.3.4", "luvussa 2.1.3.4", "kohta 3.1.2.4", "kohdassa 3.1.2.4", "§ 2.1.3.4",
    "§2.1.3.4", "osiossa 1.1.2.3", "palvelin 192.0.2.10", "ip=198.51.100.7", "IP-osoite 203.0.113.42",
    "discard 4115647113546297", "postcard 4115647113546297", "cardio 4115647113546297",
    "visavuori 4115647113546297", "passion XR4417730", "passing XR4417730", "passive XR4417730",
    "passiivinen XR4417730",
])
def test_phase38_id_decoys(text):
    assert not [k for k in kinds(text) if k[0] == "ID"]


@pytest.mark.parametrize("text, code", [
    ("Seuraa @tuuli_ranta92 ja", "@tuuli_ranta92"), ("Kiitos (@revontuli_88).", "@revontuli_88"),
    ("Tilin @kettu.kuvaa julkaisut", "@kettu.kuvaa"), ("Tili on @SaimaaSeikkailija.", "@SaimaaSeikkailija"),
    ('{"user_handle": "@mökkiläinen_99"}', "@mökkiläinen_99"), ("user=@ab, ok", "@ab"),
    ("https://example.social/@kettu_77 ok", "@kettu_77"), ("Redditissä u/hiihtaja_92 kirjoitti", "u/hiihtaja_92"),
    ("Lähde: /u/sauna-filosofi", "u/sauna-filosofi"), ("Discordissa olen kuutamo_kettu#4821, lisää", "kuutamo_kettu#4821"),
    ("Discord: Pakkanen77#0912.", "Pakkanen77#0912"),
])
def test_phase38_handles(text, code):
    assert kinds(text) == [("ID", code)]


@pytest.mark.parametrize("text", [
    "Hei @here, palaveri", "@everyone ja @channel ja @All", "Asenna @types/node ja @scope/pkg", "@property\ndef x(self):",
    "    @pytest.fixture\n", "@app.route('/x')", "@Input() name: string", "@Override\npublic void run()",
    "@dataclass\nclass A:", "Kirjoita aino.lehto@yritys.fi", "x@kettu_77", "@kettu_77@example.social",
    "C# ja #1234 ja issue #123", "nolla/sovellus#4567", "Tavataan @12:30", "@a ei", "@font-face {",
    "src/u/utils.py", "reddit.com/u/kettu_77", "u/ab", "abc#12345", "ab#1234", "2024#1234",
    "u/---", "u/___", "u/1234", "@media screen {", "@import url(x.css);", "@param {string} nimi", "@lru_cache\ndef f():",
    "@Entity\nclass Asiakas:", "@nimi.setter\ndef nimi(self, v):", "ticket#1234 ja Tilaus#4821", "/u/data/file.txt",
])
def test_phase38_handle_decoys(text):
    assert not [k for k in kinds(text) if k[0] == "ID"]


def test_phase38_handle_canonical_is_lower_case():
    assert [(c.canonical, c.surface) for c in detect("Kysy @Kettu_Kuvaa")] == [("@kettu_kuvaa", "@Kettu_Kuvaa")]
