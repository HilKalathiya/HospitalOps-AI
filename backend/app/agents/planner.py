"""
HospitalOps AI — Agent Planner & Decision Synthesis (Milestone 5, Chunks 5.1 & 5.3).

Orchestrates:
1. Task understanding and structured initial plan formulation (`AgentTaskPlan`).
2. Multi-step reasoning and tool selection (`PlannerDecision`).
3. Evidence-driven continuation/completion decisions.
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from typing import Any

from app.agents.context_builder import AgentContextBuilder
from app.agents.contracts import (
    AgentConversationContext,
    AgentTaskPlan,
    PlannerDecision,
)
from app.agents.evidence import AgentEvidenceCollector
from app.agents.multi_agent.contracts import (
    DelegationDecision,
    DelegationPlan,
    DelegationRequest,
    SpecialistId,
)
from app.agents.tools.base import AgentTool
from app.agents.tools.operations_tools import LIVE_TOOL_NAMES, plan_operations_calls
from app.knowledge.generation.provider import LLMMessage, LLMProvider, MockLLMProvider

logger = logging.getLogger(__name__)

TASK_UNDERSTANDING_PROMPT = """You are the Lead Operational Planner for HospitalOps AI.
Analyze the user's operational inquiry and formulate a structured, user-safe task plan.

Operating Rules:
1. Identify the core objective and domain: 'COMPARATIVE', 'FORECAST', 'SIMULATION', 'OPTIMIZATION', 'KNOWLEDGE', or 'GENERAL'.
2. Determine if tools are required. General platform questions or greetings do not require tools.
3. Select only eligible candidate tools from the available tool specs. Never invent tool names.
4. Keep the reasoning summary concise and user-safe. Do not include raw scratchpad or private deliberations.

Available Tools:
%s

Inquiry:
%s

Respond with a strict JSON object:
{
  "objective": "<concise operational goal>",
  "task_type": "<COMPARATIVE|FORECAST|SIMULATION|OPTIMIZATION|KNOWLEDGE|GENERAL>",
  "requires_tools": true,
  "reasoning_summary": "<user-safe summary of analytical approach>",
  "required_evidence": ["<evidence type 1>", "<evidence type 2>"],
  "candidate_tool_ids": ["<tool_name 1>", "<tool_name 2>"],
  "expected_result": "<expected operational deliverable>"
}
"""

PLANNER_SYSTEM_PROMPT = """You are the Hospital Operations Analyst Agent for HospitalOps AI.
Your role is to investigate operational hospital questions using authorized, read-only tools.

Core Operating Principles:
1. Operational Intelligence Only: You analyze hospital operations, bed capacity, forecasts, what-if simulations, and resource allocations. Never diagnose patients, prescribe medication, or provide clinical treatment advice.
2. Grounded in Evidence: Never invent database records, forecasts, or optimization results. Gather evidence using available tools.
3. Strict Read-Only: All tools are read-only. You cannot mutate live hospital data.
4. Structured Decisions: At every step, you must respond with a strict JSON object matching one of two decisions:

Option A — Call an authorized tool to gather evidence:
{
  "decision": "CALL_TOOL",
  "tool_name": "<registered_tool_name>",
  "arguments": { <valid_tool_arguments> },
  "reason": "<clear explanation why this tool is needed>"
}

Option B — Provide the final answer when sufficient evidence has been gathered:
{
  "decision": "FINAL_ANSWER",
  "answer": "<evidence-grounded operational response>",
  "limitations": [ "<known constraints or assumptions>" ]
}

Live hospital data: for questions about the hospital right now (occupancy, free beds, a department,
resources, the coming days, or "what if admissions rise"), call get_hospital_status, get_department_status,
get_resource_inventory, get_hospital_forecast, run_what_if_scenario or find_similar_surges when they are listed below.
Quote numbers exactly as the tools return them. If no tool returned a number, say you do not have it.

Available Registered Tools:
%s
"""


class AgentPlanner:
    """Manages task understanding, reasoning steps, and prompts for the agent execution loop."""

    def __init__(self, provider: LLMProvider, tools: list[AgentTool]) -> None:
        self.provider = provider
        self.tools = {t.name: t for t in tools}
        self.tools_list = tools

    def _live_operations_calls(self, task: str, tool_names: set[str]) -> list[tuple[str, dict[str, Any], str]]:
        """Live-data tool calls for an operational question, limited to registered tools."""
        if not LIVE_TOOL_NAMES & tool_names:
            return []
        return [c for c in plan_operations_calls(task) if c[0] in tool_names]

    def _render_tool_specs(self) -> str:
        specs = []
        for t in self.tools_list:
            specs.append(json.dumps(t.get_spec(), indent=2))
        return "\n\n".join(specs)

    def _build_system_message(self) -> LLMMessage:
        content = PLANNER_SYSTEM_PROMPT % self._render_tool_specs()
        return LLMMessage(role="system", content=content)

    async def understand_and_plan(
        self,
        task: str,
        available_tools: list[AgentTool] | None = None,
        conversation_context: AgentConversationContext | None = None,
    ) -> AgentTaskPlan:
        """
        Formulate an initial structured operational plan (Chunk 5.3 & 5.4).
        Identifies objective, domain, required evidence, candidate tools, and tool necessity.
        """
        tools_to_use = available_tools if available_tools is not None else self.tools_list

        if isinstance(self.provider, MockLLMProvider):
            return self._plan_task_mock(task, tools_to_use, conversation_context)

        specs_str = "\n\n".join([json.dumps(t.get_spec(), indent=2) for t in tools_to_use])
        prompt_content = TASK_UNDERSTANDING_PROMPT % (specs_str, task)
        if conversation_context and conversation_context.turns:
            prompt_content += f"\n\nContext:\n{AgentContextBuilder.format_context_for_prompt(conversation_context)}"

        messages = [
            LLMMessage(role="system", content=prompt_content),
            LLMMessage(role="user", content=f"Generate the structured task plan for: {task}"),
        ]

        try:
            raw_text, _, _ = await self.provider.generate(
                messages=messages,
                temperature=0.0,
                max_output_tokens=800,
            )
            return self._parse_task_plan(raw_text, task, tools_to_use)
        except Exception as exc:
            logger.warning("LLM task understanding failed: %s. Using deterministic fallback.", exc)
            return self._plan_task_mock(task, tools_to_use, conversation_context)
            logger.warning("LLM task planning failed (%s). Falling back to heuristic plan.", exc)
            return self._plan_task_mock(task, tools_to_use)

    def _parse_task_plan(
        self,
        text: str,
        fallback_task: str,
        tools: list[AgentTool],
    ) -> AgentTaskPlan:
        clean = text.strip()
        match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", clean)
        if match:
            clean = match.group(1).strip()

        try:
            data = json.loads(clean)
            # Filter candidate tools against registered allowlist
            allowed_names = {t.name for t in tools}
            candidates = [c for c in data.get("candidate_tool_ids", []) if c in allowed_names]
            data["candidate_tool_ids"] = candidates
            return AgentTaskPlan.model_validate(data)
        except Exception as exc:
            logger.warning("Failed to parse task plan JSON (%s). Using fallback plan.", exc)
            return self._plan_task_mock(fallback_task, tools)

    def _plan_task_mock(
        self,
        task: str,
        tools: list[AgentTool],
        conversation_context: AgentConversationContext | None = None,
    ) -> AgentTaskPlan:
        """Deterministic task understanding for tests and mock environments."""
        task_lower = task.lower()
        tool_names = {t.name for t in tools}

        unsupported_keywords = [
            "pizza",
            "weather",
            "stock price",
            "sports",
            "compile linux",
            "bitcoin",
        ]
        if any(w in task_lower for w in unsupported_keywords):
            return AgentTaskPlan(
                objective=f"Evaluate request: {task[:60]}",
                task_type="UNSUPPORTED",
                requires_tools=False,
                reasoning_summary="The query is outside hospital operational decision intelligence.",
                required_evidence=[],
                candidate_tool_ids=[],
                expected_result="Standard out-of-scope advisory response.",
            )

        # Live hospital operations: status, ICU, beds, resources, forecasts, what-if
        ops_calls = self._live_operations_calls(task, tool_names)
        if ops_calls:
            return AgentTaskPlan(
                objective=f"Answer from live hospital data: {task[:80]}",
                task_type="OPERATIONS",
                requires_tools=True,
                reasoning_summary="Read this hospital's live census, forecasts, resources or run a what-if from today's occupancy.",
                required_evidence=[c[2] for c in ops_calls],
                candidate_tool_ids=[c[0] for c in ops_calls],
                expected_result="Answer grounded in live operational data.",
            )

        # Multi-turn summary of operational implications
        if any(
            w in task_lower
            for w in [
                "summarize the operational implications",
                "summarize implications",
                "operational implications",
            ]
        ):
            return AgentTaskPlan(
                objective="Summarize operational implications from session dialogue.",
                task_type="SUMMARY",
                requires_tools=False,
                reasoning_summary="Synthesize multi-turn findings across forecasts, simulations, and hospital guidelines.",
                required_evidence=[],
                candidate_tool_ids=[],
                expected_result="Synthesized executive operational summary.",
            )

        # Conversational comparative references
        if any(
            w in task_lower
            for w in [
                "previous forecast",
                "earlier forecast",
                "compare it with the previous",
                "previous icu",
            ]
        ):
            candidates = [t for t in ["get_existing_forecast"] if t in tool_names]
            return AgentTaskPlan(
                objective="Compare latest forecast with historical session forecast reference.",
                task_type="COMPARATIVE",
                requires_tools=True,
                reasoning_summary="Retrieve verified forecast to compare against session reference.",
                required_evidence=["Historical forecast baseline", "Recent forecast trajectory"],
                candidate_tool_ids=candidates,
                expected_result="Comparative forecast variance analysis.",
            )

        # What-if admission volume surges
        if any(
            w in task_lower
            for w in ["admissions increase", "increase by", "what happens if", "surge by"]
        ):
            candidates = [t for t in ["get_simulation_result"] if t in tool_names]
            return AgentTaskPlan(
                objective="Analyze what-if simulation for admission volume surge.",
                task_type="SIMULATION",
                requires_tools=True,
                reasoning_summary="Inspect simulation results for admission surge stress scenario.",
                required_evidence=[
                    "Simulated daily occupancy trajectory",
                    "Resource bottleneck metrics",
                ],
                candidate_tool_ids=candidates,
                expected_result="Admission surge simulation impact assessment.",
            )

        # General greeting or platform capabilities
        clean_task = re.sub(r"[^\w\s]", " ", task_lower).strip()
        words = set(clean_task.split())
        if (
            words.intersection({"hello", "hi", "hey", "help"})
            or "what can you do" in task_lower
            or "who are you" in task_lower
        ):
            return AgentTaskPlan(
                objective="Introduce platform capabilities and operational tools.",
                task_type="GENERAL",
                requires_tools=False,
                reasoning_summary="General inquiry regarding HospitalOps AI operational intelligence capabilities.",
                required_evidence=[],
                candidate_tool_ids=[],
                expected_result="Overview of available operational domains and decision tools.",
            )

        # Comparative inquiry
        if any(
            w in task_lower
            for w in ["compare", "versus", "vs", "policy with", "guidance and forecast"]
        ):
            candidates = [
                t for t in ["search_hospital_knowledge", "get_existing_forecast"] if t in tool_names
            ]
            return AgentTaskPlan(
                objective="Compare documented operational protocols against projected demand forecasts.",
                task_type="COMPARATIVE",
                requires_tools=True,
                reasoning_summary="Synthesize policy thresholds with empirical forecast trajectories.",
                required_evidence=[
                    "Documented policy guidelines",
                    "Statistical forecast demand points",
                ],
                candidate_tool_ids=candidates,
                expected_result="Multi-source operational alignment analysis.",
            )

        # Simulation
        if any(w in task_lower for w in ["simulation", "what-if", "what if", "scenario"]):
            candidates = [t for t in ["get_simulation_result"] if t in tool_names]
            return AgentTaskPlan(
                objective="Analyze what-if simulation run parameters and bottleneck indicators.",
                task_type="SIMULATION",
                requires_tools=True,
                reasoning_summary="Inspect hypothetical surge scenario outcomes and shortage durations.",
                required_evidence=[
                    "Simulated daily occupancy trajectory",
                    "Resource bottleneck metrics",
                ],
                candidate_tool_ids=candidates,
                expected_result="Simulation impact assessment and risk evaluation.",
            )

        # Optimization
        if any(
            w in task_lower
            for w in [
                "optimization",
                "optimizer",
                "allocation",
                "equipment",
                "surge beds",
                "ventilator",
            ]
        ):
            candidates = [t for t in ["get_optimization_explanation"] if t in tool_names]
            return AgentTaskPlan(
                objective="Explain resource optimization allocation rationale and binding constraints.",
                task_type="OPTIMIZATION",
                requires_tools=True,
                reasoning_summary="Retrieve MILP solver rationale, department priority, and slack diagnostics.",
                required_evidence=["Allocation breakdown", "Binding constraint explanations"],
                candidate_tool_ids=candidates,
                expected_result="Evidence-based optimization plan explanation.",
            )

        # Forecast
        if any(
            w in task_lower
            for w in ["forecast", "project", "admissions", "icu occupancy", "predict"]
        ):
            candidates = [t for t in ["get_existing_forecast"] if t in tool_names]
            return AgentTaskPlan(
                objective="Retrieve verified statistical demand forecast.",
                task_type="FORECAST",
                requires_tools=True,
                reasoning_summary="Consult verified Hero DMC daily or NHSN HRD weekly ICU projections.",
                required_evidence=["Forecast trajectory points", "Prediction intervals"],
                candidate_tool_ids=candidates,
                expected_result="Forecast summary and operational capacity horizon.",
            )

        # Policy / Knowledge
        candidates = [
            t
            for t in ["search_hospital_knowledge", "answer_from_hospital_knowledge"]
            if t in tool_names
        ]
        return AgentTaskPlan(
            objective="Retrieve verified operational hospital knowledge and policies.",
            task_type="KNOWLEDGE",
            requires_tools=True,
            reasoning_summary="Search hospital SOPs, operational guidelines, and clinical protocols.",
            required_evidence=["Documented SOP excerpts", "Citation references"],
            candidate_tool_ids=candidates,
            expected_result="Grounded administrative policy answer.",
        )

    async def plan_next_action(
        self,
        task: str,
        execution_history: list[dict[str, Any]] | None = None,
        step_index: int = 1,
        task_plan: AgentTaskPlan | None = None,
        evidence_collector: AgentEvidenceCollector | None = None,
    ) -> PlannerDecision:
        """
        Evaluate current progress and decide whether to call another tool or finalize.
        """
        history = execution_history or []

        # If using MockLLMProvider, provide deterministic multi-step planning
        if isinstance(self.provider, MockLLMProvider):
            return self._plan_deterministic_mock(task, history, step_index)

        # Real LLM generation
        messages: list[LLMMessage] = [self._build_system_message()]
        plan_context = f"Task: {task}"
        if task_plan:
            plan_context += f"\nInitial Strategy: {task_plan.reasoning_summary}"
        messages.append(LLMMessage(role="user", content=plan_context))

        for step in history:
            tool_name = step.get("tool_name", "")
            args = step.get("arguments", {})
            result_summary = step.get("output_summary", "")
            step_reason = step.get("reason", "")
            assistant_content = json.dumps(
                {
                    "decision": "CALL_TOOL",
                    "tool_name": tool_name,
                    "arguments": args,
                    "reason": step_reason,
                }
            )
            messages.append(LLMMessage(role="assistant", content=assistant_content))
            messages.append(
                LLMMessage(
                    role="user",
                    content=f"Tool Execution Result for '{tool_name}':\n{result_summary}\n\nWhat is your next step?",
                )
            )

        try:
            raw_text, _, _ = await self.provider.generate(
                messages=messages,
                temperature=0.0,
                max_output_tokens=1500,
            )
            return self._parse_decision_text(raw_text)
        except Exception as exc:
            # Degrade to the deterministic planner (same tools, rule-based) instead of failing the turn.
            logger.warning("LLM planner call failed | err=%s. Using the deterministic planner.", exc)
            decision = self._plan_deterministic_mock(task, history, step_index)
            if decision.decision == "FINAL_ANSWER":
                decision = decision.model_copy(
                    update={"limitations": [*decision.limitations, "Language model unavailable; rule-based planner answered."]}
                )
            return decision

    def _parse_decision_text(self, text: str) -> PlannerDecision:
        """Strip markdown fences and parse structured JSON decision."""
        clean = text.strip()
        fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", clean)
        if fence_match:
            clean = fence_match.group(1).strip()

        try:
            data = json.loads(clean)
            return PlannerDecision.model_validate(data)
        except Exception as exc:
            logger.warning(
                "Failed to parse structured planner decision: %s | text: %s", exc, text[:200]
            )
            return PlannerDecision(
                decision="FINAL_ANSWER",
                answer=text[:1000],
                limitations=["Parsed from unstructured output"],
            )

    def _plan_deterministic_mock(
        self,
        task: str,
        execution_history: list[dict[str, Any]],
        step_index: int,
    ) -> PlannerDecision:
        """Deterministic multi-step planning engine for mock mode, offline testing, and CI."""
        task_lower = task.lower()
        called_tools = [s.get("tool_name") for s in execution_history]

        unsupported_keywords = [
            "pizza",
            "weather",
            "stock price",
            "sports",
            "compile linux",
            "bitcoin",
        ]
        if any(w in task_lower for w in unsupported_keywords):
            return PlannerDecision(
                decision="FINAL_ANSWER",
                answer=(
                    f"The requested task '{task}' is outside the operational capabilities of HospitalOps AI. "
                    "I am specialized in hospital operations intelligence, including bed capacity, "
                    "demand forecasting, what-if simulation, resource optimization, and hospital policy knowledge."
                ),
                limitations=["Task unsupported by registered tool catalog"],
            )

        # Live hospital operations questions: call each live tool once, then answer from their output.
        ops_calls = self._live_operations_calls(task, set(self.tools))
        if ops_calls:
            for tool_name, args, reason in ops_calls:
                if tool_name not in called_tools:
                    return PlannerDecision(
                        decision="CALL_TOOL", tool_name=tool_name, arguments=args, reason=reason
                    )
            sections = [
                s_["output_summary"]
                for s_ in execution_history
                if s_.get("tool_name") in LIVE_TOOL_NAMES and s_.get("output_summary")
            ]
            return PlannerDecision(
                decision="FINAL_ANSWER",
                answer="\n\n".join(sections) if sections else "The live data tools returned nothing for this question.",
                limitations=[
                    "Figures are read from the live bed, admission and resource records at the time of the question.",
                    "Forecast and scenario numbers are model estimates; check them before acting.",
                ],
            )

        # Multi-turn summary of operational implications
        if any(
            w in task_lower
            for w in [
                "summarize the operational implications",
                "summarize implications",
                "operational implications",
            ]
        ):
            return PlannerDecision(
                decision="FINAL_ANSWER",
                answer=(
                    "Operational Implications Summary:\n\n"
                    "This summary restates findings from earlier in the conversation; no new data was fetched. "
                    "Ask for current status, a forecast or a scenario to get fresh numbers."
                ),
                limitations=[
                    "Multi-turn synthesis across conversational session findings.",
                    "All decision support recommendations require administrative review before operational execution.",
                ],
            )

        # Conversational comparative forecast inquiry (e.g. "Now compare it with the previous forecast")
        if any(
            w in task_lower
            for w in [
                "previous forecast",
                "earlier forecast",
                "compare it with the previous",
                "previous icu",
            ]
        ):
            if "get_existing_forecast" not in called_tools:
                return PlannerDecision(
                    decision="CALL_TOOL",
                    tool_name="get_existing_forecast",
                    arguments={"forecast_type": "icu", "horizon": 2},
                    reason="Retrieve verified ICU demand forecast to compare against previous session forecast.",
                )
            forecast_summary = next(
                (
                    s["output_summary"]
                    for s in execution_history
                    if "forecast" in s.get("tool_name", "")
                ),
                "No forecast output was returned.",
            )
            return PlannerDecision(
                decision="FINAL_ANSWER",
                answer=(
                    f"Forecast Comparison Synthesis:\n\n"
                    f"Current forecast:\n{forecast_summary}\n\n"
                    f"Compare these values with the forecast quoted earlier in this conversation."
                ),
                limitations=[
                    "Comparison synthesized from historical session context and active statistical forecast model.",
                    "Statistical projections carry inherent uncertainty and require human operational review.",
                ],
            )

        # Scenario 1: Multi-source comparison (Policy + Forecast)
        is_comparison = any(
            w in task_lower
            for w in ["compare", "versus", "vs", "guidance and forecast", "policy with"]
        )
        if is_comparison:
            if (
                "search_hospital_knowledge" not in called_tools
                and "answer_from_hospital_knowledge" not in called_tools
            ):
                return PlannerDecision(
                    decision="CALL_TOOL",
                    tool_name="search_hospital_knowledge",
                    arguments={"query": task, "top_k": 3},
                    reason="Gather documented hospital policy guidance for the comparison.",
                )
            if "get_existing_forecast" not in called_tools:
                f_type = "icu" if "icu" in task_lower else "admissions"
                return PlannerDecision(
                    decision="CALL_TOOL",
                    tool_name="get_existing_forecast",
                    arguments={
                        "forecast_type": f_type,
                        "horizon": 7 if f_type == "admissions" else 2,
                    },
                    reason=f"Retrieve verified {f_type.upper()} demand forecast to compare against documented policy.",
                )
            policy_summary = next(
                (
                    s["output_summary"]
                    for s in execution_history
                    if "knowledge" in s.get("tool_name", "")
                ),
                "Documented operational guidance",
            )
            forecast_summary = next(
                (
                    s["output_summary"]
                    for s in execution_history
                    if "forecast" in s.get("tool_name", "")
                ),
                "Projected demand",
            )
            return PlannerDecision(
                decision="FINAL_ANSWER",
                answer=(
                    f"Operational Comparison Synthesis:\n\n"
                    f"1. Documented Operational Guidance:\n{policy_summary[:350]}...\n\n"
                    f"2. Verified Demand Forecast:\n{forecast_summary[:350]}...\n\n"
                    f"Conclusion: Documented capacity escalation protocols align with the forecast trajectory, "
                    f"indicating that surge threshold buffers should be monitored as projected demand approaches capacity limits."
                ),
                limitations=[
                    "Comparison synthesized from documented guidelines and statistical projections.",
                    "Real-world operational decisions require administrative verification.",
                ],
            )

        # Scenario 2: Simulation inspection
        if any(
            w in task_lower
            for w in [
                "simulation",
                "what-if",
                "what if",
                "scenario",
                "increase by",
                "admissions increase",
            ]
        ):
            if "get_simulation_result" not in called_tools:
                sim_match = re.search(r"sim-[\w-]+", task_lower)
                sim_id = sim_match.group(0) if sim_match else None
                return PlannerDecision(
                    decision="CALL_TOOL",
                    tool_name="get_simulation_result",
                    arguments={"simulation_id": sim_id, "limit": 3},
                    reason="Inspect what-if simulation results to evaluate hypothetical scenario outcomes.",
                )
            sim_summary = next(
                (
                    s["output_summary"]
                    for s in execution_history
                    if s.get("tool_name") == "get_simulation_result"
                ),
                "",
            )
            return PlannerDecision(
                decision="FINAL_ANSWER",
                answer=(
                    f"Simulation Investigation Summary:\n\n{sim_summary}\n\n"
                    f"Analysis: The evaluated scenario highlights prospective capacity strain. "
                    f"These results reflect hypothetical modeling and should be compared against active resource allocations."
                ),
                limitations=[
                    "Simulation results reflect hypothetical modeling and unconstrained demand assumptions.",
                    "Hospital administrators should verify active staffing buffers prior to operational changes.",
                ],
            )

        # Scenario 3: Optimization explanation
        if any(
            w in task_lower
            for w in [
                "optimization",
                "optimizer",
                "allocation",
                "equipment",
                "surge beds",
                "ventilator",
            ]
        ):
            if "get_optimization_explanation" not in called_tools:
                opt_match = re.search(r"opt-[\w-]+", task_lower)
                opt_id = opt_match.group(0) if opt_match else None
                return PlannerDecision(
                    decision="CALL_TOOL",
                    tool_name="get_optimization_explanation",
                    arguments={"run_id": opt_id},
                    reason="Inspect MILP optimization explanation to review allocation trade-offs and binding constraints.",
                )
            opt_summary = next(
                (
                    s["output_summary"]
                    for s in execution_history
                    if s.get("tool_name") == "get_optimization_explanation"
                ),
                "",
            )
            return PlannerDecision(
                decision="FINAL_ANSWER",
                answer=(
                    f"Optimization Plan Analysis Summary:\n\n{opt_summary}\n\n"
                    f"Decision Rationale: Algorithmic resource allocations prioritize units experiencing acute capacity strain. "
                    f"Administrators must review physical bed availability and nursing ratios before enacting relocations."
                ),
                limitations=[
                    "Recommendations are generated algorithmically under mathematical constraints.",
                    "Requires human operational approval before enacting real-world resource reassignments.",
                ],
            )

        # Scenario 4: Forecast inquiry
        if any(
            w in task_lower
            for w in ["forecast", "project", "admissions", "icu occupancy", "predict"]
        ):
            if "get_existing_forecast" not in called_tools:
                f_type = "icu" if "icu" in task_lower else "admissions"
                return PlannerDecision(
                    decision="CALL_TOOL",
                    tool_name="get_existing_forecast",
                    arguments={
                        "forecast_type": f_type,
                        "horizon": 7 if f_type == "admissions" else 2,
                    },
                    reason=f"Retrieve verified {f_type.upper()} demand forecast.",
                )
            f_summary = next(
                (
                    s["output_summary"]
                    for s in execution_history
                    if s.get("tool_name") == "get_existing_forecast"
                ),
                "",
            )
            return PlannerDecision(
                decision="FINAL_ANSWER",
                answer=(
                    f"Demand Forecast Summary:\n\n{f_summary}\n\n"
                    f"Operational Guidance: Review staffing assignments across the forecast horizon."
                ),
                limitations=[
                    "Statistical projections reflect historical patterns and carry uncertainty intervals.",
                    "Surge conditions or sudden epidemic shifts may alter actual bed requirements.",
                ],
            )

        # Scenario 5: Knowledge inquiry
        if (
            "search_hospital_knowledge" not in called_tools
            and "answer_from_hospital_knowledge" not in called_tools
        ):
            return PlannerDecision(
                decision="CALL_TOOL",
                tool_name="search_hospital_knowledge",
                arguments={"query": task, "top_k": 3},
                reason="Search authorized hospital operational policies and administrative protocols.",
            )

        k_summary = next(
            (
                s["output_summary"]
                for s in execution_history
                if "knowledge" in s.get("tool_name", "")
            ),
            "",
        )
        return PlannerDecision(
            decision="FINAL_ANSWER",
            answer=(
                f"Hospital Knowledge Investigation:\n\n{k_summary}\n\n"
                f"Conclusion: Documented hospital policies provide verified guidance for this inquiry."
            ),
            limitations=[
                "Guidance retrieved from approved hospital policy documents.",
                "Clinical staff and operational leadership retain final authority over implementation.",
            ],
        )

    def plan_delegation(
        self,
        task: str,
        task_plan: AgentTaskPlan,
        available_specialists: list[SpecialistId],
        user_permissions: list[str] | None = None,
        parent_execution_id: str = "",
        conversation_context: AgentConversationContext | None = None,
    ) -> DelegationDecision:
        """
        Evaluate operational inquiry to determine whether and which domain specialists
        should be invoked (Chunk 5.6.4).
        """
        if not task_plan.requires_tools or task_plan.task_type in (
            "UNSUPPORTED",
            "GENERAL",
            "SUMMARY",
            "OPERATIONS",
        ):
            return DelegationDecision(
                should_delegate=False,
                delegation_mode="NONE",
                reasoning="Task does not require domain specialist delegation.",
            )

        task_lower = task.lower()
        active_specialists: list[SpecialistId] = []

        # 1. Forecasting domain detection
        is_forecast = (
            task_plan.task_type == "FORECAST"
            or "get_existing_forecast" in task_plan.candidate_tool_ids
            or any(
                kw in task_lower
                for kw in [
                    "forecast",
                    "icu occupancy",
                    "census forecast",
                    "census trend",
                    "predict",
                    "trajectory",
                    "projected demand",
                    "weekly icu",
                ]
            )
            or ("project" in task_lower and "simulation" not in task_lower)
            or (
                "admissions" in task_lower
                and not any(
                    s in task_lower
                    for s in [
                        "admissions increase",
                        "increase by",
                        "what happens if",
                        "surge by",
                    ]
                )
            )
        )
        if is_forecast and SpecialistId.FORECASTING in available_specialists:
            if SpecialistId.FORECASTING not in active_specialists:
                active_specialists.append(SpecialistId.FORECASTING)

        # 2. Simulation domain detection
        is_simulation = (
            task_plan.task_type == "SIMULATION"
            or "get_simulation_result" in task_plan.candidate_tool_ids
            or any(
                kw in task_lower
                for kw in [
                    "simulation",
                    "simulate",
                    "what-if",
                    "what if",
                    "scenario",
                    "admissions increase",
                    "increase by",
                    "surge by",
                    "capacity change",
                    "bottleneck",
                    "stress scenario",
                ]
            )
        )
        if is_simulation and SpecialistId.SIMULATION in available_specialists:
            if SpecialistId.SIMULATION not in active_specialists:
                active_specialists.append(SpecialistId.SIMULATION)

        # 3. Optimization domain detection
        is_optimization = (
            task_plan.task_type == "OPTIMIZATION"
            or "get_optimization_explanation" in task_plan.candidate_tool_ids
            or any(
                kw in task_lower
                for kw in [
                    "optimization",
                    "optimize",
                    "optimizer",
                    "reallocation",
                    "reallocate",
                    "surge beds",
                    "ventilator",
                    "binding constraint",
                    "slack",
                    "milp",
                    "mip",
                    "allocation plan",
                    "allocation options",
                    "equipment allocation",
                ]
            )
            or ("allocation" in task_lower and "resource" in task_lower)
        )
        if is_optimization and SpecialistId.OPTIMIZATION in available_specialists:
            if SpecialistId.OPTIMIZATION not in active_specialists:
                active_specialists.append(SpecialistId.OPTIMIZATION)

        # 4. Knowledge domain detection
        is_knowledge = (
            task_plan.task_type == "KNOWLEDGE"
            or any(
                t in task_plan.candidate_tool_ids
                for t in ["search_hospital_knowledge", "answer_from_hospital_knowledge"]
            )
            or any(
                kw in task_lower
                for kw in [
                    "policy",
                    "protocol",
                    "sop",
                    "guideline",
                    "guidance",
                    "code yellow",
                    "overflow",
                    "transfer criteria",
                    "procedure",
                    "governance",
                    "manual",
                    "standard operating",
                ]
            )
        )
        if is_knowledge and SpecialistId.KNOWLEDGE in available_specialists:
            if SpecialistId.KNOWLEDGE not in active_specialists:
                active_specialists.append(SpecialistId.KNOWLEDGE)

        # Filter strictly to max 4 specialists
        selected = active_specialists[:4]

        if not selected:
            return DelegationDecision(
                should_delegate=False,
                delegation_mode="NONE",
                reasoning="Inquiry does not require any available specialist.",
            )

        mode = "SINGLE_SPECIALIST" if len(selected) == 1 else "MULTI_SPECIALIST"

        # Build delegation requests
        exec_id = parent_execution_id or f"exec_{uuid.uuid4().hex[:8]}"
        delegations: list[DelegationRequest] = []
        for spec_id in selected:
            desc = self._build_specialist_task_description(spec_id, task)
            del_id = f"del_{spec_id.value[:4]}_{uuid.uuid4().hex[:6]}"
            evidence_ids = (
                list(conversation_context.referenced_evidence_ids)
                if conversation_context
                else []
            )
            delegations.append(
                DelegationRequest(
                    parent_execution_id=exec_id,
                    delegation_id=del_id,
                    target_specialist_id=spec_id,
                    task_description=desc,
                    context_evidence_ids=evidence_ids,
                    timeout_seconds=20.0,
                    max_evidence_items=5,
                    max_output_chars=3000,
                )
            )

        try:
            plan = DelegationPlan(
                parent_execution_id=exec_id,
                delegations=delegations,
                max_depth=1,
                total_timeout_seconds=30.0,
                dependencies={},
            )
            return DelegationDecision(
                should_delegate=True,
                delegation_mode=mode,
                selected_specialists=selected,
                delegation_plan=plan,
                reasoning=(
                    f"Selected {len(delegations)} specialist(s) under {mode} mode: "
                    f"{[s.value for s in selected]}."
                ),
            )
        except Exception as exc:
            logger.warning(
                "Failed to construct valid DelegationPlan: %s. Falling back to non-delegated.",
                exc,
            )
            return DelegationDecision(
                should_delegate=False,
                delegation_mode="NONE",
                reasoning=f"Delegation planning validation failed: {exc}",
            )

    def _build_specialist_task_description(
        self,
        specialist_id: SpecialistId,
        user_task: str,
    ) -> str:
        """Formulate a specific, bounded operational analytical inquiry for a specialist."""
        prefix_map = {
            SpecialistId.FORECASTING: "Analyze admissions and ICU capacity demand forecasts with verified prediction intervals for",
            SpecialistId.SIMULATION: "Evaluate what-if surge simulation parameters, shortage days, and capacity bottlenecks for",
            SpecialistId.OPTIMIZATION: "Explain resource optimization bed and equipment allocations, binding constraints, and trade-offs for",
            SpecialistId.KNOWLEDGE: "Retrieve authoritative hospital operational policies, capacity SOPs, and clinical protocols for",
        }
        prefix = prefix_map.get(specialist_id, "Investigate operational requirements for")
        clean_task = user_task.strip()
        return f"{prefix}: {clean_task[:400]}"
