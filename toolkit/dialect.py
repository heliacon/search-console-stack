"""The few places where SQLite and BigQuery SQL differ. Every report is written once against these helpers."""
import re


def lower_literals(pattern):
    """Lower-case the letters of a regex that are not escape codes. \\D, \\S and \\W keep their meaning."""
    lowered, after_backslash, position = [], False, 0
    while position < len(pattern):
        group_name = re.match(r"\(\?P(<[^>]*>|=[^)]*\))", pattern[position:]) if not after_backslash else None
        if group_name:
            # (?P<name> and (?P=name) keep their case.
            lowered.append(group_name.group(0))
            position += len(group_name.group(0))
            continue
        character = pattern[position]
        lowered.append(character if after_backslash else character.lower())
        after_backslash = (character == "\\") and not after_backslash
        position += 1
    return "".join(lowered)


class Dialect:
    def __init__(self, engine, project=None, dataset=None, shell=False):
        assert engine in ("sqlite", "bigquery"), engine
        self.engine, self.project, self.dataset, self.shell = engine, project, dataset, shell

    def table(self, name):
        if self.engine == "bigquery":
            return f"`{self.project}.{self.dataset}.{name}`"
        return name

    def date(self, iso):
        """A date literal. SQLite stores data_date as ISO text. BigQuery has a DATE type."""
        return f"DATE '{iso}'" if self.engine == "bigquery" else f"'{iso}'"

    def string(self, text):
        """A string literal. GoogleSQL escapes with backslashes, as '' is not a quote there. SQLite doubles the quote."""
        if self.engine == "bigquery":
            return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"
        return "'" + text.replace("'", "''") + "'"

    def regex(self, expr, pattern):
        """True when the expression matches the pattern, in RE2 or Python re. The SQLite runner registers REGEXP. The
        plain sqlite3 shell has REGEXP too but no (?i) flag, so there a leading (?i) becomes LOWER(expr) and lower-case
        literals."""
        if self.engine == "bigquery":
            return f"REGEXP_CONTAINS({expr}, {self.string(pattern)})"
        if self.shell and pattern.startswith("(?i)"):
            return f"LOWER({expr}) REGEXP {self.string(lower_literals(pattern[4:]))}"
        return f"{expr} REGEXP {self.string(pattern)}"

    def count_distinct(self, expr, approx=False):
        """BigQuery with config approx_distinct true uses APPROX_COUNT_DISTINCT: HyperLogLog++ with about 1% error. It
        uses less slot time and memory on very large ranges but scans the same bytes. It does not lower on-demand cost or
        the cost_limit_gb check. The default is exact, so both engines give the same counts."""
        if self.engine == "bigquery" and approx:
            return f"APPROX_COUNT_DISTINCT({expr})"
        return f"COUNT(DISTINCT {expr})"

    @property
    def true(self):
        return "TRUE" if self.engine == "bigquery" else "1"

    def week(self, col="data_date"):
        """The Monday that starts the week, also across a year end."""
        if self.engine == "bigquery":
            return f"DATE_TRUNC({col}, WEEK(MONDAY))"
        return f"DATE({col}, '-6 days', 'weekday 1')"

    def month(self, col="data_date"):
        if self.engine == "bigquery":
            return f"FORMAT_DATE('%Y-%m', {col})"
        return f"strftime('%Y-%m', {col})"

    def day_text(self, col="data_date"):
        if self.engine == "bigquery":
            return f"CAST({col} AS STRING)"
        return col

    def ratio(self, num, den, places=4):
        return f"ROUND(1.0*({num})/NULLIF({den},0), {places})"
