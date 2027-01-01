"""Combine authorized evidence with stable citations and explicit coverage gaps."""
import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from core.agents.runtime import generate, generate_with_codex_cli
from core.models.agents import AgentResult
from core.prompts.agents import SYNTHESIS_PROMPT
from core.agents.knowledge.arithmetic import verified_results

_VIETNAMESE_TEXT = re.compile(
    r'[ăâđêôơưáàảãạấầẩẫậắằẳẵặéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ]',
    re.IGNORECASE,
)


def _is_vietnamese(text):
    return bool(_VIETNAMESE_TEXT.search(text))


def _number_options(text):
    numbers = []
    pattern = r'(?<!\w)[+-]?(?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)*(?:[eE][+-]?\d+)?)(?:%?)'
    for token in re.findall(pattern, text):
        token = re.sub(r'[ \u00a0\u202f]', '', token).rstrip('%')
        options = set()
        if '.' in token and ',' in token:
            decimal = '.' if token.rfind('.') > token.rfind(',') else ','
            token = token.replace(',' if decimal == '.' else '.', '').replace(decimal, '.')
        elif re.fullmatch(r'[+-]?\d{1,3}(?:[.,]\d{3})+', token):
            options.add(Decimal(token.replace('.', '').replace(',', '')))
        try:
            options.add(Decimal(token.replace(',', '.')))
        except InvalidOperation:
            pass
        numbers.append(options)
    return numbers


_MULTIPLIERS = {'tỷ': 10**9, 'tỉ': 10**9, 'triệu': 10**6, 'tr': 10**6, 'nghìn': 10**3, 'ngàn': 10**3, 'k': 10**3}
_SHORTHAND = re.compile(r'(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(tỷ|tỉ|triệu|tr|nghìn|ngàn|k)(\d)?(?!\w)', re.IGNORECASE)
# A unit between operands ('4.000.000 VND + 1.500.000 VND = ...') would otherwise hide the equality.
_UNITS = re.compile(r'(?<=\d)\s*(?:VNĐ|VND|đồng|USD)(?!\w)', re.IGNORECASE)


def _shorthand_amounts(text):
    """'18 triệu' -> 18000000, '4tr5' -> 4500000, so a full amount in the answer matches a shorthand source."""
    amounts = set()
    for number, unit, tail in _SHORTHAND.findall(text):
        scale = _MULTIPLIERS[unit.lower()]
        for options in _number_options(number):
            amounts.update(value * scale + (int(tail) * scale // 10 if tail else 0) for value in options)
    return amounts


def _supported_numbers(answer, inputs, question):
    # Generated specialist prose is not an authority for facts in final synthesis.
    facts = [{'rows': item['data'].get('rows', []),
              'content': [e.get('content') for e in item['evidence']]} for item in inputs]
    source = json.dumps(facts, ensure_ascii=False, default=str) + question
    # Results of equalities that check exactly are derived, not invented; their operands must still be sourced.
    plain = _UNITS.sub('', answer)
    source_numbers = _number_options(source + ' ' + ' '.join(verified_results(plain)))
    allowed = set().union(*source_numbers, _shorthand_amounts(source)) if source_numbers else _shorthand_amounts(source)
    return all(options & allowed for options in _number_options(re.sub(r'\[S\d+\]', '', answer)))


def _null_sql_findings(inputs, question):
    """Explain aggregate NULLs without claiming that they mean zero or no matching rows."""
    sql_items = [item for item in inputs if item['agent'] == 'sql']
    null_columns = set()
    citations = []
    for item in sql_items:
        rows = item['data'].get('rows', [])
        if not rows:
            continue
        citations.extend(e['citation_id'] for e in item['evidence'])
        for column in rows[0]:
            if all(row.get(column) is None for row in rows):
                null_columns.add(column)
    if not null_columns or not citations:
        return None
    refs = ' '.join(f'[{citation}]' for citation in dict.fromkeys(citations))
    columns = ', '.join(sorted(null_columns))
    if _is_vietnamese(question):
        return (f"Truy vấn đã chạy nhưng kết quả {columns} là NULL {refs}. "
                "Điều này không đồng nghĩa với doanh thu bằng không; kết quả hiện tại chưa cho biết "
                "không có bản ghi phù hợp hay các bản ghi đều thiếu giá trị này.")
    return (f"The query completed, but {columns} is NULL {refs}. "
            "This does not mean the value is zero; the result does not distinguish "
            "between no matching rows and matching rows with missing values.")


# Result columns as a reader would name them; other columns lose only their underscores.
_COLUMN_LABELS = {
    'revenue': ('Doanh thu', 'Revenue'), 'product_revenue': ('Doanh thu', 'Revenue'),
    'cogs': ('Giá vốn', 'COGS'), 'gross_profit': ('Lợi nhuận gộp', 'Gross profit'),
    'order_count': ('Số đơn hàng', 'Orders'), 'total_orders': ('Số đơn hàng', 'Orders'),
    'average_order_value': ('Giá trị đơn hàng trung bình', 'Average order value'),
    'customer_count': ('Số khách hàng', 'Customers'), 'total_customers': ('Số khách hàng', 'Customers'),
    'product_count': ('Số sản phẩm', 'Products'), 'total_products': ('Số sản phẩm', 'Products'),
    'observed_product_count': ('Số sản phẩm trong kho', 'Products in the stock records'),
    'stock_on_hand': ('Tồn kho', 'Stock on hand'), 'return_rate': ('Tỷ lệ trả hàng', 'Return rate'),
    'month': ('Tháng', 'Month'), 'date': ('Ngày', 'Date'), 'day': ('Ngày', 'Day'), 'year': ('Năm', 'Year'),
    'snapshot_date': ('Ngày chốt kho', 'Snapshot date'), 'category': ('Danh mục', 'Category'),
    'product_name': ('Sản phẩm', 'Product'), 'product_id': ('Mã sản phẩm', 'Product ID'),
}


def _column_label(column, vietnamese):
    labels = _COLUMN_LABELS.get(column.casefold())
    return labels[0 if vietnamese else 1] if labels else column.replace('_', ' ')


def _display_value(column, value, vietnamese):
    """Dates without an empty clock time, and measures with thousands separators; anything else is unchanged."""
    if isinstance(value, datetime) and not (value.hour or value.minute or value.second):
        value = value.date()
    if isinstance(value, date) and not isinstance(value, datetime):
        if column.casefold() == 'month' and value.day == 1:
            return f'{value:%m/%Y}'
        return f'{value:%d/%m/%Y}' if vietnamese else value.isoformat()
    if isinstance(value, (Decimal, float)) and abs(value) >= 10_000:
        return format(Decimal(str(value)), ',f')
    return value


def _display_rows(rows, vietnamese):
    return [{column: _display_value(column, value, vietnamese) for column, value in row.items()}
            if isinstance(row, dict) else row for row in rows]


def _shortened_notice(inputs, shown_rows, vietnamese):
    """Say so when an answer was written from only the first rows of a longer result."""
    cut = [(min(shown, len(rows)), len(rows)) for item, shown in zip(inputs, shown_rows)
           if (rows := item['data'].get('rows') if isinstance(item['data'], dict) else None) and len(rows) > shown]
    if not cut:
        return ''
    counts = ', '.join(f'{shown}/{total}' for shown, total in cut)
    return (f'\n\nCâu trả lời chỉ dựa trên {counts} dòng đầu; xem đủ trong bảng Kết quả bên dưới.' if vietnamese
            else f'\n\nThis answer uses only the first {counts} rows; see Results for all of them.')


def _synthesis_context(inputs, vietnamese=False):
    """Keep LLM context bounded while leaving complete query rows in the returned Results data."""
    row_limit = 20
    while True:
        compact = []
        for item in inputs:
            data = item['data']
            if isinstance(data, dict) and isinstance(data.get('rows'), list):
                rows = data['rows']
                compact_data = {'rows': _display_rows(rows[:row_limit], vietnamese), 'rows_truncated': len(rows) > row_limit}
                if 'query_status' in data:
                    compact_data['query_status'] = data['query_status']
            else:
                compact_data = data
            evidence = [{key: source[key] for key in ('citation_id', 'source_type', 'source', 'content')
                         if source.get(key) is not None}
                        for source in item['evidence']]
            compact.append({**item, 'data': compact_data, 'evidence': evidence})
        serialized = json.dumps(compact, ensure_ascii=False, default=str)
        if len(serialized) <= 32_000 or row_limit == 1:
            return compact, serialized
        row_limit = max(1, row_limit // 2)


def _scalar_sql_finding(item, question):
    rows = item['data'].get('rows', [])
    if len(rows) != 1:
        return None
    values = [(name, value) for name, value in rows[0].items()
              if value is not None and isinstance(value, (int, float, Decimal)) and not isinstance(value, bool)]
    citations = [e['citation_id'] for e in item['evidence'] if e.get('citation_id')]
    if len(values) != 1 or not citations:
        return None
    column, value = values[0]
    try:
        rendered = format(Decimal(str(value)), ',f')
    except InvalidOperation:
        return None
    refs = ' '.join(f'[{citation}]' for citation in citations)
    parameters = item['data'].get('parameters') or []
    period = ''
    result_month = rows[0].get('month')
    if result_month is not None:
        try:
            month = date.fromisoformat(str(result_month)[:10])
            period = f' tháng {month.month} năm {month.year}'
        except ValueError:
            pass
    if not period and len(parameters) >= 2:
        try:
            start = date.fromisoformat(str(parameters[0])[:10])
            end = date.fromisoformat(str(parameters[1])[:10])
            if start.month == start.day == end.month == end.day == 1 and end.year == start.year + 1:
                period = f' năm {start.year}'
            elif start.day == end.day == 1 and (end.year, end.month) == (
                    start.year + (start.month == 12), start.month % 12 + 1):
                period = f' tháng {start.month} năm {start.year}'
        except ValueError:
            pass
    vietnamese = _is_vietnamese(question)
    if snapshot := rows[0].get('snapshot_date'):
        try:
            day = _display_value('snapshot_date', date.fromisoformat(str(snapshot)[:10]), vietnamese)
            period = f' (ngày {day})' if vietnamese else f' (as of {day})'
        except ValueError:
            pass
    return f'{_column_label(column, vietnamese)}{period}: {rendered} {refs}.'


def _unverified_metric_sql_finding(item, question):
    """Show executed rows directly when metric validation was inconclusive."""
    if (item.get('metric_validation') or {}).get('status') != 'unverified':
        return None
    rows = item['data'].get('rows', [])
    citations = list(dict.fromkeys(e['citation_id'] for e in item['evidence'] if e.get('citation_id')))
    if not rows or not citations:
        return None
    refs = ' '.join(f'[{citation}]' for citation in citations)
    vietnamese = _is_vietnamese(question)
    if vietnamese:
        heading = f'Kết quả {refs}:'
        caveat = 'Cách tính này do AI lập theo câu hỏi, chưa phải chỉ số đã được duyệt.'
    else:
        heading = f'SQL results (metric unverified) {refs}:'
        caveat = 'These rows reflect the query formula; the metric is not an approved business definition.'
    if len(rows) == 1 and len(rows[0]) == 1 and (single := _scalar_sql_finding(item, question)):
        return f'{single}\n\n{caveat}'
    return f'{heading}\n\n{_markdown_sql_findings(rows[:10], vietnamese)}\n\n{caveat}'


def _markdown_sql_findings(rows, vietnamese=False):
    if not rows:
        return '_No rows returned._'
    rows = _display_rows(rows, vietnamese)
    columns = list(dict.fromkeys(key for row in rows if isinstance(row, dict) for key in row))
    if not columns:
        return '\n'.join(f'- {json.dumps(row, ensure_ascii=False, default=str)}' for row in rows)

    def cell(value):
        if value is None:
            return 'NULL'
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False, default=str)
        return str(value).replace('|', r'\|').replace('\r\n', '<br>').replace('\n', '<br>').replace('\r', '<br>')

    header = '| ' + ' | '.join(cell(_column_label(column, vietnamese)) for column in columns) + ' |'
    divider = '| ' + ' | '.join('---' for _ in columns) + ' |'
    body = ['| ' + ' | '.join(cell(row.get(column)) for column in columns) + ' |'
            for row in rows if isinstance(row, dict)]
    return '\n'.join([header, divider, *body])


def _calendar_year_comparison_sql_finding(item, question):
    """Safely summarize exactly two requested year buckets if LLM synthesis fails."""
    if not re.search(r'\b(?:compare|comparison|versus|vs\.?|year.over.year)\b|so sánh|đối chiếu', question, re.I):
        return None
    years = sorted({int(value) for value in re.findall(r'\b((?:19|20)\d{2})\b', question)})
    rows = item['data'].get('rows', [])
    citations = [e['citation_id'] for e in item['evidence'] if e.get('citation_id')]
    if len(years) != 2 or len(rows) != 2 or not citations:
        return None
    year_column = next((key for key in rows[0] if key.casefold() in {'year', 'calendar_year'}), None)
    if year_column is None or any(year_column not in row for row in rows):
        return None
    try:
        by_year = {int(str(row[year_column])[:4]): row for row in rows}
    except (TypeError, ValueError):
        return None
    if set(by_year) != set(years):
        return None
    value_columns = [key for key in rows[0] if key != year_column and all(key in row for row in rows)]
    numeric_columns = []
    for column in value_columns:
        try:
            values = {year: Decimal(str(by_year[year][column])) for year in years}
        except (InvalidOperation, TypeError, ValueError):
            continue
        if all(by_year[year][column] is not None for year in years):
            numeric_columns.append((column, values))
    if len(numeric_columns) != 1:
        return None
    column, values = numeric_columns[0]
    earlier, later = years
    left = format(values[earlier], ',f')
    label = {'revenue': 'Doanh thu' if _is_vietnamese(question) else 'Revenue',
             'cogs': 'Giá vốn' if _is_vietnamese(question) else 'COGS'}.get(column.casefold(), column)
    refs = ' '.join(f'[{citation}]' for citation in citations)
    if values[later] == values[earlier]:
        if _is_vietnamese(question):
            return f'{label} hai năm {earlier} và {later} bằng nhau: {left} {refs}.'
        return f'{label} was equal in {earlier} and {later}: {left} {refs}.'
    if _is_vietnamese(question):
        higher, lower = (later, earlier) if values[later] > values[earlier] else (earlier, later)
        return (f'{label} năm {higher} cao hơn năm {lower}: '
                f'{format(values[higher], ",f")} so với {format(values[lower], ",f")} {refs}.')
    higher, lower = (later, earlier) if values[later] > values[earlier] else (earlier, later)
    return (f'{label} was higher in {higher} ({format(values[higher], ",f")}) '
            f'than in {lower} ({format(values[lower], ",f")}) {refs}.')


def _two_month_sql_finding(item, question):
    """Compare exactly two month rows of one measure; the difference is computed here, not by the model."""
    if not re.search(r'\b(?:compare|comparison|versus|vs\.?)\b|so sánh|đối chiếu|so với', question, re.I):
        return None
    rows = item['data'].get('rows', [])
    citations = [e['citation_id'] for e in item['evidence'] if e.get('citation_id')]
    if len(rows) != 2 or not citations or set(rows[0]) != set(rows[1]) or len(rows[0]) != 2:
        return None
    month_column = next((key for key in rows[0] if key.casefold() == 'month'), None)
    if month_column is None:
        return None
    column = next(key for key in rows[0] if key != month_column)
    try:
        (first, before), (second, after) = sorted(
            (date.fromisoformat(str(row[month_column])[:10]), Decimal(str(row[column]))) for row in rows)
    except (InvalidOperation, TypeError, ValueError):
        return None
    if first == second or not (before.is_finite() and after.is_finite()):
        return None
    vietnamese, change = _is_vietnamese(question), after - before
    percent = f' ({abs(change) / abs(before) * 100:.1f}%)' if before else ''
    refs = ' '.join(f'[{citation}]' for citation in citations)
    label = _column_label(column, vietnamese)
    if vietnamese:
        move = f'{"tăng" if change > 0 else "giảm"} {abs(change):,f}{percent}' if change else 'không đổi'
        return (f'{label} tháng {first.month} năm {first.year}: {before:,f}; tháng {second.month} năm {second.year}: '
                f'{after:,f}. Tháng {second.month} {move} so với tháng {first.month} {refs}.')
    move = f'{"up" if change > 0 else "down"} {abs(change):,f}{percent}' if change else 'unchanged'
    return f'{label} in {first:%B %Y}: {before:,f}; {second:%B %Y}: {after:,f}, {move} {refs}.'


def _months_of_year_sql_finding(item, question):
    """List one measure for each month of a named year, for the questions the SQL agent compiles itself."""
    from core.agents.sql.compiler_dispatch import _months_of_year_match

    match = _months_of_year_match(question)
    rows = item['data'].get('rows', [])
    citations = [e['citation_id'] for e in item['evidence'] if e.get('citation_id')]
    if match is None or not rows or not citations:
        return None
    metric, = match.metric_names
    start, end = match.parameters
    if any(set(row) != {'month', metric} for row in rows):
        return None
    try:
        months = sorted((date.fromisoformat(str(row['month'])[:10]), Decimal(str(row[metric]))) for row in rows)
    except (InvalidOperation, TypeError, ValueError):
        return None
    if (len({month for month, _ in months}) != len(months)
            or not all(start <= month < end and value.is_finite() for month, value in months)):
        return None
    refs = ' '.join(f'[{citation}]' for citation in citations)
    lines = '\n'.join(f'- {month:%m/%Y}: {value:,f}' for month, value in months)
    return f'{_column_label(metric, True)} theo tháng năm {start.year} {refs}:\n\n{lines}'


def _month_over_month_sql_finding(item, question):
    rows = item['data'].get('rows', [])
    if len(rows) != 1:
        return None
    row = rows[0]
    required = {'month', 'previous_month', 'revenue', 'previous_month_revenue', 'revenue_change'}
    citations = [e['citation_id'] for e in item['evidence'] if e.get('citation_id')]
    if not required <= set(row) or not citations or any(row[name] is None for name in required):
        return None
    try:
        current_date = date.fromisoformat(str(row['month'])[:10])
        previous_date = date.fromisoformat(str(row['previous_month'])[:10])
        current = format(Decimal(str(row['revenue'])), ',f')
        previous = format(Decimal(str(row['previous_month_revenue'])), ',f')
        change_value = Decimal(str(row['revenue_change']))
        change = format(abs(change_value), ',f')
    except (InvalidOperation, TypeError, ValueError):
        return None
    refs = ' '.join(f'[{citation}]' for citation in citations)
    vietnamese = _is_vietnamese(question)
    if vietnamese:
        direction = 'tăng' if change_value > 0 else 'giảm' if change_value < 0 else 'không đổi'
        delta = f', {direction} {change} so với tháng trước' if change_value else ', không đổi so với tháng trước'
        return (f'Doanh thu tháng {current_date.month} năm {current_date.year}: {current}; '
                f'tháng {previous_date.month} năm {previous_date.year}: {previous}{delta} {refs}.')
    direction = 'increased' if change_value > 0 else 'decreased' if change_value < 0 else 'was unchanged'
    delta = f', {direction} by {change} versus {previous_date:%B %Y}' if change_value else ', unchanged versus the previous month'
    return (f'Revenue for {current_date:%B %Y}: {current}; {previous_date:%B %Y}: {previous}{delta} {refs}.')


def _failure_answer(outcomes, question):
    """Explain the strongest known failure without conflating validation and access errors."""
    failures = [outcome for outcome in outcomes if outcome.status not in {'complete', 'partial'}]
    errors = [(outcome.error_type or (outcome.result.metadata.get('error_type') if outcome.result else None),
               outcome.error_detail or (outcome.result.metadata.get('error_detail') if outcome.result else None))
              for outcome in failures]
    error_types = {kind for kind, _ in errors if kind}
    vietnamese = _is_vietnamese(question)
    if error_types & {'AnalyticsPermissionDenied', 'PermissionError'}:
        return ('Bạn không có quyền truy cập dữ liệu này.' if vietnamese
                else 'You do not have permission to access this data.')
    if 'SQLSecurityError' in error_types:
        return ('Truy vấn bị chặn vì không vượt qua kiểm tra an toàn SQL.' if vietnamese
                else 'The query was blocked because it did not pass SQL safety checks.')
    if (vietnamese and len(failures) == 1 and failures[0].result and failures[0].task.agent == 'sql'
            and _is_vietnamese(failures[0].result.answer)):
        return failures[0].result.answer  # the SQL agent already says what went wrong and what to ask instead
    validation_types = {'SQLValidationError', 'SQLSchemaMismatchError', 'MetricDefinitionError'}
    if error_types & validation_types:
        detail = next((detail for kind, detail in errors if kind in validation_types and detail), None)
        prefix = ('Truy vấn chưa chạy vì không vượt qua kiểm tra SQL.' if vietnamese
                  else 'The query was not run because it failed SQL validation.')
        return f'{prefix} {detail}' if detail and (not vietnamese or _is_vietnamese(detail)) else prefix
    if error_types & {'TimeoutError', 'InvocationBudget'}:
        return ('Yêu cầu hết thời gian xử lý trước khi hoàn tất.' if vietnamese
                else 'The request timed out before it could be completed.')
    if error_types & {'RateLimitError', 'APIConnectionError', 'ServiceUnavailableError', 'ConnectionError'}:
        return ('Dịch vụ xử lý đang quá tải hoặc tạm thời không kết nối được. Vui lòng thử lại.' if vietnamese
                else 'The processing service is busy or temporarily unavailable. Please try again.')
    if error_types & {'PlanningError', 'NoProgress'}:
        return ('Hệ thống chưa lập được kế hoạch truy vấn phù hợp cho yêu cầu này.' if vietnamese
                else 'The system could not create a suitable query plan for this request.')
    if len(failures) == 1 and failures[0].result:
        result = failures[0].result
        if result.metadata.get('failure_code') == 'conflicting_order_status':
            return result.answer
        query_status = result.data.get('query_status')
        if query_status == 'executed' and result.data.get('rows') == []:
            return ('Truy vấn đã chạy nhưng không tìm thấy dòng dữ liệu nào trong phạm vi đã chọn.' if vietnamese
                    else 'The query ran and found no matching rows in the selected scope.')
        if query_status == 'error':
            prefix = ('Database không hoàn tất được truy vấn.' if vietnamese
                      else 'The database did not complete the query.')
            detail = result.metadata.get('error_detail')
            return f'{prefix} {detail}' if detail and (not vietnamese or _is_vietnamese(detail)) else prefix
    return ('Chưa thể hoàn tất yêu cầu do một tác vụ xử lý thất bại hoặc hết thời gian.' if vietnamese
            else 'The request could not be completed because a task failed or timed out.')


async def assemble_response(request, plan, execution, provider):
    active = [execution.outcomes[t.id] for t in plan.tasks if t.id in execution.outcomes]
    usable = [o for o in active if o.result and o.result.evidence and o.status in {'complete', 'partial'}]
    missing = [o for o in active if o.status != 'complete']
    status = 'complete' if len(active) == len(plan.tasks) and not missing else ('partial' if usable else 'failed')
    if (len(plan.tasks) == len(active) == 1 and active[0].task.agent == 'sql' and active[0].status == 'empty'
            and active[0].result and active[0].result.data.get('query_status') == 'executed'):
        status = 'empty'
    clarification_options = []
    if not usable and any(o.status == 'clarification_required' for o in active):
        status = 'clarification_required'
        clarification_result = next((o.result for o in active
                                     if o.status == 'clarification_required' and o.result), None)
        if clarification_result:
            options = clarification_result.metadata.get('clarification_options', [])
            if isinstance(options, list):
                clarification_options = options
    evidence, inputs, data, limitations = [], [], {}, []
    generic_validation_limit = 'The generated query did not pass planning or SQL validation.'
    for task in plan.tasks:
        if task.id not in execution.outcomes:
            limitations.append(f'{task.agent} task {task.id}: incomplete.')
    for outcome in active:
        if outcome.result:
            result_limitations = outcome.result.metadata.get('limitations', [])
            if outcome.error_type or outcome.result.metadata.get('error_type'):
                result_limitations = [item for item in result_limitations if item != generic_validation_limit]
            limitations.extend(result_limitations)
            metric_validation = outcome.result.metadata.get('metric_validation')
            if isinstance(metric_validation, dict) and metric_validation.get('status') == 'unverified':
                if _is_vietnamese(request.question):
                    limitations.append('Định nghĩa metric chưa được xác minh; kết quả chỉ phản ánh công thức của truy vấn và không được xem là chỉ số nghiệp vụ chuẩn.')
                else:
                    limitations.append('The metric definition is unverified; results reflect the generated query and are not a canonical business metric.')
        if outcome.status != 'complete':
            if status != 'empty':
                limitations.append(f'{outcome.task.agent} task {outcome.task.id}: {outcome.status}.')
            if outcome.result:
                diagnostic = {key: value for key, value in outcome.result.data.items()
                              if key in {'sql', 'attempted_sql', 'parameters', 'query_status'}}
                if outcome.status == 'empty' and diagnostic.get('query_status') == 'executed':
                    diagnostic['rows'] = []
                if diagnostic:
                    data[outcome.task.agent] = diagnostic
    for outcome in usable:
        result = outcome.result
        mapping, local = {}, []
        for item in result.evidence:
            new_id = f'S{len(evidence) + 1}'
            if item.citation_id:
                mapping[item.citation_id] = new_id
            source = item.model_copy(update={'citation_id': new_id})
            evidence.append(source)
            local.append(source)
        answer = re.sub(r'\[(S\d+)\]', lambda m: f'[{mapping.get(m[1], "UNKNOWN")}]', result.answer)
        inputs.append({'task_id': outcome.task.id, 'agent': outcome.task.agent, 'answer': answer,
                       'data': result.data,
                       'metric_validation': result.metadata.get('metric_validation'),
                       'evidence': [e.model_dump() for e in local]})
        key = outcome.task.agent
        if key in data:
            key = 'task:' + outcome.task.id
        data[key] = result.data
    fallback = True
    answer = ''
    # The tables below stop at 10 rows and the monthly list shows all of them; synthesis says how many it read.
    shown_rows = [len(item['data']['rows']) if item['agent'] == 'sql'
                  and _months_of_year_sql_finding(item, request.question) else 10 for item in inputs]
    synthesized = False
    # A lone Knowledge task is the whole answer: keep its claim check and coverage outcome for the page.
    specialist = {}
    claim_checked = False
    if len(plan.tasks) == 1 and len(active) == 1 and active[0].task.agent == 'knowledge' and active[0].result:
        specialist = {key: active[0].result.metadata[key] for key in ('claim_verification', 'insufficient_context', 'search', 'nearest_documents', 'withheld_draft',
                                                                             'context_usage')
                      if key in active[0].result.metadata}
        claim_checked = (specialist.get('claim_verification') or {}).get('status') == 'supported'
    if clarification_options:
        specialist['clarification_options'] = clarification_options
    if len(usable) == 1 and len(plan.tasks) == 1 and status == 'complete':
        deterministic_answer = None
        if inputs[0]['agent'] == 'sql':
            if (inputs[0].get('metric_validation') or {}).get('status') == 'unverified':
                deterministic_answer = _unverified_metric_sql_finding(inputs[0], request.question)
            else:
                deterministic_answer = (_two_month_sql_finding(inputs[0], request.question)
                                        or _months_of_year_sql_finding(inputs[0], request.question)
                                        or _month_over_month_sql_finding(inputs[0], request.question)
                                        or _scalar_sql_finding(inputs[0], request.question))
        if deterministic_answer:
            answer, fallback = deterministic_answer, False
        elif inputs[0]['agent'] != 'sql':
            answer = inputs[0]['answer']
            fallback = bool(usable[0].result.metadata.get('fallback', False))
    if usable and not answer:
        synthesis_inputs, serialized = _synthesis_context(inputs, _is_vietnamese(request.question))
        if len(serialized) <= 32_000:
            prompt = SYNTHESIS_PROMPT.format(
                question=request.question,
                objective=plan.objective,
                limitations=json.dumps(limitations, ensure_ascii=False),
                results=serialized,
            )
            citation_ids_by_task = {
                item['task_id']: [source['citation_id'] for source in item['evidence']
                                  if source.get('citation_id')]
                for item in inputs
            }
            prompt += ('\nCitation IDs by task (use only these exact uppercase IDs for that task’s facts): '
                       + json.dumps(citation_ids_by_task, ensure_ascii=False))
            if any(isinstance(item.get('data'), dict) and item['data'].get('rows_truncated')
                   for item in synthesis_inputs):
                prompt += ('\nSome SQL datasets are row-limited in this synthesis context. Summarize only the '
                           'provided observations and do not claim they represent rows omitted from the context; '
                           'the complete query results remain available in the Results view.')
            for attempt in range(2):
                try:
                    if provider == 'codex_cli':
                        raw = await generate_with_codex_cli(prompt, timeout=55)
                    else:
                        raw = await generate(provider, prompt, timeout=20, max_output_tokens=400)
                except Exception:
                    break
                try:
                    draft = json.loads(raw.strip().removeprefix('```json').removesuffix('```').strip())
                    candidate = draft['answer']
                    if not isinstance(candidate, str) or not candidate.strip() or len(candidate) > 8000:
                        raise ValueError('Invalid synthesis')
                    candidate = re.sub(r'\[(s\d+)\]', lambda match: f'[{match[1].upper()}]', candidate,
                                       flags=re.IGNORECASE)
                    cited = set(re.findall(r'\[(S\d+)\]', candidate))
                    allowed = {e.citation_id for e in evidence}
                    if not cited or not cited <= allowed or set(draft['used_tasks']) != {o.task.id for o in usable}:
                        raise ValueError('Invalid citations or missing task coverage')
                    for item in inputs:
                        if not cited.intersection(e['citation_id'] for e in item['evidence']):
                            raise ValueError('Uncited task')
                    # This detects invented numeric tokens, not all possible semantic errors.
                    if not _supported_numbers(candidate, inputs, request.question):
                        raise ValueError('Unsupported numeric value')
                    answer, fallback, synthesized = candidate.strip(), False, True
                    break
                except Exception:
                    if attempt == 0:
                        prompt += (
                            '\nCorrection: your previous JSON did not pass citation, task-coverage, or numeric-grounding checks. '
                            'Return corrected JSON. Use only supplied numeric values, include every task_id exactly, '
                            'and do not add calculated quantities.'
                        )
    allowed = {e.citation_id for e in evidence}
    null_answer = _null_sql_findings(inputs, request.question)
    if null_answer and not answer:
        answer, fallback = null_answer, False
    if answer and (not re.search(r'\[S\d+\]', answer)
                   or not set(re.findall(r'\[(S\d+)\]', answer)) <= allowed or '[UNKNOWN]' in answer
                   # Knowledge's claim check already verified its answer against the cited text, which may spell a
                   # number out ('năm ngày' for '5 ngày'); the digit-matching check would reject a correct answer.
                   or (not claim_checked and not _supported_numbers(answer, inputs, request.question))):
        answer, fallback, synthesized = '', True, False
    if not answer:
        blocks = []
        scalar_answer = None
        answer = _null_sql_findings(inputs, plan.objective or request.question)
        for item in inputs:
            refs = ' '.join(f'[{e["citation_id"]}]' for e in item['evidence'])
            if item['agent'] == 'sql':
                if answer:
                    continue
                rows = item['data'].get('rows', [])
                unverified = _unverified_metric_sql_finding(item, request.question)
                if unverified:
                    scalar_answer = unverified
                    blocks.append(unverified)
                    continue
                scalar = (_calendar_year_comparison_sql_finding(item, request.question)
                          or _two_month_sql_finding(item, request.question)
                          or _months_of_year_sql_finding(item, request.question)
                          or _month_over_month_sql_finding(item, request.question)
                          or _scalar_sql_finding(item, request.question))
                if scalar:
                    scalar_answer = scalar
                    blocks.append(scalar)
                    continue
                blocks.append(f'SQL findings {refs}:\n' + _markdown_sql_findings(rows[:10], _is_vietnamese(request.question)))
                if len(rows) > 10:
                    limitations.append('Answer preview shows the first 10 rows; full returned rows remain in Results.')
            else:
                for source in item['evidence']:
                    excerpt = (source.get('content') or 'See the cited source.')[:1600]
                    blocks.append(f'Document evidence [{source["citation_id"]}]:\n> ' + excerpt.replace('\n', '\n> '))
        if scalar_answer and len(blocks) == 1:
            answer, fallback = scalar_answer, False
        elif blocks:
            answer = 'Evidence fallback — review the supported findings and gaps below.\n\n' + '\n\n'.join(blocks)
        elif status == 'clarification_required':
            answer = next(o.result.answer for o in active if o.status == 'clarification_required')
        elif ((specialist.get('insufficient_context') or 'claim_verification' in specialist)
              and active[0].status in {'empty', 'failed'} and active[0].result.answer.strip()):
            # "Not covered" or "withheld by the claim check" is Knowledge's own answer, not a system failure.
            answer, fallback = active[0].result.answer.strip(), False
            limitations = [item for item in limitations
                           if item != f'knowledge task {active[0].task.id}: {active[0].status}.']
        else:
            answer = _failure_answer(active, request.question)
    if synthesized:
        shown_rows = [len(item['data'].get('rows') or []) if isinstance(item['data'], dict) else 0
                      for item in synthesis_inputs]
    if usable and answer != null_answer:
        # Added by code after the number check, so it never depends on the model remembering to say it.
        answer += _shortened_notice(inputs, shown_rows, _is_vietnamese(request.question))
    if limitations:
        answer += '\n\nLimitations: ' + ' '.join(dict.fromkeys(limitations))
    agent_names = {task.agent for task in plan.tasks}
    route = 'hybrid' if len(agent_names) > 1 else ('analytics' if 'sql' in agent_names else 'knowledge')
    return AgentResult(answer=answer, agent=route, evidence=evidence, data=data,
                       metadata={'ok': status == 'complete', 'status': status, 'fallback': fallback,
                                 'limitations': list(dict.fromkeys(limitations)), 'selected_route': route,
                                 'task_trace': execution.trace, 'specialist_invocations': execution.invocations,
                                 'planning_fallback': plan.fallback, **specialist})
