import unittest

from csvq.errors import QuerySyntaxError
from csvq.nodes import Column, Compare, Literal, Logical, Not, OrderKey, Query
from csvq.parser import parse


class ParserTest(unittest.TestCase):
    def test_select_star(self):
        query = parse("select *")
        self.assertEqual(query, Query(columns=None))

    def test_full_query(self):
        query = parse("select name, age where age > 30 order by age desc limit 5")
        self.assertEqual(query.columns, (Column("name", 7), Column("age", 13)))
        self.assertEqual(query.where, Compare(">", Column("age", 23), Literal(30, 29), 27))
        self.assertEqual(query.order_by, (OrderKey(Column("age", 41), True),))
        self.assertEqual(query.limit, 5)

    def test_and_binds_tighter_than_or(self):
        where = parse("select * where a = 1 or b = 2 and c = 3").where
        self.assertIsInstance(where, Logical)
        self.assertEqual(where.op, "or")
        self.assertEqual(where.right.op, "and")

    def test_parentheses_override_precedence(self):
        where = parse("select * where (a = 1 or b = 2) and c = 3").where
        self.assertEqual(where.op, "and")
        self.assertEqual(where.left.op, "or")

    def test_not(self):
        where = parse("select * where not a = 1").where
        self.assertIsInstance(where, Not)
        self.assertIsInstance(where.operand, Compare)

    def test_contains_and_not_equal_alias(self):
        self.assertEqual(parse("select * where name contains 'a'").where.op, "contains")
        self.assertEqual(parse("select * where a <> 1").where.op, "!=")

    def test_multiple_order_keys_default_to_ascending(self):
        keys = parse("select * order by city, age desc").order_by
        self.assertEqual([(k.column.name, k.descending) for k in keys], [("city", False), ("age", True)])

    def test_keywords_are_case_insensitive(self):
        self.assertEqual(parse("SELECT name WHERE age > 1 LIMIT 2").limit, 2)

    def assertSyntaxError(self, query, pos, fragment):
        with self.assertRaises(QuerySyntaxError) as ctx:
            parse(query)
        self.assertEqual(ctx.exception.pos, pos, ctx.exception.message)
        self.assertIn(fragment, ctx.exception.message)

    def test_missing_select(self):
        self.assertSyntaxError("name where age > 1", 0, "expected 'select'")

    def test_keyword_where_a_column_is_expected(self):
        self.assertSyntaxError("select where age > 1", 7, "expected a column name or '*'")

    def test_query_ends_early(self):
        self.assertSyntaxError("select name where age >", 23, "found end of query")

    def test_missing_comparison_operator(self):
        self.assertSyntaxError("select * where age 30", 19, "comparison operator")

    def test_unclosed_parenthesis(self):
        self.assertSyntaxError("select * where (age > 1", 23, "expected ')'")

    def test_trailing_tokens(self):
        self.assertSyntaxError("select * limit 5 extra", 17, "expected end of query, found 'extra'")

    def test_order_without_by(self):
        self.assertSyntaxError("select * order age", 15, "expected 'by'")

    def test_limit_must_be_a_whole_number(self):
        self.assertSyntaxError("select * limit 2.5", 15, "whole number")
        self.assertSyntaxError("select * limit -1", 15, "whole number")


if __name__ == "__main__":
    unittest.main()
