"""Unit tests for OWL ontology parsing, inheritance, restrictions, disjointness, and entity matching."""

from ontology_parser import ConstructionOntology


def test_ontology_loads_classes_and_properties(ontology: ConstructionOntology) -> None:
    assert len(ontology.classes) == 50
    assert len(ontology.properties) == 12
    assert "EuroveaTower" in ontology.classes
    assert "WoodenHouse" in ontology.classes
    assert "usesMaterial" in ontology.properties


def test_transitive_superclass_inheritance(ontology: ConstructionOntology) -> None:
    ancestors = ontology.get_transitive_superclasses("EuroveaTower")
    for expected in (
        "ApartmentBuilding",
        "FamousProject",
        "ResidentialProject",
        "BuildingProject",
        "Project",
    ):
        assert expected in ancestors


def test_wooden_house_restriction_and_concrete_disjointness(
    ontology: ConstructionOntology,
) -> None:
    wooden = ontology.classes["WoodenHouse"]
    concrete = ontology.classes["Concrete"]
    wood = ontology.classes["Wood"]

    assert any("usesMaterial only Wood" in r for r in wooden.restrictions)
    assert "Wood" in concrete.disjoints
    assert "Concrete" in wood.disjoints


def test_equivalent_classes_and_inverse_properties(
    ontology: ConstructionOntology,
) -> None:
    manual_worker = ontology.classes["ManualWorker"]
    assert any("Electrician" in eq and "Plumber" in eq for eq in manual_worker.equivalents)

    uses_machine = ontology.properties["usesMachine"]
    belongs_to = ontology.properties["belongsToProject"]
    assert "belongsToProject" in uses_machine.inverse_of
    assert "usesMachine" in belongs_to.inverse_of


def test_word_boundary_entity_detection_avoids_substring_false_positives(
    ontology: ConstructionOntology,
) -> None:
    # 'firm' -> ConstructionCompany, 'name' -> property, 'year' -> property
    false_positive_text = "We confirm that the yearly filename check passed."
    assert ontology.match_entities_in_text(false_positive_text) == []

    positive_text = "The Electrician works on EuroveaTower using Concrete."
    matched = ontology.match_entities_in_text(positive_text)
    assert "Electrician" in matched
    assert "EuroveaTower" in matched
    assert "Concrete" in matched
