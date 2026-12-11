"""Gendered words per language, for languages enabled from the Settings tab.

A language's words only count when the bio is written in it or the account's country
speaks it (see `guess_gender(..., languages=...)`): "kone" is a wife in Norwegian but a
machine in Finnish, "home" is a man in Catalan, "bean" a woman in Irish.

Self-descriptions only. Left out on purpose:
  - daughters/sons and boyfriends/girlfriends (parents and partners mention them)
  - colloquial partner words used about someone else (老公, 老婆, 남편)
  - very short or ambiguous words (Arabic أم also means "or", Thai แม่ starts "river")
English and the first markets (DE, NL, SV, FI, ES, DA, FR, CS) live in gender.py and
always count; this table adds the rest.

lang → (female words, male words)
"""

LEXICON: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    # --- Romance -------------------------------------------------------------------
    "it": (("mamma", "mammina", "madre", "donna", "ragazza", "moglie", "creatrice", "fotografa",
            "imprenditrice", "truccatrice"),
           ("papà", "babbo", "padre", "uomo", "marito", "creatore", "fotografo", "imprenditore")),
    "pt": (("mãe", "mamãe", "mamã", "mulher", "menina", "esposa", "criadora", "fotógrafa",
            "empreendedora", "blogueira", "influenciadora", "maquiadora"),
           ("pai", "papai", "homem", "marido", "criador", "empreendedor", "blogueiro", "influenciador",
            "maquiador")),
    "ro": (("mamă", "mămică", "soție", "femeie", "fată", "creatoare", "fotografă", "antreprenoare"),
           ("tată", "tătic", "soț", "bărbat")),
    "ca": (("mare de", "mama", "dona", "noia", "esposa", "creadora", "fotògrafa", "emprenedora"),
           ("pare de", "marit", "fotògraf", "emprenedor")),
    # --- Germanic / Nordic -------------------------------------------------------------
    "nb": (("mamma", "kvinne", "jente", "kone", "kona", "dame"),
           ("pappa", "mann", "ektemann", "gutt")),
    "is": (("mamma", "móðir", "kona", "stelpa", "eiginkona"),
           ("pabbi", "faðir", "maður", "eiginmaður")),
    "af": (("mamma", "moeder", "vrou", "meisie"), ("pappa", "vader", "eggenoot")),
    # --- Slavic --------------------------------------------------------------------------
    "pl": (("mama", "mamusia", "matka", "kobieta", "żona", "dziewczyna", "twórczyni", "blogerka",
            "influencerka", "fotografka", "przedsiębiorczyni", "makijażystka", "autorka"),
           ("tata", "tatuś", "ojciec", "mężczyzna", "mąż", "bloger")),
    "sk": (("mama", "mamička", "žena", "manželka", "dievča", "tvorkyňa", "blogerka", "influencerka",
            "fotografka", "podnikateľka"),
           ("otec", "ocko", "manžel", "muž", "podnikateľ")),
    "sl": (("mami", "mama", "žena", "punca", "ustvarjalka", "blogerka", "fotografinja", "podjetnica"),
           ("oče", "očka", "mož", "ustvarjalec", "podjetnik")),
    "hr": (("mama", "majka", "žena", "supruga", "djevojka", "blogerica", "influencerica", "kreatorica",
            "fotografkinja", "poduzetnica"),
           ("tata", "otac", "muž", "suprug", "poduzetnik")),
    "bs": (("mama", "majka", "žena", "supruga", "djevojka", "blogerica", "influencerica", "kreatorica",
            "preduzetnica"),
           ("tata", "otac", "muž", "suprug", "preduzetnik")),
    "sr": (("мама", "мајка", "жена", "супруга", "девојка", "блогерка", "mama", "majka", "žena",
            "supruga", "devojka", "blogerka", "preduzetnica"),
           ("тата", "отац", "муж", "супруг", "tata", "otac", "muž", "suprug", "preduzetnik")),
    "mk": (("мајка", "мама", "сопруга", "жена", "девојка", "блогерка"), ("татко", "сопруг", "маж")),
    "bg": (("майка", "мама", "съпруга", "жена", "момиче", "блогърка", "създателка"),
           ("татко", "баща", "съпруг", "мъж")),
    "ru": (("мама", "мамочка", "мать", "жена", "девушка", "супруга", "блогерша", "создательница",
            "предпринимательница", "визажистка"),
           ("папа", "отец", "муж", "мужчина", "супруг", "предприниматель")),
    "uk": (("мама", "матуся", "мати", "дружина", "жінка", "дівчина", "блогерка", "авторка",
            "фотографка", "підприємиця", "творчиня"),
           ("тато", "батько", "чоловік", "підприємець")),
    "be": (("мама", "маці", "жонка", "дзяўчына", "блогерка"), ("тата", "бацька", "муж")),
    # --- Baltic / Finno-Ugric ----------------------------------------------------------------
    "lt": (("mama", "motina", "žmona", "mergina", "kūrėja", "fotografė", "tinklaraštininkė"),
           ("tėtis", "tėvas", "vyras", "kūrėjas", "fotografas")),
    "lv": (("mamma", "māte", "sieva", "meitene", "veidotāja", "fotogrāfe", "blogere"),
           ("tētis", "tēvs", "vīrs", "veidotājs", "fotogrāfs")),
    "et": (("ema", "emme", "naine", "tüdruk"), ("issi", "mees")),
    "hu": (("anya", "anyuka", "anyuci", "feleség", "lány", "nő"), ("apa", "apuka", "férj", "férfi")),
    # --- Greek, Celtic, Basque, Albanian, Esperanto -------------------------------------
    "el": (("μαμά", "μητέρα", "γυναίκα", "κορίτσι"), ("μπαμπάς", "πατέρας", "άντρας")),
    "cy": (("mam", "gwraig", "merch"), ("tad", "gŵr")),
    "ga": (("máthair", "mamaí", "cailín"), ("athair", "daidí")),
    "eu": (("ama", "emaztea", "neska", "emakumea"), ("aita", "senarra", "gizona")),
    "sq": (("nënë", "mami", "grua", "vajzë", "bashkëshorte"), ("baba", "babi", "burrë", "bashkëshort")),
    "eo": (("patrino", "virino", "edzino", "knabino"), ("patro", "viro", "edzo")),
    # --- Turkic, Caucasus, Mongolian -----------------------------------------------------
    "tr": (("anne", "annesi", "kadın", "kız", "hanım"), ("baba", "babası", "erkek", "koca")),
    "az": (("ana", "qadın", "qız"), ("ata", "kişi", "oğlan")),
    "kk": (("ана", "анасы", "әйел", "қыз"), ("әке", "жігіт")),
    "mn": (("ээж", "эхнэр", "охин", "эмэгтэй"), ("аав", "эрэгтэй")),
    "ka": (("დედა", "ცოლი", "გოგო", "ქალი"), ("მამა", "ბიჭი", "კაცი")),
    "hy": (("մայր", "մամա", "կին", "աղջիկ"), ("հայր", "պապա", "տղա")),
    # --- Semitic, Iranian ------------------------------------------------------------------
    "ar": (("ماما", "زوجة", "امرأة", "فتاة", "صانعة محتوى", "مدونة"), ("بابا", "رجل", "صانع محتوى", "مدون")),
    "he": (("אמא", "אישה", "בחורה", "יוצרת", "צלמת", "בלוגרית"), ("אבא", "גבר", "יוצר", "צלם", "בלוגר")),
    "fa": (("مادر", "مامان", "دختر"), ("پدر", "بابا", "مرد")),
    "ur": (("ماں", "امی", "بیوی", "لڑکی", "عورت"), ("ابو", "والد", "لڑکا", "مرد")),
    # --- South Asian -------------------------------------------------------------------------
    "hi": (("माँ", "मम्मी", "पत्नी", "लड़की", "महिला"), ("पापा", "पिता", "लड़का", "पुरुष")),
    "mr": (("आई", "बायको", "मुलगी", "स्त्री"), ("बाबा", "वडील", "मुलगा", "पुरुष")),
    "bn": (("মেয়ে", "স্ত্রী", "মহিলা"), ("বাবা", "ছেলে", "পুরুষ")),
    "gu": (("મમ્મી", "માતા", "પત્ની", "છોકરી"), ("પપ્પા", "પિતા", "છોકરો")),
    "pa": (("ਮਾਂ", "ਮੰਮੀ", "ਪਤਨੀ", "ਕੁੜੀ"), ("ਪਾਪਾ", "ਪਿਤਾ", "ਮੁੰਡਾ")),
    "ta": (("அம்மா", "மனைவி", "பெண்"), ("அப்பா", "ஆண்")),
    "te": (("అమ్మ", "భార్య", "అమ్మాయి"), ("నాన్న", "అబ్బాయి")),
    # --- East / Southeast Asian (no spaces: matched as substrings, see SUBSTRING) ---
    "zh": (("妈妈", "宝妈", "寶媽", "媽媽", "女孩", "女生", "女性", "主妇", "主婦"),
           ("爸爸", "宝爸", "寶爸", "男生", "男性")),
    "ja": (("ママ", "主婦", "女子", "女性"), ("パパ", "男子", "男性")),
    "ko": (("엄마", "주부", "여자", "아내"), ("아빠", "남자")),
    "th": (("ผู้หญิง", "ภรรยา", "คุณแม่"), ("ผู้ชาย", "คุณพ่อ")),
    "vi": (("mẹ", "vợ", "phụ nữ", "mẹ bỉm", "cô gái"), ("bố", "đàn ông", "chàng trai")),
    "id": (("ibu", "istri", "wanita", "perempuan", "cewek", "bunda"), ("ayah", "bapak", "suami", "pria", "cowok")),
    "ms": (("ibu", "isteri", "wanita", "perempuan"), ("ayah", "bapa", "suami", "lelaki")),
    "tl": (("nanay", "babae", "dalaga", "mommy"), ("tatay", "lalaki", "binata")),
    # --- African ----------------------------------------------------------------------------
    "sw": (("mama", "mke", "msichana"), ("baba", "mwanaume")),
    "so": (("hooyo", "gabar"), ("aabbe",)),
    "yo": (("ìyá", "iya", "obìnrin", "obinrin"), ("bàbá", "ọkùnrin", "okunrin")),
    "zu": (("umama", "umfazi", "intombazane"), ("ubaba", "indoda")),
    "xh": (("umama", "umfazi", "intombi"), ("utata", "indoda")),
    "st": (("mme", "mosadi", "ngwanana"), ("ntate", "monna")),
    "tn": (("mme", "mosadi"), ("rre", "monna")),
    "ts": (("manana", "wansati"), ("tatana", "wanuna")),
    "sn": (("amai", "mukadzi", "musikana"), ("murume", "mukomana")),
    "lg": (("maama", "omukyala", "omuwala"), ("taata", "omusajja", "omulenzi")),
    "mi": (("whaea", "wahine", "kōtiro"), ("tāne",)),
}

# Scripts written without spaces between words: match anywhere.
SUBSTRING = {"zh", "ja", "ko", "th"}

# Surnames that carry gender. (language, female ending, male ending or None), applied to the
# last word of a display name of two or more words.
SURNAMES = {
    "cs": (r"ová", None),
    "sk": (r"ová", None),
    "pl": (r"(?:ska|cka|dzka)", r"(?:ski|cki|dzki)"),
    "ru": (r"(?:ova|eva|ina|aya|ова|ева|ина|ая)", r"(?:ov|ev|ов|ев)"),
    "uk": (r"(?:ova|eva|ова|ева)", r"(?:ov|ev|ов|ев)"),
    "bg": (r"(?:ova|eva|ова|ева)", r"(?:ov|ev|ов|ев)"),
    "be": (r"(?:ava|ова|ава)", r"(?:au|ов|аў)"),
    "mk": (r"(?:ova|eva|ова|ева)", r"(?:ov|ev|ов|ев)"),
    "lt": (r"(?:ienė|aitė|ytė|utė|ūtė)", None),
    "lv": (r"iete", None),
    "is": (r"dóttir", r"son"),
    "el": (r"(?:ou|ου)", None),
}
