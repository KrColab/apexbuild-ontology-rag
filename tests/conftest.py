"""Shared pytest fixtures for offline testing without requiring Ollama."""

import os
import sys

import pytest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from ontology_parser import ConstructionOntology
from rag_engine import DEFAULT_OWL_PATH, HybridOntologyRAG


@pytest.fixture(scope="session")
def ontology() -> ConstructionOntology:
    """Load the project OWL ontology once per test session."""
    return ConstructionOntology(DEFAULT_OWL_PATH)


@pytest.fixture(scope="session")
def rag_engine() -> HybridOntologyRAG:
    """Build the HybridOntologyRAG index once per test session."""
    return HybridOntologyRAG(chunk_size=850, chunk_overlap=150)
