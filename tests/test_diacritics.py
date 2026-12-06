from app.pipeline.diacritics import fix_text


def test_mojibake_is_repaired():
    assert fix_text("Ã®mi place")[0] == "îmi place"


def test_cedilla_and_tilde_forms_become_comma_and_breve():
    # cedilla and a-tilde written escaped: the repo gate forbids them in source
    assert fix_text("\u015fi \u0163ara s\u00e3 vin\u0103")[0] == "și țara să vină"


def test_missing_diacritics_are_restored():
    assert fix_text("Esti tot ce mai am") == ("Ești tot ce mai am", True)
    assert fix_text("Stiu ca vei pleca si ma doare")[0] == "Știu ca vei pleca și mă doare"


def test_case_is_kept():
    assert fix_text("ESTI")[0] == "EȘTI"
    assert fix_text("Si atunci")[0] == "Și atunci"


def test_ambiguous_words_are_left_alone():
    assert fix_text("fata viata tara inima ca")[0] == "fata viata tara inima ca"


def test_text_that_already_has_diacritics_is_not_restored():
    text = "Știu că ești aici si"
    assert fix_text(text) == (text, False)


def test_english_lines_are_left_alone():
    assert fix_text("I love you so much\nin the night") == ("I love you so much\nin the night", False)


def test_structure_and_punctuation_are_kept():
    assert fix_text("Esti tu?\n\nSi eu, iti spun!")[0] == "Ești tu?\n\nȘi eu, îți spun!"


def test_english_song_without_stopwords_on_a_line_is_left_alone():
    text = "Pain\nIn darkness\nSecond chances\nBeliever"
    assert fix_text(text) == (text, False)


def test_clean_correct_lyrics_are_returned_untouched():
    # Cererea proprietarului: versurile deja corecte se sanitizează, dar nu se corectează nimic.
    text = (
        "Ăsta-i cântecul de-acasă, „dragă” — îți spun\n"
        "\n"
        "ÎNTR-O ZI ȘTIU CĂ VOI ÎNȚELEGE\n"
        "Țara mea, pâine și sare; ce-a fost și ce-ți rămâne"
    )
    assert fix_text(text) == (text, False)
