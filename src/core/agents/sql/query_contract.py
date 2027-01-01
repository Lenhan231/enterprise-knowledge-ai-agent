"""AST checks that generated SQL covers the supported parts of a typed request."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from sqlglot import exp, parse_one

from core.agents.sql.metric_ontology import get_metric_definition
from core.agents.sql.sql_validation import APPROVED_DATE_COLUMNS, SQLValidationError
from core.agents.sql.query_intent import QueryIntent


@dataclass(frozen=True)
class QueryContractResult:
    status: str
    issues: tuple[str, ...] = ()


class QueryContractError(SQLValidationError):
    """Generated SQL is safe to parse but does not satisfy the user's intent."""


def _sources(tree):
    result = {}
    for table in tree.find_all(exp.Table):
        if table.db and table.name:
            result[table.alias_or_name.casefold()] = f'{table.db}.{table.name}'.casefold()
            result[table.name.casefold()] = f'{table.db}.{table.name}'.casefold()
    return result


def _column_key(column, aliases, schema_sources):
    name = column.name.casefold()
    table = column.table.casefold() if column.table else ''
    source = aliases.get(table) if table else None
    if source:
        return source, name
    if table and table in schema_sources:
        return table, name
    candidates = [source for source, columns in schema_sources.items() if name in columns]
    return (candidates[0], name) if len(candidates) == 1 else (None, name)


def _parameter_value(node, parameters):
    if isinstance(node, exp.Cast) and node.to.this == exp.DataType.Type.DATE:
        value = _parameter_value(node.this, parameters)
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            try:
                return date.fromisoformat(value)
            except ValueError:
                return _MISSING
        return _MISSING
    if isinstance(node, exp.Parameter):
        index = node.this.this if isinstance(node.this, exp.Literal) else None
        try:
            return parameters[int(index) - 1]
        except (TypeError, ValueError, IndexError):
            return _MISSING
    if isinstance(node, exp.Placeholder):
        return _MISSING
    if isinstance(node, exp.Literal):
        return node.this if node.is_string else float(node.this) if '.' in node.this else int(node.this)
    if isinstance(node, exp.Boolean):
        return node.this
    if isinstance(node, exp.Null):
        return None
    return _MISSING


_MISSING = object()


def _same_value(left, right):
    if isinstance(right, date):
        try:
            return date.fromisoformat(str(left)[:10]) == right
        except ValueError:
            return False
    return str(left).casefold() == str(right).casefold()


def _where_predicates(tree):
    for where in tree.find_all(exp.Where):
        stack = [where.this]
        while stack:
            node = stack.pop()
            if isinstance(node, exp.And):
                stack.extend((node.this, node.expression))
            else:
                yield node


def _filtered_columns(tree, aliases, schema_sources):
    for predicate in (*tree.find_all(exp.Where), *tree.find_all(exp.Having)):
        for column in predicate.find_all(exp.Column):
            yield _column_key(column, aliases, schema_sources)


def _field_matches(column, field, aliases, schema_sources):
    source, name = _column_key(column, aliases, schema_sources)
    expected = field.casefold().split('.')
    if len(expected) == 3:
        return source == '.'.join(expected[:2]) and name == expected[2]
    if len(expected) == 2 and expected[0] == 'commerce':
        return source == field.casefold() and name == expected[1]
    return name == expected[-1]


def _filter_present(item, tree, aliases, schema_sources, parameters):
    node_type = {
        'eq': exp.EQ, 'ne': exp.NEQ, 'lt': exp.LT, 'lte': exp.LTE,
        'gt': exp.GT, 'gte': exp.GTE,
    }.get(item.operator)
    for node in _where_predicates(tree):
        if item.operator in {'is_null', 'is_not_null'}:
            if not isinstance(node, (exp.Is, exp.Not)):
                continue
            column = node.this if isinstance(node, exp.Is) else node.this.this if isinstance(node.this, exp.Is) else None
            if isinstance(column, exp.Column) and _field_matches(column, item.field, aliases, schema_sources):
                return (item.operator == 'is_null') == isinstance(node, exp.Is)
            continue
        if item.operator == 'in':
            if not isinstance(node, exp.In) or not isinstance(node.this, exp.Column):
                continue
            if not _field_matches(node.this, item.field, aliases, schema_sources):
                continue
            values = [_parameter_value(value, parameters) for value in node.expressions]
            if all(value is not _MISSING for value in values):
                expected = item.value if isinstance(item.value, list) else [item.value]
                return len(values) == len(expected) and all(any(_same_value(a, b) for b in expected) for a in values)
        if node_type and isinstance(node, node_type) and isinstance(node.this, exp.Column):
            if not _field_matches(node.this, item.field, aliases, schema_sources):
                continue
            actual = _parameter_value(node.expression, parameters)
            if actual is not _MISSING and _same_value(actual, item.value):
                return True
    return False


def _projection_and_groups(tree, field, aliases, schema_sources):
    projected = grouped = False
    for select in tree.find_all(exp.Select):
        selections = [node.this if isinstance(node, exp.Alias) else node for node in select.expressions]
        matches = [isinstance(node, exp.Column) and _field_matches(node, field, aliases, schema_sources)
                   for node in selections]
        projected |= any(matches)
        group = select.args.get('group')
        for node in group.expressions if group else ():
            if isinstance(node, exp.Literal) and node.is_int:
                index = int(node.this) - 1
                grouped |= 0 <= index < len(matches) and matches[index]
            elif isinstance(node, exp.Column):
                grouped |= _field_matches(node, field, aliases, schema_sources)
    return projected, grouped


def _time_grain_present(tree, grain, intent, aliases, schema_sources):
    date_columns = _date_columns(intent)

    def is_requested_truncation(node):
        if isinstance(node, exp.Alias):
            node = node.this
        while isinstance(node, exp.Cast):
            node = node.this
        if grain == 'day' and isinstance(node, exp.Column):
            return _column_key(node, aliases, schema_sources) in date_columns  # these columns hold dates, one per day
        if not isinstance(node, exp.TimestampTrunc):
            return False
        unit = node.args.get('unit')
        column = node.this
        if (not isinstance(unit, exp.Var) or unit.this.casefold() != grain
                or not isinstance(column, exp.Column)):
            return False
        return _column_key(column, aliases, schema_sources) in date_columns

    # The grouping may sit in a single CTE whose column the outer query returns.
    if (not tree.args.get('group') and len(tree.ctes) == 1 and isinstance(tree.ctes[0].this, exp.Select)
            and isinstance(tree.args.get('from_') and tree.args['from_'].this, exp.Table)
            and tree.args['from_'].this.name == tree.ctes[0].alias and not tree.args.get('joins')):
        inner = tree.ctes[0].this
        names = {item.alias_or_name for item in inner.selects if is_requested_truncation(item)}
        if any(isinstance(item.unalias(), exp.Column) and item.unalias().name in names for item in tree.selects):
            tree = inner

    selected = any(is_requested_truncation(expression)
                   for expression in tree.selects)
    group = tree.args.get('group')
    grouped = False
    if group:
        for expression in group.expressions:
            if isinstance(expression, exp.Literal) and expression.is_int:
                index = int(expression.this) - 1
                if 0 <= index < len(tree.selects):
                    expression = tree.selects[index]
            elif isinstance(expression, exp.Column) and not expression.table:
                # GROUP BY may name an output alias.
                expression = next((item for item in tree.selects
                                   if isinstance(item, exp.Alias) and item.alias == expression.name), expression)
            if is_requested_truncation(expression):
                grouped = True
                break
    return selected, grouped


def _date_columns(intent):
    if re.search(r'\border_date\b|\borders?\s+(?:placed|created)\s+(?:in|from|between|during|on)\b|ngày đặt(?: đơn| hàng)?',
                 intent.original_question, re.I):
        return {('commerce.orders', 'order_date')}
    if 'delivery_time' in intent.metrics and re.search(
            r'\bdelivered\s+(?:in|during|between|on)\b|giao thành công\s+(?:trong|vào|từ|giữa)\b|\bdelivery_date\b',
            intent.original_question, re.I):
        return {('commerce.shipments', 'delivery_date')}
    columns = set()
    for metric in intent.metrics:
        dimensions = set(get_metric_definition(metric).get('dimensions', ()))
        columns.update(pair for pair in APPROVED_DATE_COLUMNS if pair[1] in dimensions)
    if not columns:
        columns.update(APPROVED_DATE_COLUMNS)
    return columns


def _date_bound_present(tree, columns, aliases, schema_sources, parameters, operator, expected):
    kind = {'gte': exp.GTE, 'lt': exp.LT}.get(operator)
    for node in _where_predicates(tree):
        if not isinstance(node, kind) or not isinstance(node.this, exp.Column):
            continue
        if _column_key(node.this, aliases, schema_sources) not in columns:
            continue
        value = _parameter_value(node.expression, parameters)
        if value is not _MISSING and _same_value(value, expected):
            return True
    return False


def _separate_periods_present(tree, intervals, columns, aliases, schema_sources, parameters):
    """One WHERE condition made only of the requested periods: (d >= a AND d < b) OR (d >= c AND d < d2)."""
    expected = {(interval.start, interval.end_exclusive) for interval in intervals}

    def period(node):
        node = node.unnest()
        if not isinstance(node, exp.And):
            return None
        bounds = {}
        for side in (node.this.unnest(), node.expression.unnest()):
            if not isinstance(side, (exp.GTE, exp.LT)) or not isinstance(side.this, exp.Column):
                return None
            if _column_key(side.this, aliases, schema_sources) not in columns:
                return None
            bounds[type(side)] = _parameter_value(side.expression, parameters)
        if set(bounds) != {exp.GTE, exp.LT} or _MISSING in bounds.values():
            return None
        return next((pair for pair in expected
                     if _same_value(bounds[exp.GTE], pair[0]) and _same_value(bounds[exp.LT], pair[1])), None)

    for where in tree.find_all(exp.Where):
        for node in where.this.unnest().flatten() if isinstance(where.this.unnest(), exp.And) else (where.this,):
            node = node.unnest()
            if isinstance(node, exp.Or) and {period(branch) for branch in node.flatten()} == expected:
                return True
    # Periods that touch may also be read as one span; the month grouping then keeps them apart.
    ordered = sorted(expected)
    return (all(left[1] == right[0] for left, right in zip(ordered, ordered[1:]))
            and _date_bound_present(tree, columns, aliases, schema_sources, parameters, 'gte', ordered[0][0])
            and _date_bound_present(tree, columns, aliases, schema_sources, parameters, 'lt', ordered[-1][1]))


def _join_present(tree, left, right, aliases, schema_sources):
    for join in tree.find_all(exp.Join):
        on = join.args.get('on')
        if not on:
            continue
        for node in on.find_all(exp.EQ):
            if not isinstance(node.this, exp.Column) or not isinstance(node.expression, exp.Column):
                continue
            pair = {_column_key(node.this, aliases, schema_sources),
                    _column_key(node.expression, aliases, schema_sources)}
            if pair == {left, right}:
                return True
    return False


def verify_query_contract(intent: QueryIntent, sql: str, parameters, schema: dict[str, set[str]]) -> QueryContractResult:
    """Verify requested scope and ranking shape; metric formula confidence is reported separately."""
    try:
        tree = parse_one(sql, read='postgres')
    except Exception as error:
        return QueryContractResult('inconclusive', (f'SQL AST could not be checked: {type(error).__name__}',))
    aliases = _sources(tree)
    schema_sources = {table.casefold(): {column.casefold() for column in columns}
                      for table, columns in schema.items()}
    actual_sources = set(aliases.values())
    issues = []
    for source in intent.requested_sources:
        if source.provenance == 'ontology_required' and source.name.casefold() not in actual_sources:
            issues.append(f"Required source missing: {source.name}")
    if intent.explicit_source_restriction:
        allowed = {source.name.casefold() for source in intent.requested_sources}
        excess = actual_sources - allowed
        if excess:
            issues.append('SQL broadens the explicit source restriction: ' + ', '.join(sorted(excess)))

    if (intent.operation == 'aggregate' and intent.metrics and not intent.dimensions and not intent.time_grain
            and not tree.find(exp.AggFunc)):
        issues.append('The requested total is not aggregated; return the metric formula, not its source rows')

    date_names = {name for _, name in _date_columns(intent)}
    for dimension in intent.dimensions:
        if intent.time_grain and dimension.rsplit('.', 1)[-1].casefold() in date_names | {intent.time_grain}:
            continue  # the same request as the time grain, which is checked below
        projected, grouped = _projection_and_groups(tree, dimension, aliases, schema_sources)
        if not projected or (intent.operation != 'list' and not grouped):
            issues.append(f'Requested dimension is not selected and grouped: {dimension}')

    for item in intent.filters:
        if not _filter_present(item, tree, aliases, schema_sources, parameters):
            issues.append(f'Requested filter is missing or changed: {item.field} {item.operator}')

    if intent.time_scope and (intent.time_scope.mode == 'range' or (
            intent.time_scope.mode == 'comparison' and len(intent.time_scope.ranges) > 1)):
        columns = _date_columns(intent)
        ranges = intent.time_scope.ranges
        # Several periods in one condition are only told apart when the rows are grouped by time.
        together = len(ranges) > 1 and intent.time_grain and _separate_periods_present(
            tree, ranges, columns, aliases, schema_sources, parameters)
        for interval in () if together else ranges:
            if (not _date_bound_present(tree, columns, aliases, schema_sources, parameters, 'gte', interval.start)
                    or not _date_bound_present(tree, columns, aliases, schema_sources, parameters,
                                               'lt', interval.end_exclusive)):
                issues.append(f'Requested half-open date range is missing: {interval.start}/{interval.end_exclusive}')
    elif intent.time_scope and intent.time_scope.mode == 'all':
        filtered_columns = set(_filtered_columns(tree, aliases, schema_sources))
        if filtered_columns & APPROVED_DATE_COLUMNS:
            issues.append('An unrestricted time scope must not add a date predicate')
    elif intent.time_scope and intent.time_scope.mode not in {'all', 'unknown'}:
        return QueryContractResult('inconclusive', (f"Time mode {intent.time_scope.mode} is not verifiable here.",))

    if intent.time_grain:
        selected, grouped = _time_grain_present(tree, intent.time_grain, intent, aliases, schema_sources)
        if not selected or not grouped:
            issues.append(f'Requested {intent.time_grain} time grain is not projected and grouped.')

    if intent.ranking:
        order = tree.args.get('order')
        if not order or not order.expressions:
            issues.append('Requested ranking order is missing')
        else:
            first = order.expressions[0]
            expected_desc = intent.ranking.direction == 'desc'
            if bool(first.args.get('desc')) != expected_desc:
                issues.append('Requested ranking direction changed')
            if intent.ranking.limit is not None:
                limit = tree.args.get('limit')
                try:
                    actual_limit = int(limit.expression.this)
                except (AttributeError, TypeError, ValueError):
                    actual_limit = None
                if actual_limit != intent.ranking.limit:
                    issues.append('Requested ranking limit changed')

    if intent.geographic_coverage == 'all':
        if any(name == 'region' for _, name in _filtered_columns(tree, aliases, schema_sources)):
            issues.append('All-region coverage must not add a region predicate')

    if intent.geographic_basis in {'order_destination', 'customer_profile'}:
        address = ('commerce.orders', 'zip') if intent.geographic_basis == 'order_destination' else ('commerce.customers', 'zip')
        if not _join_present(tree, address, ('commerce.geography', 'zip'), aliases, schema_sources):
            issues.append('Geographic ZIP join does not match the selected attribution basis')

    return QueryContractResult('incomplete' if issues else 'verified', tuple(issues))


def require_query_contract(intent: QueryIntent, sql: str, parameters, schema: dict[str, set[str]]) -> None:
    result = verify_query_contract(intent, sql, parameters, schema)
    if result.status != 'verified':
        raise QueryContractError('Semantic contract ' + result.status + ': ' + '; '.join(result.issues))
