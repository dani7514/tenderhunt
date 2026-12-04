"""Company profiles: the lists users pick from, and the cheap keyword filter that finds candidate tenders."""

from __future__ import annotations

import re
from dataclasses import dataclass

from tenderhunt.models import Company, Tender

CATEGORIES = ("goods", "works", "consulting services", "non-consulting services")

REGIONS = (
    "Addis Ababa", "Afar", "Amhara", "Benishangul-Gumuz", "Central Ethiopia", "Dire Dawa", "Gambela", "Harari",
    "Oromia", "Sidama", "Somali", "South Ethiopia", "South West Ethiopia", "Tigray",
)


def clean_terms(terms: list[str]) -> list[str]:
    """Trimmed, lower-case, without empties or repeats, in the order given."""
    seen: list[str] = []
    for term in terms:
        term = " ".join(term.lower().split())
        if term and term not in seen:
            seen.append(term)
    return seen


def term_pattern(term: str) -> re.Pattern[str]:
    """A whole-word match that also takes simple plurals: 'laptop' finds 'laptops', 'battery' finds 'batteries'."""
    words = [re.escape(word) for word in term.split()]
    last = words[-1]
    if last.endswith("y") and len(last) > 2:
        last = rf"{last[:-1]}(?:y|ies)"
    else:
        last = rf"{last}(?:s|es)?"
    body = r"[\s\-/]+".join([*words[:-1], last])
    return re.compile(rf"(?<![a-z0-9]){body}(?![a-z0-9])", re.IGNORECASE)


@dataclass
class Candidate:
    tender: Tender
    score: int
    matched: list[str]  # the profile's keywords found in the tender


def screen(company: Company, tenders: list[Tender]) -> list[Candidate]:
    """Tenders worth a closer look for this company, best first.

    A keyword in the title counts 3, in the notice text 1. Tenders with an excluded word, a category the company
    does not want, or (when regions are set) no mention of any of its regions are dropped.
    """
    keywords = [(term, term_pattern(term)) for term in company.keywords]
    excludes = [term_pattern(term) for term in company.exclude]
    regions = [term_pattern(region.lower()) for region in company.regions]
    found = []
    for tender in tenders:
        if company.categories and tender.category not in company.categories:
            continue
        everything = " ".join(filter(None, [tender.title, tender.buyer, tender.location, tender.project, tender.text]))
        if any(pattern.search(everything) for pattern in excludes):
            continue
        if regions and not any(pattern.search(everything) for pattern in regions):
            continue
        score, matched = 0, []
        for term, pattern in keywords:
            in_title = bool(pattern.search(tender.title))
            in_text = bool(pattern.search(everything))
            if in_title or in_text:
                score += 3 if in_title else 1
                matched.append(term)
        if matched:
            found.append(Candidate(tender, score, matched))
    found.sort(key=lambda c: (-c.score, -(c.tender.published_on.toordinal() if c.tender.published_on else 0)))
    return found
