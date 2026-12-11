"""Gendered words per language, gendered surnames, and the per-country name dictionary."""
import pytest

from biofilter.core.gender import FEMALE, MALE, UNKNOWN, guess_gender
from biofilter.core.gender_lexicon import LEXICON, SUBSTRING
from biofilter.core.links import INSTAGRAM
from biofilter.enrich.names import name_gender
from biofilter.models import Profile


def g(bio, langs, name="", username="x.ugc", country="", names=None):
    return guess_gender(Profile(INSTAGRAM, username, name, bio), names, country, langs).label


@pytest.mark.parametrize("lang, bio, label", [
    ("it", "Creatrice di contenuti UGC, mamma di due bimbi", FEMALE),
    ("it", "Papà e fotografo, UGC per brand outdoor", MALE),
    ("pt", "Criadora de conteúdo UGC | mãe de 2", FEMALE),
    ("pt", "Pai, criador de conteúdo UGC", MALE),
    ("pl", "Twórczyni UGC, mama dwójki dzieci", FEMALE),
    ("pl", "Tata i mąż, UGC dla marek sportowych", MALE),
    ("ro", "Creatoare de conținut UGC, mamă", FEMALE),
    ("hu", "UGC tartalomkészítő, anyuka és feleség", FEMALE),
    ("hu", "UGC tartalomkészítő, apuka", MALE),
    ("hr", "UGC kreatorica i mama", FEMALE),
    ("ru", "UGC блогерша, мама двоих детей", FEMALE),
    ("ru", "Папа, UGC для брендов", MALE),
    ("uk", "UGC авторка, матуся", FEMALE),
    ("tr", "UGC içerik üreticisi, anne ve kadın girişimci", FEMALE),
    ("tr", "Baba, UGC içerik üreticisi", MALE),
    ("el", "UGC δημιουργός, μαμά δύο παιδιών", FEMALE),
    ("he", "יוצרת תוכן UGC ואמא", FEMALE),
    ("ar", "صانعة محتوى UGC وأم لطفلين ماما", FEMALE),
    ("ar", "صانع محتوى UGC", MALE),
    ("zh", "UGC内容创作者｜宝妈一枚", FEMALE),
    ("ja", "UGCクリエイター｜2児のママ", FEMALE),
    ("ko", "UGC 크리에이터 | 두 아이 엄마", FEMALE),
    ("vi", "Nhà sáng tạo UGC, mẹ bỉm sữa", FEMALE),
    ("id", "UGC creator, ibu dua anak", FEMALE),
    ("nb", "UGC-skaper, mamma og kone", FEMALE),
    ("lt", "UGC kūrėja ir mama", FEMALE),
])
def test_words_by_language(lang, bio, label):
    assert g(bio, [lang]) == label


def test_words_only_count_in_their_language():
    # "kone" is a wife in Norwegian, a machine in Finnish
    assert g("UGC sisältöä, kone ja kahvi", ["fi"]) == UNKNOWN
    assert g("UGC-skaper, kone og mamma", ["nb"]) == FEMALE
    # Italian words don't count in a German bio
    assert g("UGC Creator, Donna Kebab Fan", ["de"]) == UNKNOWN


def test_no_language_context_keeps_old_behaviour():
    assert g("Creatrice di contenuti UGC", []) == UNKNOWN
    assert g("UGC creator, mom of two", []) == FEMALE


@pytest.mark.parametrize("name, langs, label", [
    ("Tereza Nováková", ["cs"], FEMALE),
    ("Zuzana Kováčová", ["sk"], FEMALE),
    ("Anna Kowalska", ["pl"], FEMALE),
    ("Olga Petrova", ["ru"], FEMALE),
    ("Guðrún Jónsdóttir", ["is"], FEMALE),
    ("Rūta Kazlauskienė", ["lt"], FEMALE),
    ("Eleni Papadopoulou", ["el"], FEMALE),
    ("Novák Studio", ["de"], UNKNOWN),      # surname rules only in their language
    ("Kowalska", ["pl"], UNKNOWN),           # one word: could be a brand
])
def test_gendered_surnames(name, langs, label):
    assert g("UGC creator", langs, name=name) == label


def test_male_surname_alone_is_not_enough():
    assert g("UGC creator", ["pl"], name="Studio Kowalski") == UNKNOWN
    assert g("UGC creator", ["pl"], name="Jan Kowalski", names=name_gender, country="PL") == MALE


def test_names_with_non_ascii_letters_are_split_correctly():
    assert g("UGC", ["pl"], name="Małgorzata | UGC", names=name_gender, country="PL") == FEMALE
    assert g("UGC", ["is"], name="Þórdís Ósk", names=name_gender, country="IS") == FEMALE


@pytest.mark.parametrize("first, country", [("Giulia", "IT"), ("Małgorzata", "PL"), ("Ilona", "HU"),
                                            ("Aylin", "TR"), ("Ioana", "RO"), ("Mariana", "BR")])
def test_name_dictionary_covers_new_countries(first, country):
    assert name_gender(first, country) == FEMALE


def test_lexicon_is_well_formed():
    for lang, (female, male) in LEXICON.items():
        assert len(lang) == 2 and female, lang
        assert not set(female) & set(male), lang
        if lang not in SUBSTRING:
            assert all(len(w) >= 2 for w in female + male), lang


def test_fancy_unicode_fonts_are_read_as_plain_letters():
    assert g("Zurich lifestyle", [], name="𝑳𝒐𝒓𝒆𝒏𝒂 | Zurich", names=name_gender, country="CH") == FEMALE
    assert g("𝓶𝓸𝓶 of two, UGC", []) == FEMALE


def test_keyword_in_fancy_font_still_matches():
    from biofilter.core.match import matched_fields
    assert matched_fields(Profile(INSTAGRAM, "lena.x", "𝐔𝐆𝐂 Creator Lena", "bio"), ["UGC"]) == ["name"]
    assert matched_fields(Profile(INSTAGRAM, "lena.x", "Lena", "𝓤𝓖𝓒 for brands"), ["UGC"]) == ["bio"]
