"""Quality and leakage checks on synthetic examples. Pure Python, no model involved."""

import re
import unicodedata

WORD = re.compile(r"\w+", re.UNICODE)
SENTENCE_END = re.compile(r"[.!?:;\n]\s*$")
PERSONAL_DATA = {
    "email": re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    "url": re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE),
    "iban": re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}\b"),
    "card_number": re.compile(r"\b(?:\d[ -]?){13,19}\b"),
    "phone": re.compile(r"(?<!\w)\+?\d[\d ./-]{7,}\d(?!\w)"),
}

# Common words that are never treated as names, even when capitalised mid-sentence (English and Italian)
COMMON_WORDS = set(
    """
    a about above after again against all also am an and any are as at be because been before being below between
    both but by can cannot could did do does doing down during each few for from further had has have having he her
    here hers him his how i if in into is it its just me more most my no nor not now of off on once only or other our
    out over own same she should so some such than that the their them then there these they this those through to
    too under until up very was we were what when where which while who whom why will with would you your yours
    please thanks thank hello hi hey yes ok okay sorry still already yet soon today tomorrow yesterday tonight week
    month year day hour minute time new old good bad last next first second help need want get got know see make
    card cards account bank payment money app phone online store shop order refund fee fees charge transfer
    monday tuesday wednesday thursday friday saturday sunday january february march april may june july august
    september october november december
    il lo la i gli le un uno una di da in con su per tra fra e o ma se che chi cui non come dove quando perché
    anche ancora già mai sempre oggi ieri domani io tu lui lei noi voi loro mio mia tuo tua suo sua nostro vostro
    è sono ho hai ha abbiamo avete hanno era essere avere fare buongiorno buonasera salve grazie ciao
    lunedì martedì mercoledì giovedì venerdì sabato domenica gennaio febbraio marzo aprile maggio giugno luglio
    agosto settembre ottobre novembre dicembre
    """.split()
)


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    return " ".join(WORD.findall(text))


def words(text: str) -> list[str]:
    return normalize(text).split()


def ngrams(tokens: list[str], n: int) -> set[tuple[str, ...]]:
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def char_shingles(text: str, n: int = 4) -> set[str]:
    key = normalize(text)
    return {key[i : i + n] for i in range(max(1, len(key) - n + 1))}


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def personal_data_kinds(text: str) -> list[str]:
    """Kinds of personal data found by pattern (email, phone, IBAN, card number, URL)."""
    return [kind for kind, pattern in PERSONAL_DATA.items() if pattern.search(text)]


def name_or_code_candidates(text: str) -> set[str]:
    """Tokens that look like a name or a code: words with digits (4+ chars, mixed with letters or long numbers),
    or capitalised words that are not acronyms, not at the start of a sentence and not common words."""
    found = set()
    for match in WORD.finditer(text):
        token = match.group()
        lower = token.lower()
        if lower in COMMON_WORDS or len(token) < 3:
            continue
        if any(ch.isdigit() for ch in token):
            if len(token) >= 4:
                found.add(lower)
            continue
        at_sentence_start = match.start() == 0 or bool(SENTENCE_END.search(text[: match.start()]))
        # All-caps words without digits are usually acronyms (PDF, UK, ATM), not names
        if token[:1].isupper() and not token.isupper() and not at_sentence_start:
            found.add(lower)
    return found


class SeedIndex:
    """N-gram index of the seeds, used to measure how much a synthetic example copies them."""

    def __init__(self, seed_texts: list[str], short_n: int = 4, long_n: int = 8) -> None:
        self.short_n = short_n
        self.long_n = long_n
        self.normalized = {normalize(text) for text in seed_texts}
        self.short: set[tuple[str, ...]] = set()
        self.long: set[tuple[str, ...]] = set()
        for text in seed_texts:
            tokens = words(text)
            self.short |= ngrams(tokens, short_n)
            self.long |= ngrams(tokens, long_n)
        self.rare_seed_tokens = self._rare_tokens(seed_texts)

    @staticmethod
    def _rare_tokens(seed_texts: list[str]) -> set[str]:
        """Names and codes that appear in a single seed and never as an ordinary lowercase word in any seed."""
        lowercase_words: set[str] = set()
        seed_count: dict[str, int] = {}
        for text in seed_texts:
            lowercase_words |= {m.group() for m in WORD.finditer(text) if m.group().islower()}
            for token in name_or_code_candidates(text):
                seed_count[token] = seed_count.get(token, 0) + 1
        return {
            token
            for token, count in seed_count.items()
            if count == 1 and (token not in lowercase_words or any(ch.isdigit() for ch in token))
        }

    def overlap(self, text: str) -> float:
        """Share of the example's word 4-grams that also appear in some seed (0 = none, 1 = all)."""
        grams = ngrams(words(text), self.short_n)
        if not grams:
            return 0.0
        return len(grams & self.short) / len(grams)

    def copies_long_span(self, text: str) -> bool:
        """True if the example repeats a run of 8 or more consecutive words from a seed, or a whole seed."""
        if normalize(text) in self.normalized:
            return True
        return bool(ngrams(words(text), self.long_n) & self.long)

    def leaked_rare_tokens(self, text: str) -> int:
        """How many seed-specific names or codes reappear in the example."""
        return len(set(words(text)) & self.rare_seed_tokens)


class DuplicateFilter:
    """Rejects exact duplicates and near duplicates of anything already accepted, across all labels.

    Two examples are near duplicates when the Jaccard similarity of their character 4-grams is at least threshold."""

    def __init__(self, threshold: float = 0.6) -> None:
        self.threshold = threshold
        self.seen_texts: set[str] = set()
        self.seen_shingles: list[set[str]] = []
        self.index: dict[str, list[int]] = {}

    def is_duplicate(self, text: str) -> bool:
        key = normalize(text)
        if key in self.seen_texts:
            return True
        shingles = char_shingles(text)
        candidates: set[int] = set()
        for shingle in shingles:
            candidates.update(self.index.get(shingle, ()))
        return any(jaccard(shingles, self.seen_shingles[i]) >= self.threshold for i in candidates)

    def add(self, text: str) -> None:
        self.seen_texts.add(normalize(text))
        shingles = char_shingles(text)
        position = len(self.seen_shingles)
        self.seen_shingles.append(shingles)
        for shingle in shingles:
            self.index.setdefault(shingle, []).append(position)
