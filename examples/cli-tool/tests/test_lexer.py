import unittest

from csvq.errors import QuerySyntaxError
from csvq.lexer import COMMA, EOF, IDENT, KEYWORD, NUMBER, OP, STAR, STRING, tokenize


def kinds(query):
    return [t.kind for t in tokenize(query)]


def values(query):
    return [t.value for t in tokenize(query)][:-1]  # drop EOF


class LexerTest(unittest.TestCase):
    def test_basic_query(self):
        tokens = tokenize("select name, age where age > 30")
        self.assertEqual(
            [t.kind for t in tokens],
            [KEYWORD, IDENT, COMMA, IDENT, KEYWORD, IDENT, OP, NUMBER, EOF],
        )
        self.assertEqual([t.pos for t in tokens][:3], [0, 7, 11])

    def test_keywords_are_case_insensitive_but_identifiers_keep_case(self):
        self.assertEqual(values("SELECT Name"), ["select", "Name"])
        self.assertEqual(kinds("SELECT Name"), [KEYWORD, IDENT, EOF])

    def test_numbers(self):
        self.assertEqual(values("5 -3 2.5 -0.25"), [5, -3, 2.5, -0.25])
        self.assertEqual([type(v) for v in values("5 2.5")], [int, float])

    def test_strings_with_either_quote_and_escaped_quote(self):
        self.assertEqual(values("'Ana' \"Ben\" 'it''s'"), ["Ana", "Ben", "it's"])
        self.assertTrue(all(k == STRING for k in kinds("'a' \"b\"")[:-1]))

    def test_backtick_quoted_column(self):
        tokens = tokenize("`first name`")
        self.assertEqual((tokens[0].kind, tokens[0].value), (IDENT, "first name"))

    def test_operators(self):
        self.assertEqual(values("<= >= != <> = < >"), ["<=", ">=", "!=", "!=", "=", "<", ">"])

    def test_star_and_parens(self):
        self.assertEqual(kinds("select * (x)")[1], STAR)

    def test_eof_position_is_end_of_query(self):
        self.assertEqual(tokenize("select *")[-1].pos, 8)

    def test_unexpected_character_reports_position(self):
        with self.assertRaises(QuerySyntaxError) as ctx:
            tokenize("select name # comment")
        self.assertEqual(ctx.exception.pos, 12)
        self.assertIn("'#'", ctx.exception.message)

    def test_unterminated_string(self):
        with self.assertRaises(QuerySyntaxError) as ctx:
            tokenize("select * where name = 'Ana")
        self.assertEqual(ctx.exception.pos, 22)
        self.assertIn("unterminated", ctx.exception.message)

    def test_number_glued_to_letters_is_rejected(self):
        with self.assertRaises(QuerySyntaxError):
            tokenize("limit 5x")


if __name__ == "__main__":
    unittest.main()
