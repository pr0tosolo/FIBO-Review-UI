"""OWL restriction enricher for the FIBO Semantic Graph.

Bridges the SKOS vocabulary (concept labels, relationships) with the
OWL ontology (class restrictions, cardinality, inheritance chains).
When you select a concept like "Cardholder" in the SKOS graph, this
module retrieves its OWL restrictions -- both direct and inherited --
to show the full structural requirements.

Uses the enrichmcp FIBOParser to parse OWL from prod.ttl.zip.
"""

from __future__ import annotations

import logging
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# SKOS/OWL URI bases
_SKOS_BASE = "https://spec.edmcouncil.org/fibo/vocabulary/"
_OWL_BASE = "https://spec.edmcouncil.org/fibo/ontology/"


@dataclass
class OWLRestriction:
    """A single OWL restriction on a FIBO class.

    Represents constraints like "Cardholder holds some CardAccount"
    or "Person has date of birth min 0 DateOfBirth".
    """

    property_uri: str
    """Full URI of the restricting property."""

    property_label: str
    """Human-readable label (snake_case from OWL local name)."""

    restriction_kind: str
    """One of ``some``, ``min``, ``max``, ``exact``, ``hasValue``."""

    target_uri: str | None = None
    """Range class URI, or None for nested/anonymous restrictions."""

    target_label: str | None = None
    """Short name of the target class (e.g. ``CardAccount``)."""

    datatype: str | None = None
    """Python type name for datatype restrictions (e.g. ``bool``)."""

    cardinality: int | None = None
    """Numeric cardinality value for min/max/exact restrictions."""

    is_required: bool = False
    """True if this restriction mandates at least one value."""

    source_class: str = ""
    """URI of the OWL class that defines this restriction."""

    source_class_label: str = ""
    """Human label of the source class (e.g. ``Cardholder``)."""

    inherited: bool = False
    """True if this restriction comes from a parent class."""


def _normalize_fibo_path(uri: str) -> str:
    """Extract the FIBO module-path + local-name from a URI.

    Strips the vocabulary/ontology prefix and any version segments
    to produce a stable key like ``LOAN/LoansSpecific/CardAccounts/Cardholder``.
    """
    # Strip known prefixes
    for base in (_SKOS_BASE, _OWL_BASE):
        if uri.startswith(base):
            uri = uri[len(base):]
            break

    # Remove version segments like "master/2025Q4/"
    uri = re.sub(r"(master|latest)/\d{4}Q\d/", "", uri)
    return uri.strip("/")


def _get_fibo_parser():
    """Import FIBOParser from enrichmcp (adding to sys.path if needed)."""
    enrichmcp_src = str(
        Path(__file__).resolve().parents[2] / "enrichmcp-test" / "src"
    )
    if enrichmcp_src not in sys.path:
        sys.path.insert(0, enrichmcp_src)

    from enrichmcp.fibo.parser import FIBOParser
    return FIBOParser


class OWLEnricher:
    """Bridge between SKOS vocabulary concepts and OWL class restrictions.

    Parses the full FIBO OWL ontology and provides restriction lookups
    keyed by SKOS vocabulary URIs.

    Parameters
    ----------
    owl_source:
        Path to ``prod.ttl.zip`` or a directory of OWL ``.ttl`` files.
    """

    def __init__(self, owl_source: str | Path) -> None:
        owl_source = Path(owl_source)
        FIBOParser = _get_fibo_parser()

        parser = FIBOParser()
        if owl_source.suffix == ".zip":
            parser.load_zip(str(owl_source), entry_pattern="*.ttl")
        elif owl_source.is_dir():
            for ttl in sorted(owl_source.rglob("*.ttl")):
                parser.load_file(str(ttl))
        else:
            parser.load_file(str(owl_source))

        self._ontology = parser.parse()

        # Build normalized-path → FIBOClass index
        self._index: dict[str, Any] = {}
        for uri, cls in self._ontology.classes.items():
            key = _normalize_fibo_path(uri)
            self._index[key] = cls

        logger.info(
            "OWL enricher loaded: %d classes, %d indexed",
            len(self._ontology.classes),
            len(self._index),
        )

    def _resolve_owl_class(self, skos_uri: str) -> Any | None:
        """Map a SKOS vocabulary URI to the corresponding OWL FIBOClass."""
        key = _normalize_fibo_path(skos_uri)
        return self._index.get(key)

    def get_restrictions(self, skos_uri: str) -> list[OWLRestriction]:
        """Get all restrictions for a concept: direct + inherited.

        Walks the OWL parent chain and collects restrictions at each
        level, marking inherited ones.
        """
        owl_class = self._resolve_owl_class(skos_uri)
        if owl_class is None:
            return []

        results: list[OWLRestriction] = []
        hierarchy = self._ontology.get_hierarchy(owl_class.uri)

        for i, ancestor in enumerate(hierarchy):
            is_inherited = i > 0
            for prop in ancestor.properties:
                cardinality = (
                    prop.exact_cardinality
                    if prop.exact_cardinality is not None
                    else prop.min_cardinality
                    if prop.min_cardinality is not None
                    else prop.max_cardinality
                )

                results.append(
                    OWLRestriction(
                        property_uri=prop.uri,
                        property_label=prop.local_name,
                        restriction_kind=prop.restriction_kind,
                        target_uri=prop.range_uri,
                        target_label=prop.range_local_name,
                        datatype=prop.datatype,
                        cardinality=cardinality,
                        is_required=prop.is_required,
                        source_class=ancestor.uri,
                        source_class_label=ancestor.local_name,
                        inherited=is_inherited,
                    )
                )

        return results

    def get_direct_restrictions(self, skos_uri: str) -> list[OWLRestriction]:
        """Get only the direct restrictions (not inherited from parents)."""
        return [r for r in self.get_restrictions(skos_uri) if not r.inherited]

    def get_parent_chain(self, skos_uri: str) -> list[dict[str, Any]]:
        """Get the OWL parent class chain with restriction counts.

        Returns a list of dicts, one per ancestor (self first, then parents):

        .. code-block:: python

            [
                {"class_name": "Cardholder", "class_uri": "...", "restriction_count": 3},
                {"class_name": "CustomerAccountHolder", ...},
                ...
            ]
        """
        owl_class = self._resolve_owl_class(skos_uri)
        if owl_class is None:
            return []

        chain = []
        for ancestor in self._ontology.get_hierarchy(owl_class.uri):
            chain.append(
                {
                    "class_name": ancestor.local_name,
                    "class_uri": ancestor.uri,
                    "restriction_count": len(ancestor.properties),
                    "label": ancestor.label or ancestor.local_name,
                }
            )
        return chain

    @property
    def class_count(self) -> int:
        """Number of OWL classes loaded."""
        return len(self._ontology.classes)
