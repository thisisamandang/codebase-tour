import io
import unittest

from csvq.errors import QueryEvalError
from csvq.evaluator import execute
from csvq.inference import infer_schema, infer_value
from csvq.parser import parse

CSV_TEXT = """name,age,city,score
Ana,34,Springfield,4.5
Ben,28,Rivertown,
Cleo,45,Springfield,4.8
Dev,28,Lakeside,3.9
Eli,,Rivertown,4.2
"""


def run(query, text=CSV_TEXT):
    result = execute(parse(query), io.StringIO(text))
    return result.columns, list(result.rows)


class InferenceTest(unittest.TestCase):
    def test_infer_value(self):
        self.assertEqual(infer_value("42"), 42)
        self.assertEqual(infer_value("-7"), -7)
        self.assertEqual(infer_value("3.5"), 3.5)
        self.assertEqual(infer_value("1e3"), 1000.0)
        self.assertEqual(infer_value("  "), None)
        self.assertEqual(infer_value("Ana"), "Ana")

    def test_special_float_words_stay_text(self):
        self.assertEqual(infer_value("nan"), "nan")
        self.assertEqual(infer_value("inf"), "inf")

    def test_leading_zero_values_stay_text(self):
        self.assertEqual(infer_value("02134"), "02134")
        self.assertEqual(infer_value("0"), 0)

    def test_schema(self):
        schema = {c.name: (c.type, c.empty) for c in infer_schema(io.StringIO(CSV_TEXT))}
        self.assertEqual(
            schema,
            {"name": ("str", 0), "age": ("int", 1), "city": ("str", 0), "score": ("float", 1)},
        )

    def test_schema_mixed_column_is_text(self):
        schema = infer_schema(io.StringIO("x\n1\nabc\n"))
        self.assertEqual(schema[0].type, "str")


class EvaluatorTest(unittest.TestCase):
    def test_select_star_keeps_header_order(self):
        columns, rows = run("select *")
        self.assertEqual(columns, ["name", "age", "city", "score"])
        self.assertEqual(rows[0], ["Ana", 34, "Springfield", 4.5])
        self.assertEqual(len(rows), 5)

    def test_projection_order_follows_the_query(self):
        columns, rows = run("select age, name limit 1")
        self.assertEqual((columns, rows), (["age", "name"], [[34, "Ana"]]))

    def test_where_numeric_comparison(self):
        _, rows = run("select name where age > 30")
        self.assertEqual(rows, [["Ana"], ["Cleo"]])

    def test_where_text_equality_and_contains(self):
        self.assertEqual(run("select name where city = 'Rivertown'")[1], [["Ben"], ["Eli"]])
        self.assertEqual(run("select name where name contains 'LE'")[1], [["Cleo"]])

    def test_and_or_not(self):
        _, rows = run("select name where city = 'Springfield' and not age > 40")
        self.assertEqual(rows, [["Ana"]])
        _, rows = run("select name where age = 28 or age = 45")
        self.assertEqual(rows, [["Ben"], ["Cleo"], ["Dev"]])

    def test_empty_cells_never_match_a_comparison(self):
        self.assertEqual(run("select name where age < 100")[1], [["Ana"], ["Ben"], ["Cleo"], ["Dev"]])
        self.assertEqual(run("select name where age != 28")[1], [["Ana"], ["Cleo"]])

    def test_order_by_descending_puts_empty_cells_last(self):
        _, rows = run("select name order by age desc")
        self.assertEqual([r[0] for r in rows], ["Cleo", "Ana", "Ben", "Dev", "Eli"])

    def test_order_by_ascending_puts_empty_cells_last(self):
        _, rows = run("select name order by age")
        self.assertEqual([r[0] for r in rows], ["Ben", "Dev", "Ana", "Cleo", "Eli"])

    def test_multi_key_order_is_stable(self):
        _, rows = run("select name order by age, name desc")
        self.assertEqual([r[0] for r in rows], ["Dev", "Ben", "Ana", "Cleo", "Eli"])

    def test_mixed_column_sorts_numbers_before_text_in_both_directions(self):
        # two columns: the csv module skips fully blank lines, so the empty cell needs a neighbour
        text = "x,k\nabc,a\n2,a\n1,a\n,a\n"
        _, asc = run("select x order by x", text)
        _, desc = run("select x order by x desc", text)
        self.assertEqual(asc, [[1], [2], ["abc"], [None]])
        self.assertEqual(desc, [[2], [1], ["abc"], [None]])

    def test_limit_after_order(self):
        _, rows = run("select name order by score desc limit 2")
        self.assertEqual(rows, [["Cleo"], ["Ana"]])

    def test_limit_zero(self):
        self.assertEqual(run("select * limit 0")[1], [])

    def test_empty_cell_is_none(self):
        _, rows = run("select score where name = 'Ben'")
        self.assertEqual(rows, [[None]])

    def test_rows_are_streamed(self):
        def lines():
            yield "n\n"
            yield "1\n"
            yield "2\n"
            raise AssertionError("read past the limit")

        result = execute(parse("select n limit 2"), lines())
        self.assertEqual(list(result.rows), [[1], [2]])

    def test_unknown_column_suggests_a_close_match(self):
        with self.assertRaises(QueryEvalError) as ctx:
            run("select name where agee > 3")
        self.assertEqual(ctx.exception.pos, 18)
        self.assertIn("did you mean 'age'", ctx.exception.message)

    def test_unknown_column_in_select_lists_available_columns(self):
        with self.assertRaises(QueryEvalError) as ctx:
            run("select zzz")
        self.assertIn("available: name, age, city, score", ctx.exception.message)

    def test_unknown_column_in_order_by(self):
        with self.assertRaises(QueryEvalError):
            run("select name order by height")

    def test_ordering_text_against_number_is_an_error(self):
        with self.assertRaises(QueryEvalError) as ctx:
            run("select name where city > 5")
        self.assertIn("cannot compare", ctx.exception.message)
        self.assertEqual(ctx.exception.pos, 23)

    def test_equality_across_types_is_just_false(self):
        self.assertEqual(run("select name where city = 5")[1], [])

    def test_file_without_header_is_an_error(self):
        with self.assertRaises(QueryEvalError):
            run("select *", text="")

    def test_short_rows_become_empty_cells(self):
        _, rows = run("select b", text="a,b\n1\n2,3\n")
        self.assertEqual(rows, [[None], [3]])


if __name__ == "__main__":
    unittest.main()
