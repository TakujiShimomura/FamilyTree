import unittest

from family_tree import (
    Person,
    people_from_csv,
    people_from_json,
    people_to_csv,
    people_to_json,
    plantuml_source,
    validate_people,
)


class FamilyTreeDataTests(unittest.TestCase):
    def setUp(self):
        self.people = [
            Person("parent-1", "親", birth_date="1950-01-02"),
            Person("child-1", "子", parent1_id="parent-1", death_date="2020-03-04"),
        ]

    def test_json_round_trip_preserves_people_and_relationships(self):
        self.assertEqual(people_from_json(people_to_json(self.people)), self.people)

    def test_csv_round_trip_preserves_people_and_relationships(self):
        self.assertEqual(people_from_csv(people_to_csv(self.people)), self.people)

    def test_parent_cycle_is_rejected(self):
        cyclic = [
            Person("first", "一人目", parent1_id="second"),
            Person("second", "二人目", parent1_id="first"),
        ]
        with self.assertRaisesRegex(ValueError, "循環"):
            validate_people(cyclic)

    def test_json_with_non_string_fields_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "文字列"):
            people_from_json('{"people":[{"id":"one","name":null}]}')

    def test_plantuml_includes_people_and_parent_edge(self):
        source = plantuml_source(self.people)
        self.assertIn('object "親\\n生年月日: 1950-01-02" as person1', source)
        self.assertIn("person1 --> person2", source)
        self.assertTrue(source.endswith("@enduml\n"))

    def test_plantuml_escapes_quotes_and_line_breaks_in_names(self):
        source = plantuml_source([Person("id", '山田 "一郎"\n二郎')])
        self.assertIn('object "山田 \\"一郎\\" 二郎" as person1', source)


if __name__ == "__main__":
    unittest.main()
