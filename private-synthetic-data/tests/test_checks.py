from private_synthetic_data.checks import DuplicateFilter, SeedIndex, name_or_code_candidates, personal_data_kinds


def test_overlap_is_share_of_4grams_found_in_seeds():
    index = SeedIndex(["the quick brown fox jumps over the lazy dog"])
    assert index.overlap("the quick brown fox runs away") == 1 / 3
    assert index.overlap("nothing in common here at all") == 0.0


def test_long_span_copy_detected_inside_longer_text():
    index = SeedIndex(["please cancel my order because it arrived broken and late"])
    assert index.copies_long_span("Hello, please cancel my order because it arrived broken and late, thanks")
    assert not index.copies_long_span("please cancel my order, it was late")


def test_rare_tokens_are_names_and_codes_seen_once():
    index = SeedIndex(["Order 88231 from the Bellagio store", "I ordered from the store twice"])
    assert index.leaked_rare_tokens("my order 88231 is late") == 1
    assert index.leaked_rare_tokens("bellagio again") == 1
    assert index.leaked_rare_tokens("the store is closed") == 0


def test_sentence_start_and_common_words_are_not_names():
    seeds = [
        "My card will expire soon, When do I need to order a new one?",
        "I paid last Saturday. What happened to my money?",
        "When will I get it? Now I am worried.",
        "what is going on with my account",
    ]
    index = SeedIndex(seeds)
    assert index.rare_seed_tokens == set()
    assert name_or_code_candidates("I spoke with Giulia at the Milano branch.") == {"giulia", "milano"}
    assert name_or_code_candidates("Hello. Where is my card?") == set()


def test_capitalised_word_also_used_lowercase_is_not_a_name():
    index = SeedIndex(["I want a Visa card", "is a visa accepted abroad"])
    assert "visa" not in index.rare_seed_tokens


def test_personal_data_patterns():
    assert personal_data_kinds("write to a.b@c.it") == ["email"]
    assert "phone" in personal_data_kinds("call +39 333 123 4567")
    assert "iban" in personal_data_kinds("IBAN IT60 X054 2811 1010 0000 0123 456")
    assert personal_data_kinds("my order arrived in 3 days") == []


def test_near_duplicates_by_similarity():
    filter_ = DuplicateFilter(threshold=0.6)
    filter_.add("the app crashes when I open settings")
    assert filter_.is_duplicate("The app crashes when I open settings!")
    assert filter_.is_duplicate("the app crashes when I open the settings")
    assert not filter_.is_duplicate("payments fail with an unknown error")


def test_near_duplicate_threshold_is_configurable():
    strict = DuplicateFilter(threshold=0.95)
    strict.add("the app crashes when I open settings")
    assert not strict.is_duplicate("the app crashes when I open the settings")
