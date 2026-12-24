"""The nine checks of skill-audit.

Each check reads only the SKILL.md text and (through SkillSource) the folder
listing / sibling files. Nothing here writes to disk, runs the skill or touches
the network.
"""

from __future__ import annotations

import posixpath
import re
from typing import Optional

from .model import (
    FAIL,
    PASS,
    WARN,
    CheckResult,
    Finding,
    SkillSource,
)
from .parse import ParsedSkill

DESCRIPTION_SOFT_LIMIT = 150  # median measured on mattpocock/skills (125 chars)
DESCRIPTION_SPEC_LIMIT = 1024
BODY_WARN_LINES = 150  # body_lines median measured on mattpocock/skills is 69 (file lines: 76)
BODY_FAIL_LINES = 500  # documented ceiling
BODY_IMPERATIVE_CHECK_LINES = 80  # only long bodies get the imperative warning
SUPPORT_PREFIXES = ("references/", "reference/", "scripts/", "assets/", "templates/", "examples/")
NAME_MAX_CHARS = 64

WHEN_RE = re.compile(r"\b(when|whenever|quando|ogni volta che|use (?:it |this )?for|usa(?:lo)? per)\b", re.IGNORECASE)
QUOTED_RE = re.compile(r"[\"“'][^\"”'\n]{2,}[\"”']")
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
EFFECTFUL_RE = re.compile(r"\b(deploy|deploys|commit|commits|push|pushes|publish|publishes|merge|merges)\b", re.IGNORECASE)
SECRET_RE = re.compile(
    r"(sk-or-v1-[A-Za-z0-9]{16,}"
    r"|sk-ant-[A-Za-z0-9\-_]{16,}"
    r"|sk-[A-Za-z0-9]{20,}"
    r"|ghp_[A-Za-z0-9]{20,}"
    r"|github_pat_[A-Za-z0-9_]{20,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----)"
)
MARKDOWN_LINK_RE = re.compile(r"\[[^\]\n]*\]\(\s*([^)\s]+)\s*\)")
BACKTICK_PATH_RE = re.compile(r"`([^`\n]+\.md)`")
SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
WINDOWS_PATH_RE = re.compile(r"^[A-Za-z]:[\\/]")
HEADING_RE = re.compile(r"^(#{1,6})\s+\S")
LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+\S")
ITEM_PREFIX_RE = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+")
NUMBERED_RE = re.compile(r"^\s*\d+\.\s+\S")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
EXAMPLE_HEADING_RE = re.compile(r"^(#{1,6})\s+(example|examples|esempio|esempi|expected output|output atteso|example output)\b", re.IGNORECASE)
EXAMPLE_LINE_RE = re.compile(r"(expected output|output atteso|risultato atteso|esempio di output)", re.IGNORECASE)

IMPERATIVE_VERBS = {
    # English
    "read", "run", "check", "write", "use", "ask", "open", "create", "add", "keep",
    "do", "don't", "never", "always", "start", "stop", "first", "then", "next",
    "call", "return", "send", "put", "move", "delete", "remove", "copy", "list",
    "show", "search", "find", "choose", "pick", "split", "apply", "follow", "ensure",
    "verify", "test", "build", "fix", "review", "update", "set", "make", "give",
    "explain", "invite", "propose", "prefer", "avoid", "record", "report", "summarise",
    "summarize", "compare", "extract", "draft", "edit", "load", "name", "state",
    # Italian
    "leggi", "esegui", "controlla", "scrivi", "usa", "chiedi", "apri", "crea",
    "aggiungi", "tieni", "inizia", "ferma", "poi", "chiama", "restituisci", "invia",
    "metti", "sposta", "cancella", "rimuovi", "copia", "elenca", "mostra", "cerca",
    "scegli", "dividi", "applica", "segui", "verifica", "prova", "correggi", "aggiorna",
    "imposta", "fai", "spiega", "proponi", "evita", "registra", "riporta", "confronta",
}


def estimate_tokens(text: str) -> int:
    """Rough estimate (chars / 4), stated as an estimate everywhere it appears."""
    return round(len(text) / 4) if text else 0


def _finish(check: str, findings: list[Finding]) -> CheckResult:
    if not findings:
        findings = [Finding(check, PASS, "ok")]
    return CheckResult(check, findings)


def _markdown_lines(body: str) -> tuple[list[str], list[str]]:
    """Return (non-fenced lines, fenced blocks content)."""
    prose: list[str] = []
    fenced: list[str] = []
    inside = False
    current: list[str] = []
    for line in body.splitlines():
        if FENCE_RE.match(line):
            if inside:
                fenced.append("\n".join(current))
                current = []
            inside = not inside
            continue
        if inside:
            current.append(line)
        else:
            prose.append(line)
    if current:
        fenced.append("\n".join(current))
    return prose, fenced


def _paragraphs(prose: list[str]) -> list[str]:
    paragraphs: list[str] = []
    current: list[str] = []
    for line in prose:
        stripped = line.strip()
        if not stripped or HEADING_RE.match(line) or LIST_ITEM_RE.match(line):
            if current:
                paragraphs.append(" ".join(current))
                current = []
            continue
        current.append(stripped)
    if current:
        paragraphs.append(" ".join(current))
    return paragraphs


def check_frontmatter(parsed: ParsedSkill) -> CheckResult:
    findings: list[Finding] = []
    if parsed.error and parsed.frontmatter is None:
        message = parsed.error
        if "deve aprire" in message or "non chiuso" in message:
            findings.append(Finding("frontmatter", FAIL, message))
        else:
            findings.append(Finding("frontmatter", FAIL, f"frontmatter non valido: {message}"))
        return _finish("frontmatter", findings)
    fm = parsed.frontmatter or {}
    if not str(fm.get("name", "")).strip():
        findings.append(Finding("frontmatter", FAIL, "chiave name assente nel frontmatter"))
    if not str(fm.get("description", "")).strip():
        findings.append(Finding("frontmatter", FAIL, "chiave description assente nel frontmatter"))
    return _finish("frontmatter", findings)


def check_name(parsed: ParsedSkill, source: SkillSource) -> CheckResult:
    findings: list[Finding] = []
    fm = parsed.frontmatter or {}
    raw = fm.get("name")
    if raw is None or not str(raw).strip():
        findings.append(Finding("name", FAIL, "name assente"))
    else:
        name = str(raw).strip()
        if len(name) > NAME_MAX_CHARS:
            findings.append(Finding("name", FAIL, f"name di {len(name)} caratteri: massimo {NAME_MAX_CHARS}"))
        if not NAME_RE.match(name):
            findings.append(Finding("name", FAIL, f"name '{name}': solo minuscole, numeri e trattini"))
        if source.dir_name and name != source.dir_name:
            findings.append(Finding("name", WARN, f"name '{name}' diverso dalla cartella '{source.dir_name}'"))
    return _finish("name", findings)


def _when_position(description: str) -> Optional[int]:
    matches = [m.start() for m in WHEN_RE.finditer(description)]
    matches += [m.start() for m in QUOTED_RE.finditer(description)]
    return min(matches) if matches else None


def check_description(parsed: ParsedSkill) -> CheckResult:
    findings: list[Finding] = []
    fm = parsed.frontmatter or {}
    raw = fm.get("description")
    if raw is None or not str(raw).strip():
        findings.append(Finding("description", FAIL, "description assente o vuota: la skill non può attivarsi"))
        return _finish("description", findings)
    description = " ".join(str(raw).split())
    length = len(description)
    if length > DESCRIPTION_SPEC_LIMIT:
        findings.append(Finding("description", FAIL, f"description di {length} caratteri: tetto {DESCRIPTION_SPEC_LIMIT}"))
    elif length > DESCRIPTION_SOFT_LIMIT:
        findings.append(
            Finding("description", WARN, f"description di {length} caratteri: oltre i ~{DESCRIPTION_SOFT_LIMIT} consigliati")
        )
    position = _when_position(description)
    user_invoked = bool(fm.get("disable-model-invocation"))
    if position is None:
        if not user_invoked:
            findings.append(Finding("description", WARN, "nessuna clausola che dica quando usarla (use when / quando / trigger fra virgolette)"))
    elif position >= 100 and not user_invoked:
        findings.append(Finding("description", WARN, "la clausola quando compare dopo i primi 100 caratteri: mettilo in testa"))
    return _finish("description", findings)


def check_body(parsed: ParsedSkill) -> CheckResult:
    findings: list[Finding] = []
    body_lines = len(parsed.body.strip().splitlines()) if parsed.body.strip() else 0
    tokens = estimate_tokens(parsed.body)
    if body_lines == 0:
        findings.append(Finding("body", FAIL, "corpo vuoto: nessuna procedura"))
    elif body_lines > BODY_FAIL_LINES:
        findings.append(Finding("body", FAIL, f"corpo di {body_lines} righe (~{tokens} token): oltre {BODY_FAIL_LINES}"))
    elif body_lines > BODY_WARN_LINES:
        findings.append(Finding("body", WARN, f"corpo di {body_lines} righe (~{tokens} token): oltre {BODY_WARN_LINES}, sposta il dettaglio fuori"))
    return _finish("body", findings)


def check_structure(parsed: ParsedSkill) -> CheckResult:
    findings: list[Finding] = []
    body = parsed.body
    if not body.strip():
        return _finish("structure", findings)

    prose, fenced = _markdown_lines(body)
    headings = [line for line in prose if HEADING_RE.match(line)]
    list_items = [line for line in prose if LIST_ITEM_RE.match(line)]
    numbered = [line for line in prose if NUMBERED_RE.match(line)]

    if not headings:
        findings.append(Finding("structure", WARN, "nessun titolo: una SKILL.md si legge a salti"))
    if not list_items:
        findings.append(Finding("structure", WARN, "nessun elenco né passi numerati: la procedura non è scalettata"))

    if list_items:
        first_words = []
        for item in list_items:
            text = ITEM_PREFIX_RE.sub("", item).strip()
            if text:
                word = text.split()[0].strip(".,:;").lower()
                first_words.append(word)
        if first_words:
            imperative = sum(1 for w in first_words if w in IMPERATIVE_VERBS)
            ratio = imperative / len(first_words)
            body_lines = len(parsed.body.strip().splitlines())
            if ratio < 0.2 and body_lines > BODY_IMPERATIVE_CHECK_LINES:
                findings.append(
                    Finding("structure", WARN, f"solo {imperative}/{len(first_words)} voci iniziano con un verbo all'imperativo")
                )

    long_paragraphs = []
    for paragraph in _paragraphs(prose):
        if len(paragraph.split()) >= 70 and not paragraph.lstrip().startswith(">"):
            long_paragraphs.append(len(paragraph.split()))
    if long_paragraphs:
        findings.append(
            Finding("structure", WARN, f"{len(long_paragraphs)} paragrafo/i di racconto (fino a {max(long_paragraphs)} parole): spiega il perché invece di istruire")
        )
    return _finish("structure", findings)


def collect_local_links(body: str) -> list[str]:
    """Relative .md paths the body points to (markdown links and backticked paths)."""
    targets: list[str] = []
    for match in MARKDOWN_LINK_RE.finditer(body):
        target = match.group(1).strip("<>")
        if target.startswith("#") or target.startswith("//"):
            continue
        if SCHEME_RE.match(target) and not WINDOWS_PATH_RE.match(target):
            continue
        clean = target.split("#", 1)[0].split("?", 1)[0]
        if clean.lower().endswith(".md"):
            targets.append(clean)
    for match in BACKTICK_PATH_RE.finditer(body):
        target = match.group(1).strip()
        if target.startswith("~") or "*" in target:
            continue
        if SCHEME_RE.match(target) and not WINDOWS_PATH_RE.match(target):
            continue
        if "/" not in target and "\\" not in target:
            # bare file names in backticks (GLOSSARY.md, CLAUDE.md) point at the
            # user's project, not at a file shipped with the skill
            continue
        targets.append(target)
    seen: list[str] = []
    for item in targets:
        if item not in seen:
            seen.append(item)
    return seen


def check_support(parsed: ParsedSkill, source: SkillSource) -> CheckResult:
    findings: list[Finding] = []
    listing = set(source.listing)
    links = collect_local_links(parsed.body)

    has_references = any(path == "references" or path.startswith("references/") for path in listing)
    body_lines = len(parsed.body.strip().splitlines()) if parsed.body.strip() else 0
    if body_lines > BODY_FAIL_LINES and not has_references and not links:
        findings.append(
            Finding("support", FAIL, f"corpo di {body_lines} righe senza references/ né file .md affiancati linkati")
        )

    for target in links:
        if target.startswith("/") or target.startswith("\\") or re.match(r"^[A-Za-z]:[\\/]", target):
            findings.append(Finding("support", FAIL, f"percorso assoluto o Windows in un link: {target}"))
            continue
        if "\\" in target:
            findings.append(Finding("support", FAIL, f"percorso Windows in un link: {target}"))
            continue
        if any(marker in target for marker in "<>{}"):
            # placeholder paths (<feature-slug>, {lang}): not a file reference
            continue
        normalized = posixpath.normpath(target)
        if normalized.startswith(".."):
            findings.append(Finding("support", WARN, f"link che esce dalla cartella della skill: {target}"))
            continue
        if listing and normalized not in listing:
            if normalized.startswith(SUPPORT_PREFIXES):
                findings.append(Finding("support", FAIL, f"link locale che non esiste: {target}"))
            else:
                findings.append(
                    Finding("support", WARN, f"link locale non trovato nella cartella: {target} (se è un file del progetto, ignoralo)")
                )
    return _finish("support", findings)


def check_invocation(parsed: ParsedSkill) -> CheckResult:
    findings: list[Finding] = []
    fm = parsed.frontmatter or {}
    description = str(fm.get("description") or "")
    body = parsed.body

    effectful = EFFECTFUL_RE.findall(description)
    if effectful and "disable-model-invocation" not in fm:
        verbs = ", ".join(sorted({v.lower() for v in effectful}))
        findings.append(
            Finding("invocation", WARN, f"la description nomina azioni con effetti ({verbs}) senza disable-model-invocation")
        )
    if "scripts/" in body and "allowed-tools" not in fm:
        findings.append(Finding("invocation", WARN, "il corpo cita scripts/ ma il frontmatter non dichiara allowed-tools"))
    return _finish("invocation", findings)


def _sentences(text: str) -> set[str]:
    found: set[str] = set()
    for chunk in re.split(r"(?<=[.!?])\s+|\n+", text):
        normalized = " ".join(chunk.split()).lower()
        if len(normalized) >= 40:
            found.add(normalized)
    return found


def check_hygiene(parsed: ParsedSkill, source: SkillSource) -> CheckResult:
    findings: list[Finding] = []
    if SECRET_RE.search(source.main_text):
        findings.append(Finding("hygiene", FAIL, "segreto sospetto nel file (chiave API o chiave privata): rimuovilo prima di condividere"))

    body_sentences = _sentences(parsed.body)
    for sibling in ("README.md", "CLAUDE.md"):
        content = source.read_text(sibling)
        if not content:
            continue
        shared = body_sentences & _sentences(content)
        if shared:
            findings.append(
                Finding("hygiene", WARN, f"{len(shared)} frase/i identiche a {sibling}: la skill ripete un documento vicino")
            )
    return _finish("hygiene", findings)


def check_examples(parsed: ParsedSkill) -> CheckResult:
    findings: list[Finding] = []
    body = parsed.body
    if not body.strip():
        return _finish("examples", findings)
    prose, fenced = _markdown_lines(body)
    has_heading = any(EXAMPLE_HEADING_RE.match(line) for line in prose)
    has_line = any(EXAMPLE_LINE_RE.search(line) for line in prose)
    has_output_block = any("output" in block.lower() or "risultato" in block.lower() for block in fenced)
    if not (has_heading or has_line or has_output_block):
        findings.append(Finding("examples", WARN, "nessun esempio né blocco di output atteso: l'agente deve indovinare il formato"))
    return _finish("examples", findings)


def run_checks(parsed: ParsedSkill, source: SkillSource) -> list[CheckResult]:
    return [
        check_frontmatter(parsed),
        check_name(parsed, source),
        check_description(parsed),
        check_body(parsed),
        check_structure(parsed),
        check_support(parsed, source),
        check_invocation(parsed),
        check_hygiene(parsed, source),
        check_examples(parsed),
    ]
