from app.pipeline.match import norm, title_matches


def test_norm_strips_diacritics_and_punctuation():
    assert norm("\u015etefan – \u0162ară!")  # cedilla forms, written escaped (repo gate) == "stefan tara"
    assert norm("Ștefan") == norm("\u015etefan")


def test_matches_wordpress_titles():
    assert title_matches("Smiley", "Melancolie", "Smiley &#8211; Melancolie")
    assert title_matches("JUNO", "Rana mea", "JUNO &#8211; Rana mea Versuri")


def test_rejects_other_song_of_same_artist():
    assert not title_matches("Smiley", "Melancolie", "Smiley &#8211; Oarecare")
    assert not title_matches("Smiley", "Melancolie", "Smiley &#8211; Melancolie de toamna")


def test_without_artist_compares_title_only():
    assert title_matches(None, "Melancolie", "Smiley – Melancolie")
    assert not title_matches(None, "Melancolie", "Smiley – Vals")
