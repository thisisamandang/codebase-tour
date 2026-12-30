# csvq

Query CSV files from the command line with a tiny SQL-like language. Pure Python
standard library, no install step, Python 3.9 or newer.

```
$ python3 -m csvq "select name, age where age > 30 order by age desc limit 5" data/people.csv
name             | age
-----------------+----
Max Placeholder  |  58
Eli Demo         |  52
Kit Sample       |  47
Cleo Placeholder |  45
Oz Demo          |  44
(5 rows)
```

## Usage

```
python3 -m csvq [query] QUERY FILE [--format table|csv|json]
python3 -m csvq schema FILE [--format table|csv|json]
```

`query` is the default command. `schema` prints the type csvq infers for each
column (`int`, `float`, `str`) and how many cells are empty.

The query language (keywords are case-insensitive):

```
select <columns | *> [where <condition>] [order by <column> [asc|desc], ...] [limit <n>]
```

Conditions combine comparisons (`=  !=  <>  <  <=  >  >=  contains`, where `<>` is another spelling of `!=`) with `and`,
`or`, `not` and parentheses. Strings use single or double quotes; wrap a column
name containing spaces in backticks. `contains` ignores case. Empty cells never
match a comparison and always sort last.

A mistake is reported with its position:

```
$ python3 -m csvq "select name where age >" data/people.csv
csvq: syntax error at position 24: expected a column name or a value, found end of query
  select name where age >
                         ^
```

Exit codes: 0 success, 1 unreadable file, 2 invalid query.

## How it works

One query flows through these modules in `csvq/`:

| Step | Module | Job |
| --- | --- | --- |
| 1 | `__main__.py`, `cli.py` | parse arguments, pick the command and format |
| 2 | `lexer.py` | query text to tokens |
| 3 | `parser.py`, `nodes.py` | tokens to a `Query` syntax tree |
| 4 | `evaluator.py`, `inference.py` | stream rows from `csv.DictReader`, type each cell, filter, sort, limit |
| 5 | `formatters.py` | write the result as a table, CSV or JSON |

`errors.py` holds the error types that carry a position back to the CLI.

## Test

```
python3 -m unittest discover -s tests
```

Tests cover the lexer, parser, evaluator and a few end-to-end runs of the CLI.
`data/people.csv` is made-up sample data.
