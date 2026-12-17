"""The few places where SQLite and BigQuery SQL differ. Every report is written once against these helpers."""


class Dialect:
    def __init__(self, engine, project=None, dataset=None):
        assert engine in ("sqlite", "bigquery"), engine
        self.engine, self.project, self.dataset = engine, project, dataset

    def table(self, name):
        if self.engine == "bigquery":
            return f"`{self.project}.{self.dataset}.{name}`"
        return name

    def date(self, iso):
        """A date literal. SQLite stores data_date as ISO text; BigQuery has a DATE type."""
        return f"DATE '{iso}'" if self.engine == "bigquery" else f"'{iso}'"

    def string(self, s):
        """A string literal. GoogleSQL escapes with backslashes ('' is not a quote there); SQLite doubles the quote."""
        if self.engine == "bigquery":
            return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"
        return "'" + s.replace("'", "''") + "'"

    def regex(self, expr, pattern):
        """True when the expression matches the pattern (RE2 / Python re). The SQLite runner registers REGEXP."""
        if self.engine == "bigquery":
            return f"REGEXP_CONTAINS({expr}, {self.string(pattern)})"
        return f"{expr} REGEXP {self.string(pattern)}"

    def count_distinct(self, expr, approx=False):
        """BigQuery with approx_distinct true: APPROX_COUNT_DISTINCT (HyperLogLog++, about 1% error). It uses less slot
        time and memory on very large ranges but scans the same bytes, so it does not lower on-demand cost or the
        cost_limit_gb check. Default exact, so both engines give the same counts."""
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
