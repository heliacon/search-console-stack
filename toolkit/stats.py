"""Statistics for search data. Standard library only and seeded, so the same data gives the same answer.

Daily search data has strong weekday patterns and days are not independent clicks. The tests work on DAYS and keep
weekdays apart, so Mondays are compared with Mondays:
  - permutation_test: is the difference in daily means beyond what reshuffling the days would give?
  - bootstrap_diff / bootstrap_ratio: 95% intervals for a change in a daily mean or in a ratio such as CTR. Clicks
    and impressions are resampled together by day: a cluster bootstrap, not per impression.
  - change_point: the day a step starts, with its own permutation p-value.
  - holm: adjust p-values when many segments are tested at once.
Every result is reported with its p-value and interval. `alpha` is stated with it: default 0.05, config `stats.alpha`.
Statistical significance is not size. Results also carry the change itself, so a tiny but certain change reads as tiny."""
import math
import random
import statistics


def _strata(days):
    """Weekday of each ISO date, 0 = Monday. None means no strata."""
    import datetime as dt
    return [dt.date.fromisoformat(day).weekday() for day in days] if days else None


def _mean(values):
    return sum(values) / len(values) if values else float("nan")


def _adjusted(a, b, sa, sb):
    """Weekday-adjusted comparison. Each weekday present in both groups is compared with itself. The differences are
    weighted by how often that weekday occurs in a, the current period. Returns the mean of a, the baseline of b and
    the weights, both means over the shared weekdays. These equal the raw means when both groups hold the same
    weekdays the same number of times, as whole weeks do."""
    current_by_weekday, baseline_by_weekday = {}, {}
    for value, weekday in zip(a, sa):
        current_by_weekday.setdefault(weekday, []).append(value)
    for value, weekday in zip(b, sb):
        baseline_by_weekday.setdefault(weekday, []).append(value)
    weights = {weekday: len(current_by_weekday[weekday]) for weekday in current_by_weekday if weekday in baseline_by_weekday}
    if not weights:
        raise ValueError("the two periods share no weekday")
    total_weight = sum(weights.values())
    current_mean = sum(weights[weekday] * _mean(current_by_weekday[weekday]) for weekday in weights) / total_weight
    baseline_mean = sum(weights[weekday] * _mean(baseline_by_weekday[weekday]) for weekday in weights) / total_weight
    return (current_mean, baseline_mean, weights)


def permutation_test(a, b, days_a=None, days_b=None, n=10000, seed=7):
    """Two-sided p-value for the difference in daily means. With days the labels are shuffled only within each
    weekday and the difference is weekday-adjusted by _adjusted. A period that holds more weekends than the other
    then does not read as a change."""
    if not a or not b:
        raise ValueError("both groups need at least one day")
    strata_a, strata_b = _strata(days_a), _strata(days_b)
    if strata_a is None:
        pools, weights = [(list(a) + list(b), len(a))], None
        observed = _mean(a) - _mean(b)
    else:
        mean_a, mean_b, weights = _adjusted(a, b, strata_a, strata_b)
        observed = mean_a - mean_b
        total_weight = sum(weights.values())
        a_by_weekday, b_by_weekday = {}, {}
        for value, weekday in zip(a, strata_a):
            a_by_weekday.setdefault(weekday, []).append(value)
        for value, weekday in zip(b, strata_b):
            b_by_weekday.setdefault(weekday, []).append(value)
        pools = [(a_by_weekday[weekday] + b_by_weekday[weekday], len(a_by_weekday[weekday]), weights[weekday])
                 for weekday in weights]
    rng = random.Random(seed)
    hits = 0
    for _ in range(n):
        if weights is None:
            pool, size_a = pools[0]
            rng.shuffle(pool)
            difference = sum(pool[:size_a]) / size_a - sum(pool[size_a:]) / (len(pool) - size_a)
        else:
            difference = 0.0
            for pool, size_a, weight in pools:
                rng.shuffle(pool)
                difference += weight * (sum(pool[:size_a]) / size_a - sum(pool[size_a:]) / (len(pool) - size_a))
            difference /= total_weight
        if abs(difference) >= abs(observed) - 1e-12:
            hits += 1
    return {"diff": observed, "p": (hits + 1) / (n + 1), "n_a": len(a), "n_b": len(b), "weekday_matched": strata_a is not None}


def _resample(values, strata, rng):
    if strata is None:
        return [values[rng.randrange(len(values))] for _ in values]
    by_weekday = {}
    for value, weekday in zip(values, strata):
        by_weekday.setdefault(weekday, []).append(value)
    return [by_weekday[weekday][rng.randrange(len(by_weekday[weekday]))] for weekday in strata]


def bootstrap_diff(a, b, days_a=None, days_b=None, n=5000, seed=11, level=0.95):
    """Interval for the change in the daily mean and the percentage change, resampling days within weekdays. With
    days the change is weekday-adjusted by _adjusted: 'now' and 'base' are the two periods' means over the same
    weekday mix. Resamples with a zero baseline are left out of the percentage interval and counted in 'dropped'."""
    rng = random.Random(seed)
    strata_a, strata_b = _strata(days_a), _strata(days_b)
    differences, pct_changes = [], []
    if strata_a is not None:
        both_means = lambda current, baseline: _adjusted(current, baseline, strata_a, strata_b)[:2]
    else:
        both_means = lambda current, baseline: (_mean(current), _mean(baseline))
    for _ in range(n):
        resampled_now, resampled_base = both_means(_resample(a, strata_a, rng), _resample(b, strata_b, rng))
        differences.append(resampled_now - resampled_base)
        if resampled_base:
            pct_changes.append(100 * (resampled_now - resampled_base) / resampled_base)
    low, high = (1 - level) / 2, 1 - (1 - level) / 2
    quantile = lambda samples, share: sorted(samples)[min(len(samples) - 1, max(0, int(share * len(samples))))]
    now, base = both_means(a, b)
    return {"diff": now - base, "diff_ci": (quantile(differences, low), quantile(differences, high)), "now": now, "base": base,
            "pct": 100 * (now - base) / base if base else None,
            "pct_ci": (quantile(pct_changes, low), quantile(pct_changes, high)) if pct_changes else (None, None),
            "level": level, "dropped": n - len(pct_changes)}


def bootstrap_ratio(num_a, den_a, num_b, den_b, days_a=None, days_b=None, n=5000, seed=13, level=0.95):
    """Interval for a ratio of sums between two periods, for example CTR = clicks / impressions. Whole days are
    resampled, so the clicks and impressions of a day stay together. Two-sided p from the share of resamples crossing
    zero."""
    rng = random.Random(seed)
    strata_a, strata_b = _strata(days_a), _strata(days_b)
    indices_a, indices_b = list(range(len(num_a))), list(range(len(num_b)))
    differences = []

    def ratio(numerators, denominators, indices):
        denominator = sum(denominators[i] for i in indices)
        return sum(numerators[i] for i in indices) / denominator if denominator else None

    for _ in range(n):
        resample_a = _resample(indices_a, strata_a, rng)
        resample_b = _resample(indices_b, strata_b, rng)
        ratio_a, ratio_b = ratio(num_a, den_a, resample_a), ratio(num_b, den_b, resample_b)
        # A resample with no impressions has no ratio, so it is left out rather than scored as zero.
        if ratio_a is not None and ratio_b is not None:
            differences.append(ratio_a - ratio_b)
    full_ratio_a, full_ratio_b = ratio(num_a, den_a, indices_a), ratio(num_b, den_b, indices_b)
    if full_ratio_a is None or full_ratio_b is None or not differences:
        raise ValueError("a period has no impressions: no ratio to compare")
    observed = full_ratio_a - full_ratio_b
    kept = len(differences)
    low, high = (1 - level) / 2, 1 - (1 - level) / 2
    ordered = sorted(differences)
    quantile = lambda share: ordered[min(len(ordered) - 1, max(0, int(share * len(ordered))))]
    crossing = sum(1 for difference in differences if (difference <= 0) == (observed > 0)) if observed else kept
    return {"diff": observed, "ci": (quantile(low), quantile(high)), "p": min(1.0, 2 * (crossing + 1) / (kept + 1)),
            "level": level, "dropped": n - kept}


def two_proportion(c1, n1, c0, n0):
    """Classic two-proportion z test. It treats every impression as independent. Search data is not, because a
    query's impressions move together, so it overstates certainty. Use bootstrap_ratio for decisions and this for
    reference."""
    if not n1 or not n0:
        raise ValueError("no impressions")
    rate_now, rate_before = c1 / n1, c0 / n0
    pooled_rate = (c1 + c0) / (n1 + n0)
    standard_error = math.sqrt(pooled_rate * (1 - pooled_rate) * (1 / n1 + 1 / n0)) if 0 < pooled_rate < 1 else 0.0
    z = (rate_now - rate_before) / standard_error if standard_error else 0.0
    return {"diff": rate_now - rate_before, "z": z, "p": math.erfc(abs(z) / math.sqrt(2))}


def change_point(values, days=None, min_len=7, n=2000, seed=17):
    """The split that best separates the series into a higher and a lower run of days, with at least min_len days
    each side. The p-value is how often a weekday-preserving reshuffle of the days produces a split at least as
    strong. Splits are scored on ranks with Pettitt's statistic, so one extreme day moves the score by one rank and not
    by its size. Before and after are medians for the same reason."""
    if len(values) < 2 * min_len:
        return None
    count = len(values)
    order = sorted(range(count), key=lambda i: values[i])
    ranks = [0.0] * count
    start = 0
    while start < count:
        # Tied values share their average rank.
        end = start
        while end + 1 < count and values[order[end + 1]] == values[order[start]]:
            end += 1
        for position in range(start, end + 1):
            ranks[order[position]] = (start + end) / 2 + 1
        start = end + 1

    def best_split(series):
        running_sum, best_index, best_score = 0.0, None, -1.0
        for split in range(1, len(series)):
            running_sum += series[split - 1]
            if split < min_len or len(series) - split < min_len:
                continue
            score = abs(2 * running_sum - split * (len(series) + 1))
            if score > best_score:
                best_index, best_score = split, score
        return best_index, best_score

    # The reshuffles permute the ranks. That gives the same statistic and the same p as permuting the values.
    split_index, split_score = best_split(ranks)
    strata = _strata(days)
    rng = random.Random(seed)
    hits = 0
    for _ in range(n):
        if strata is None:
            shuffled = ranks[:]
            rng.shuffle(shuffled)
        else:
            by_weekday = {}
            for rank, weekday in zip(ranks, strata):
                by_weekday.setdefault(weekday, []).append(rank)
            for group in by_weekday.values():
                rng.shuffle(group)
            iterators = {weekday: iter(group) for weekday, group in by_weekday.items()}
            shuffled = [next(iterators[weekday]) for weekday in strata]
        if best_split(shuffled)[1] >= split_score - 1e-12:
            hits += 1
    return {"index": split_index, "day": days[split_index] if days else split_index,
            "before": statistics.median(values[:split_index]), "after": statistics.median(values[split_index:]),
            "p": (hits + 1) / (n + 1)}


def holm(pvals):
    """Holm-Bonferroni adjusted p-values, in the order given."""
    count = len(pvals)
    order = sorted(range(count), key=lambda i: pvals[i])
    adjusted = [0.0] * count
    running_max = 0.0
    for rank, index in enumerate(order):
        running_max = max(running_max, min(1.0, (count - rank) * pvals[index]))
        adjusted[index] = running_max
    return adjusted


def describe(p, alpha):
    """Plain words for a p-value at the stated level."""
    return (f"beyond normal day-to-day variation (p={p:.3f} < {alpha})" if p < alpha
            else f"within normal day-to-day variation (p={p:.3f}, not below {alpha})")


def box(values):
    """Five-number summary for box plots."""
    ordered = sorted(values)
    quartile = lambda index: statistics.quantiles(ordered, n=4)[index] if len(ordered) >= 2 else ordered[0]
    return {"min": ordered[0], "q1": quartile(0), "median": statistics.median(ordered), "q3": quartile(2), "max": ordered[-1]}


def expected_by_weekday(base_days, base_values, target_days):
    """Expected value for each target day: the mean of the baseline days on the same weekday, None if there are none."""
    import datetime as dt
    by_weekday = {}
    for day, value in zip(base_days, base_values):
        by_weekday.setdefault(dt.date.fromisoformat(day).weekday(), []).append(value)
    target_weekdays = (dt.date.fromisoformat(day).weekday() for day in target_days)
    return [(_mean(by_weekday[weekday]) if weekday in by_weekday else None) for weekday in target_weekdays]


def stratified_rank_test(a, b, days_a, days_b, n=10000, seed=19):
    """Robust two-sided test that group a sits lower or higher than group b, within weekdays. Each value is ranked
    among its weekday's values with ties averaged and scaled to 0..1. The mean scaled rank of a is compared with what
    a within-weekday reshuffle gives. A single spike day counts as one rank, not as its size."""
    import datetime as dt
    weekdays_a = [dt.date.fromisoformat(day).weekday() for day in days_a]
    weekdays_b = [dt.date.fromisoformat(day).weekday() for day in days_b]
    strata = {}
    for value, weekday in zip(a, weekdays_a):
        strata.setdefault(weekday, ([], []))[0].append(value)
    for value, weekday in zip(b, weekdays_b):
        strata.setdefault(weekday, ([], []))[1].append(value)
    pools = []
    for values_a, values_b in strata.values():
        values = values_a + values_b
        order = sorted(range(len(values)), key=lambda i: values[i])
        ranks = [0.0] * len(values)
        start = 0
        while start < len(order):
            end = start
            while end + 1 < len(order) and values[order[end + 1]] == values[order[start]]:
                end += 1
            for position in range(start, end + 1):
                ranks[order[position]] = ((start + end) / 2 + 1) / (len(values) + 1)
            start = end + 1
        pools.append((ranks, len(values_a)))
    count_a = sum(size_a for _ranks, size_a in pools)
    if not count_a:
        raise ValueError("no recent days")
    mean_rank_of_a = lambda: sum(sum(ranks[:size_a]) for ranks, size_a in pools) / count_a
    observed = sum(sum(ranks[:size_a]) for ranks, size_a in pools) / count_a
    centre = sum(sum(ranks) / len(ranks) * size_a for ranks, size_a in pools) / count_a
    rng = random.Random(seed)
    hits = 0
    for _ in range(n):
        for ranks, _size_a in pools:
            rng.shuffle(ranks)
        if abs(mean_rank_of_a() - centre) >= abs(observed - centre) - 1e-12:
            hits += 1
    return {"mean_rank": observed, "expected_rank": centre, "p": (hits + 1) / (n + 1)}


def median_by_weekday(base_days, base_values, target_days):
    """Expected value for each target day: the MEDIAN of the baseline days on the same weekday, robust to spikes."""
    import datetime as dt
    by_weekday = {}
    for day, value in zip(base_days, base_values):
        by_weekday.setdefault(dt.date.fromisoformat(day).weekday(), []).append(value)
    target_weekdays = (dt.date.fromisoformat(day).weekday() for day in target_days)
    return [(statistics.median(by_weekday[weekday]) if weekday in by_weekday else None) for weekday in target_weekdays]
