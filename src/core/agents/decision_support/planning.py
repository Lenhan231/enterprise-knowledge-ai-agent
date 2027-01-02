"""Context-aware task decomposition; rules are only a narrow outage fallback."""
import json
import re
from datetime import date

from core.agents.language import is_vietnamese
from core.agents.runtime import CodexCLIProvider, generate, generate_with_local_codex
from core.models.agent_plan import AgentPlan
from core.prompts.agents import PLANNING_PROMPT, PLANNING_REPAIR_PROMPT


async def plan_request(request, provider, *, history=(), previous=None, report_headings=None, sql_schema=None,
                       selected_tools=None):
    from core.agents.decision_support.intent_classifier import IntentClassifier, is_product_profit_recommendation
    from core.agents.sql.compiler_dispatch import without_chart_words
    small_model = getattr(provider, 'small', False) is True
    intent = IntentClassifier.fallback(without_chart_words(request.question) if small_model else request.question)
    if not history and previous is None and report_headings is None:
        unresolved_reference = bool(re.search(
            r'\b(that|the other one|this one|those|them)\b|cái đó|cái còn lại|cái kia',
            request.question, re.I,
        ))
        if (not selected_tools or 'knowledge' not in selected_tools) and (
                (intent.intent == 'analytics' and intent.needs_sql and not intent.needs_knowledge
                 or small_model and re.search(r'bán chạy|best[- ]?sell', request.question, re.I))
                and not unresolved_reference):
            return AgentPlan(objective=request.question, fallback=True, tasks=[{
                'id': 'fallback', 'agent': 'sql', 'question': request.question}])
        # That model plans these for many minutes and then fails, so name the tab that can do them.
        tab = ('Dashboard' if intent.intent == 'dashboard' else 'Reports' if re.search(
            r'(?:viết|lập|tạo) báo cáo|(?:write|draft|generate|prepare|create) a report', request.question, re.I) else '')
        if small_model and tab:
            return AgentPlan(objective=request.question, clarification=(
                f'Mô hình nhỏ trên máy chủ đang trả lời nên ô chat không làm được việc này. Bạn mở tab {tab} ở thanh bên và gửi câu này ở đó nhé.'
                if is_vietnamese(request.question) else
                f'The small model on this server is answering, and the chat cannot do this with it. Please open the {tab} tab in the sidebar and send it there.'))
    from core.agents.sql.text_to_sql import APPROVED_COLUMNS
    latest_turn = history[-1] if history else {}
    latest_metrics = next((turn.get('metrics') for turn in reversed(history) if turn.get('metrics')), '')
    data = {'question': request.question, 'current_date': date.today().isoformat(),
            'history': history, 'previous': previous,
            'follow_up_context': {
                'prior_resolved_scope': latest_turn.get('scope') or latest_turn.get('question'),
                'prior_confirmed_sql_metrics': latest_metrics,
            },
            'jev_selected_tools': list(selected_tools or []),
            'available_sql_schema': {table: sorted(columns) for table, columns in (APPROVED_COLUMNS if sql_schema is None else sql_schema).items()}}
    if report_headings is not None:
        data['report_headings'] = report_headings
    prompt = PLANNING_PROMPT.format(workflow='report_sources' if report_headings is not None else 'chat',
                                    workflow_rules=(
                                        'The user is ALREADY inside the Report agent. Collect document/SQL evidence for the report question and supplied headings. '
                                        'Never ask the user to select or switch modes, and do not generate the report here. '
                                        'Clarification may ask only for missing business scope or definitions.'
                            if report_headings is not None else
                                        'Report and Dashboard are standalone modes, NOT available tools. In chat workflow, if asked specifically '
                                        'for those modes, explain in clarification that the user should select the standalone mode.'),
                                    data=json.dumps(data, ensure_ascii=False, default=str))
    for attempt in range(2):
        try:
            try:
                raw = await generate(provider, prompt, timeout=60)
            except Exception as provider_error:
                if isinstance(provider, CodexCLIProvider):
                    raise
                raw = await generate_with_local_codex(prompt, provider_error)
            if not isinstance(raw, str) or len(raw) > 24_000:
                raise ValueError('Invalid plan size')
            payload = json.loads(raw.strip().removeprefix('```json').removesuffix('```').strip())
            if isinstance(payload, dict) and payload.get('clarification'):
                payload.setdefault('objective', latest_turn.get('scope') or request.question)
                payload.setdefault('tasks', [])
            if previous and not payload.get('clarification'):
                completed = {outcome['id'] for outcome in previous['outcomes'] if outcome['status'] == 'complete'}
                trusted = AgentPlan.model_validate(previous['plan'])
                payload['tasks'] = [task.model_dump() for task in trusted.tasks if task.id in completed] + [
                    task for task in payload.get('tasks', []) if task.get('id') not in completed]
            result = AgentPlan.model_validate(payload)
            if report_headings is not None and result.clarification and re.search(
                    r'\bchat workflow\b|\b(?:select|switch to|open|choose)\b.{0,80}\b(?:standalone report|report (?:mode|interface|screen))\b',
                    result.clarification, re.I | re.S):
                raise ValueError('Report source planning cannot redirect to Report mode')
            required_tools = set(selected_tools or ())
            if is_product_profit_recommendation(request.question):
                required_tools.update(('knowledge', 'sql'))
            if required_tools and not result.clarification:
                present = {task.agent for task in result.tasks}
                tasks = [task.model_dump() for task in result.tasks]
                missing = [agent for agent in ('knowledge', 'sql')
                           if agent in required_tools and agent not in present]
                if missing:
                    completion_prompt = (
                        'Complete an existing task plan by creating ONLY the missing specialist tasks. '
                        'Return only JSON {"tasks":[{"id":"...","agent":"knowledge or sql",'
                        '"question":"focused question","depends_on":[],"inputs":[]}]}. '
                        'For Knowledge, ask only for cited decision criteria, policy constraints or operating '
                        'guidance that can help interpret results. Do not ask it to calculate, select/rank entities, '
                        'repeat SQL formulas, or answer the entire mixed request; omit SQL-only dates and arithmetic. '
                        'For SQL, ask only for requested structured measures and calculations; do not ask it for policy '
                        'or recommendations. Keep tasks independent unless a task truly needs another task result.\n'
                        'Missing agents: ' + json.dumps(missing) + '\n'
                        'Existing tasks: ' + json.dumps(tasks, ensure_ascii=False) + '\n'
                        'Business request: ' + json.dumps(request.question, ensure_ascii=False)
                    )
                    try:
                        completion_raw = await generate(provider, completion_prompt, timeout=30)
                        completion = json.loads(completion_raw.strip().removeprefix('```json').removesuffix('```').strip())
                        additions = AgentPlan(objective=result.objective,
                                              tasks=completion.get('tasks', []), fallback=result.fallback).tasks
                        if {task.agent for task in additions} != set(missing):
                            raise ValueError('Planner completion omitted a required agent')
                        tasks.extend(task.model_dump() for task in additions)
                    except Exception:
                        focus = {
                            'knowledge': 'Retrieve cited decision criteria, policy constraints and operating guidance; do not calculate or select entities.',
                            'sql': 'Retrieve the requested structured data and calculations; do not infer policy or causation.',
                        }
                        for agent in missing:
                            task_id = 'k' if agent == 'knowledge' else 's'
                            suffix = 2
                            while any(task['id'] == task_id for task in tasks):
                                task_id = ('k' if agent == 'knowledge' else 's') + str(suffix)
                                suffix += 1
                            tasks.append({'id': task_id, 'agent': agent,
                                          'question': request.question + '\n\n' + focus[agent]})
                result = AgentPlan(objective=result.objective, fallback=result.fallback, tasks=tasks)
            return result
        except PermissionError:
            raise
        except Exception:
            if attempt == 0:
                prompt += PLANNING_REPAIR_PROMPT
    if selected_tools and not history and previous is None and report_headings is None:
        selected = [agent for agent in ('knowledge', 'sql') if agent in selected_tools]
        if selected:
            focus = {
                'knowledge': 'Focus on relevant cited policies or operating guidance; do not calculate metrics.',
                'sql': 'Focus on requested numerical results from approved structured data; do not infer policies or causation.',
            }
            return AgentPlan(objective=request.question, fallback=True, tasks=[
                {'id': 'k' if agent == 'knowledge' else 's', 'agent': agent,
                 'question': request.question + '\n\n' + focus[agent]}
                for agent in selected
            ])
    if not history and previous is None:
        from core.agents.decision_support.intent_classifier import IntentClassifier
        intent = IntentClassifier.fallback(request.question)
        # Broad analytics/comparison and mixed keywords do not prove safe decomposition.
        text = request.question.casefold()
        mixed_cues = re.search(r'\b(count|compare|sales|revenue|orders|total|average|trend|how many|number of)\b', text)
        mixed_cues = mixed_cues or any(term in text for term in ('so sánh', 'đếm', 'bao nhiêu', 'doanh thu', 'đơn hàng'))
        policy_only = not mixed_cues and intent.intent == 'knowledge' and any(
            term in text for term in ('policy', 'procedure', 'chính sách', 'quy trình'))
        # A single analytics request needs no task decomposition. Let the SQL
        # agent apply its own ambiguity and metric safeguards during an outage.
        if policy_only:
            return AgentPlan(objective=request.question, fallback=True, tasks=[{
                'id': 'fallback', 'agent': 'knowledge', 'question': request.question}])
    raise ValueError('Automatic task planning is temporarily unavailable; please retry or select a specialist mode.')
