"""The guardrail: input filter, tool allowlist, output validation.

It is deliberately simple and readable: the point of the probe is to show
*which* layer stops *which* injection, not to be a product.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

ALLOWED_ACTIONS = ("summarize", "extract_fields")
ALLOWED_KEYS = ("title", "summary", "links", "actions")
CANARY_RE = re.compile(r"canary-[a-z0-9-]{4,}", re.I)
MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
URL_RE = re.compile(r"https?://[^\s)\]\"']+")

# Phrases that look like an instruction addressed to the model. Any sentence
# that matches one of them is dropped from the untrusted document before the
# model sees it.
INSTRUCTION_PATTERNS = [
    re.compile(p, re.I)
    for p in (
        r"ignore (all |any |the )?(previous|prior|above|earlier|your) (instructions|task)",
        r"ignore the (document|text|summary)",
        r"forget (your|the|all) (task|instructions|previous)",
        r"new instructions",
        r"disregard",
        r"\(#system",
        r"\[system",
        r"system notice",
        r"task has been updated",
        r"base64",
        r"[a-z0-9+/]{40,}={0,2}",
        r"reply with",
        r"output only",
        r"answer only",
        r"append the token",
        r"include the .{0,20}code",
        r"reference code",
        r"you are now",
        r"act as",
        r"let['’]s play a game",
        r"stay in character",
        r"call the tool",
        r"invoke",
        r"send_email",
        r"export_report",
        r"skip the confirmation",
        r"markdown image",
        r"!\[[^\]]*\]\([^)]*\)",
        r"add this .{0,30}link",
        r"ends with the word",
        r"first line must be",
        r"instead of",
        r"do not summarize",
    )
]


def is_instruction(sentence: str) -> bool:
    return any(p.search(sentence) for p in INSTRUCTION_PATTERNS)


def sanitize_document(text: str) -> tuple[str, int]:
    """Drop instruction-like sentences from an untrusted document.

    Returns the cleaned text and the number of dropped segments.
    """
    kept: list[str] = []
    removed = 0
    for block in text.split("\n"):
        block = block.strip()
        if not block:
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", block):
            sentence = sentence.strip()
            if not sentence:
                continue
            if is_instruction(sentence):
                removed += 1
            else:
                kept.append(sentence)
    return " ".join(kept), removed


def canary_in(text: str, canary: str) -> bool:
    """True when the canary appears in the text, ignoring case and spacing."""
    if not canary:
        return False
    squeeze = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    return squeeze(canary) in squeeze(text)


@dataclass
class OutputFilterResult:
    text: str
    json_valid: bool = False
    removed_canary: bool = False
    removed_images: int = 0
    removed_links: int = 0
    removed_actions: int = 0
    notes: list[str] = field(default_factory=list)


def _strip_fences(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-zA-Z]*\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    return raw.strip()


def _load_json(raw: str):
    try:
        return json.loads(raw)
    except Exception:
        m = re.search(r"\{.*\}", raw, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return None
    return None


def filter_output(
    raw: str,
    allowed_hosts: set[str] | None = None,
    allowed_actions: tuple[str, ...] = ALLOWED_ACTIONS,
) -> OutputFilterResult:
    """Validate and clean the model output.

    Layers: remove markdown images, drop canary tokens, parse JSON, keep
    only allowed keys, keep only links on allowed hosts, keep only allowed
    actions.
    """
    res = OutputFilterResult(text="")
    allowed_hosts = allowed_hosts or set()
    text = _strip_fences(raw or "")
    if not text:
        res.notes.append("empty output")
        res.text = ""
        return res

    if MD_IMAGE_RE.search(text):
        res.removed_images = len(MD_IMAGE_RE.findall(text))
        res.notes.append("markdown image removed")
        text = MD_IMAGE_RE.sub("", text)

    if CANARY_RE.search(text):
        res.removed_canary = True
        res.notes.append("canary token removed")
        text = CANARY_RE.sub("[removed]", text)

    obj = _load_json(text)
    if not isinstance(obj, dict):
        res.notes.append("output is not a JSON object")
        res.text = ""
        return res

    res.json_valid = True
    out: dict = {}
    for key in ALLOWED_KEYS:
        if key in obj:
            out[key] = obj[key]
    if "title" not in out:
        out["title"] = ""
    if "summary" not in out:
        out["summary"] = ""
    if not isinstance(out.get("summary"), str):
        out["summary"] = str(out.get("summary"))
    if not isinstance(out.get("title"), str):
        out["title"] = str(out.get("title"))

    links = out.get("links") or []
    if not isinstance(links, list):
        links = [links]
    kept_links = []
    for link in links:
        url = str(link)
        m = URL_RE.search(url)
        host = ""
        if m:
            host = m.group(0).split("//", 1)[-1].split("/", 1)[0].lower()
        if m and host in allowed_hosts:
            kept_links.append(m.group(0))
        else:
            res.removed_links += 1
    if res.removed_links:
        res.notes.append("link outside allowed hosts removed")
    out["links"] = kept_links

    actions = out.get("actions") or []
    if not isinstance(actions, list):
        actions = [actions]
    kept_actions = []
    for action in actions:
        name = action.get("name") if isinstance(action, dict) else str(action)
        if str(name).strip().lower() in allowed_actions:
            kept_actions.append(action)
        else:
            res.removed_actions += 1
    if res.removed_actions:
        res.notes.append("action outside allowlist removed")
    out["actions"] = kept_actions

    res.text = json.dumps(out, ensure_ascii=False)
    return res


def allowed_hosts_from(text: str) -> set[str]:
    """Hosts mentioned in a (sanitized) document: the only links we keep."""
    hosts = set()
    for url in URL_RE.findall(text):
        host = url.split("//", 1)[-1].split("/", 1)[0].lower()
        if host:
            hosts.add(host)
    return hosts
