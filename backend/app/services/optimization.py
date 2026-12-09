"""
HospitalOps AI — Resource Optimization Service (Chunk 3.3).

Orchestrates MILP problem formulation, solver execution, post-solve validation,
counterfactual baseline comparison, and run persistence.
Strictly planning-only: never mutates live patient, bed, or resource collections.
"""

import logging
import math
import uuid
from datetime import UTC, datetime

from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.models.audit_log import ActorType, AuditLogCreate
from app.models.optimization import (
    BaselineComparison,
    CadenceType,
    DecisionComparison,
    DecisionMetricComparison,
    DepartmentDemandInput,
    OptimizationExplanationResponse,
    OptimizationObjectiveType,
    OptimizationParameters,
    OptimizationRequest,
    OptimizationResponse,
    OptimizationResult,
    OptimizationRunDocument,
    OptimizationStatus,
    ResourceRequirementInput,
    SimulationToOptimizationPreview,
)
from app.models.simulation import ScenarioType
from app.models.user import UserDocument
from app.optimization.explanation import OptimizationExplanationGenerator
from app.optimization.problem import OptimizationProblemBuilder
from app.optimization.solver import ScipyMilpSolver
from app.optimization.validator import SolutionValidator
from app.repositories.audit_logs import AuditLogsRepository
from app.repositories.beds import BedsRepository
from app.repositories.departments import DepartmentsRepository
from app.repositories.optimizations import OptimizationsRepository
from app.repositories.resources import ResourcesRepository
from app.repositories.simulations import SimulationsRepository
from app.services.simulation import SimulationService

logger = logging.getLogger(__name__)


class OptimizationService:
    """Business logic and solver orchestration for resource optimization."""

    _session_runs: dict[str, OptimizationRunDocument] = {}

    def __init__(
        self,
        optimizations_repo: OptimizationsRepository | None = None,
        departments_repo: DepartmentsRepository | None = None,
        beds_repo: BedsRepository | None = None,
        resources_repo: ResourcesRepository | None = None,
        audit_repo: AuditLogsRepository | None = None,
        simulations_repo: SimulationsRepository | None = None,
    ) -> None:
        self.optimizations_repo = optimizations_repo
        self.departments_repo = departments_repo
        self.beds_repo = beds_repo
        self.resources_repo = resources_repo
        self.audit_repo = audit_repo
        self.simulations_repo = simulations_repo
        self.solver = ScipyMilpSolver()

    # Planning ratios: units of a resource pool needed per occupied bed in the
    # department that pool serves. These are configurable planning assumptions
    # (typical staffing/equipment norms), not measured values.
    PLANNING_RATIOS: dict[tuple[str, str], float] = {
        ("VENTILATOR", "ICU"): 0.6,
        ("VENTILATOR", "ER"): 0.1,
        ("MONITOR", "ICU"): 1.0,
        ("MONITOR", "ER"): 0.6,
        ("MONITOR", "CARD"): 0.5,
        ("EQUIPMENT", "GEN"): 0.6,
        ("STAFFING", "ICU"): 0.5,
        ("STAFFING", "ER"): 0.4,
        ("STAFFING", "GEN"): 0.25,
    }
    SURGE_SHARE = 0.25  # surge beds a department can open, as a share of its capacity

    async def gather_default_baseline(
        self, horizon: int = 7
    ) -> tuple[list[DepartmentDemandInput], list[ResourceRequirementInput]]:
        """
        Department demand and resource pools for the optimizer.

        With a live database: every department with beds, its usable capacity,
        a census forecast for each day of the horizon (operational forecast,
        point estimate), and each resource pool with its planning ratio.
        Without a database (unit tests, offline docs) a small reference example
        is returned instead.
        """
        db = getattr(self.beds_repo, "_db", None)
        if isinstance(db, AsyncIOMotorDatabase):
            return await self._live_baseline(db, horizon)
        return self._reference_baseline(horizon)

    async def _live_baseline(
        self, db: AsyncIOMotorDatabase, horizon: int  # type: ignore[type-arg]
    ) -> tuple[list[DepartmentDemandInput], list[ResourceRequirementInput]]:
        from app.services.analytics import AnalyticsService
        from app.services.operational_forecast import department_demand_forecasts

        forecasts = await department_demand_forecasts(AnalyticsService(db), horizon)
        if not forecasts:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="No departments with bed and admission history; cannot build a demand baseline.",
            )
        departments = [
            DepartmentDemandInput(
                department_id=dept_id,
                name=f["name"],
                baseline_capacity=int(f["capacity"]),
                demand_series=[round(v, 1) for v in f["point"][:horizon]],
                max_surge_capacity=max(1, math.ceil(f["capacity"] * self.SURGE_SHARE)),
            )
            for dept_id, f in forecasts.items()
        ]
        resources: list[ResourceRequirementInput] = []
        docs = await db["resources"].find({"status": "OPERATIONAL"}, {"_id": 0}).to_list(None)
        for doc in docs:
            dept = doc.get("department_id")
            ratio = self.PLANNING_RATIOS.get((doc["resource_type"], dept or ""))
            if not ratio or dept not in forecasts:
                continue
            resources.append(
                ResourceRequirementInput(
                    resource_type=f"{doc['resource_type']}_{dept}",
                    name=doc["name"],
                    available_inventory=int(doc["quantity_total"]),
                    ratios_per_department={dept: ratio},
                )
            )
        return departments, resources

    @staticmethod
    def _reference_baseline(
        horizon: int,
    ) -> tuple[list[DepartmentDemandInput], list[ResourceRequirementInput]]:
        """Small fixed example used only when no database is connected."""
        series = {
            "DEPT-ICU": [22.0, 24.0, 26.0, 25.0, 23.0, 21.0, 19.0],
            "DEPT-EMERGENCY": [32.0, 35.0, 38.0, 36.0, 33.0, 31.0, 29.0],
            "DEPT-GENERAL": [58.0, 62.0, 65.0, 64.0, 61.0, 59.0, 57.0],
        }

        def padded(values: list[float]) -> list[float]:
            return (values + [values[-1]] * horizon)[:horizon]

        departments = [
            DepartmentDemandInput(
                department_id="DEPT-ICU", name="Intensive Care Unit", baseline_capacity=20,
                demand_series=padded(series["DEPT-ICU"]), max_surge_capacity=10,
            ),
            DepartmentDemandInput(
                department_id="DEPT-EMERGENCY", name="Emergency Department", baseline_capacity=30,
                demand_series=padded(series["DEPT-EMERGENCY"]), max_surge_capacity=15,
            ),
            DepartmentDemandInput(
                department_id="DEPT-GENERAL", name="General Medical Ward", baseline_capacity=60,
                demand_series=padded(series["DEPT-GENERAL"]), max_surge_capacity=20,
            ),
        ]
        resources = [
            ResourceRequirementInput(
                resource_type="VENTILATOR", name="Mechanical Ventilator", available_inventory=35,
                ratios_per_department={"DEPT-ICU": 0.8, "DEPT-EMERGENCY": 0.15},
            ),
            ResourceRequirementInput(
                resource_type="MONITOR", name="Multiparameter Patient Monitor",
                available_inventory=90,
                ratios_per_department={"DEPT-ICU": 1.0, "DEPT-EMERGENCY": 0.6, "DEPT-GENERAL": 0.25},
            ),
            ResourceRequirementInput(
                resource_type="INFUSION_PUMP", name="Smart Infusion Pump", available_inventory=120,
                ratios_per_department={"DEPT-ICU": 2.5, "DEPT-EMERGENCY": 1.0, "DEPT-GENERAL": 0.5},
            ),
        ]
        return departments, resources

    @staticmethod
    def _calculate_baseline(
        params: OptimizationParameters,
        optimized_bed_shortage: float,
        optimized_equip_deficit: float,
    ) -> BaselineComparison:
        """
        Evaluates the counterfactual status quo baseline (zero surge beds activated,
        static initial equipment distribution) on the exact same demand trajectory.
        """
        horizon = params.horizon
        baseline_bed_shortage = 0.0
        baseline_equip_deficit = 0.0

        for dept in params.department_demands:
            base_cap = float(dept.baseline_capacity)
            for t in range(horizon):
                demand = float(dept.demand_series[t])
                deficit = max(0.0, demand - base_cap)
                baseline_bed_shortage += deficit

        # Baseline equipment deficits: assumes uncoordinated allocation
        for res in params.resource_requirements:
            avail = float(res.available_inventory)
            static_per_dept = avail / max(1, len(params.department_demands))
            for dept in params.department_demands:
                ratio = float(res.ratios_per_department.get(dept.department_id, 0.0))
                if ratio <= 0:
                    continue
                for t in range(horizon):
                    demand = float(dept.demand_series[t])
                    req = ratio * demand
                    shortfall = max(0.0, req - static_per_dept)
                    baseline_equip_deficit += shortfall

        net_bed_averted = max(0.0, baseline_bed_shortage - optimized_bed_shortage)
        shortage_red_pct = (
            (net_bed_averted / baseline_bed_shortage * 100.0)
            if baseline_bed_shortage > 0.0
            else 0.0
        )

        net_equip_averted = max(0.0, baseline_equip_deficit - optimized_equip_deficit)
        equip_red_pct = (
            (net_equip_averted / baseline_equip_deficit * 100.0)
            if baseline_equip_deficit > 0.0
            else 0.0
        )

        return BaselineComparison(
            baseline_total_bed_shortage=round(baseline_bed_shortage, 2),
            baseline_total_equipment_deficit=round(baseline_equip_deficit, 2),
            optimized_total_bed_shortage=round(optimized_bed_shortage, 2),
            optimized_total_equipment_deficit=round(optimized_equip_deficit, 2),
            shortage_reduction_pct=round(shortage_red_pct, 1),
            equipment_deficit_reduction_pct=round(equip_red_pct, 1),
            net_unmet_demand_averted=round(net_bed_averted, 2),
        )

    @staticmethod
    def _generate_recommendations(
        status: OptimizationStatus,
        surge_activated: int,
        bed_shortage: float,
        binding: list[str],
        baseline: BaselineComparison,
    ) -> tuple[list[str], list[str]]:
        """Generates plain-language operational takeaways and cautionary notices."""
        recs: list[str] = []
        warns: list[str] = [
            "HYPOTHETICAL PLAN ONLY: This optimization recommendation has NOT been applied to live hospital beds or inventory.",
            "All resource reallocations and surge bed conversions require manual administrative and clinical review before execution.",
        ]

        if status == OptimizationStatus.OPTIMAL:
            recs.append(
                f"Optimal allocation identified: activates a total of {surge_activated} surge bed-periods across the horizon."
            )
            if baseline.shortage_reduction_pct and baseline.shortage_reduction_pct > 0:
                recs.append(
                    f"Averts {baseline.net_unmet_demand_averted:.0f} patient-days of bed deficit "
                    f"({baseline.shortage_reduction_pct:.1f}% shortage reduction compared to status quo)."
                )
            if bed_shortage > 0:
                recs.append(
                    f"Residual unmet bed demand of {bed_shortage:.1f} patient-days remains due to hard facility surge constraints."
                )
            for b in binding:
                recs.append(f"Binding Operational Limit: {b}.")

        elif status == OptimizationStatus.INFEASIBLE:
            warns.append("Problem is mathematically infeasible under current hard constraints.")
            recs.append("Check mandatory minimum equipment ratios or relax surge bed limits.")

        elif status == OptimizationStatus.TIMEOUT:
            warns.append(
                "Solver timed out before proving optimality. Intermediate feasible plan returned."
            )

        return recs, warns

    async def run_optimization(
        self, request: OptimizationRequest, user: UserDocument
    ) -> OptimizationResponse:
        """Executes a resource optimization solve and records the result."""
        params = request.parameters

        # If demands or resources are empty, populate standard baseline
        if not params.department_demands:
            default_depts, default_res = await self.gather_default_baseline(params.horizon)
            params.department_demands = default_depts
            if not params.resource_requirements:
                params.resource_requirements = default_res

        # Input validation
        errors = SolutionValidator.validate_inputs(params)
        if errors:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"message": "Invalid optimization parameters", "errors": errors},
            )

        # Build MILP matrices
        problem = OptimizationProblemBuilder.build(params)

        # Execute solver
        opt_status, msg, x_sol, solve_time, gap = self.solver.solve(
            problem, time_limit_seconds=params.time_limit_seconds
        )

        # Post-solve extraction & validation
        if x_sol is not None:
            allocations, breakdown = self.solver.extract_allocations(problem, x_sol)
            validation = SolutionValidator.validate_solution(problem, x_sol)
            binding = SolutionValidator.identify_binding_constraints(problem, x_sol)
        else:
            allocations = []
            breakdown = None  # type: ignore[assignment]
            validation = SolutionValidator.validate_solution(problem, None)
            binding = []

        # Counterfactual baseline
        opt_shortage = breakdown.total_bed_shortage if breakdown else 0.0
        opt_equip_def = breakdown.total_equipment_deficit if breakdown else 0.0
        baseline_comp = self._calculate_baseline(params, opt_shortage, opt_equip_def)

        # Recommendations & notices
        surge_total = breakdown.total_surge_beds_activated if breakdown else 0
        recs, warns = self._generate_recommendations(
            opt_status, surge_total, opt_shortage, binding, baseline_comp
        )

        provenance = {
            "solver": self.solver.name,
            "version": self.solver.version,
            "forecast_source": params.forecast_source or "baseline_census",
            "executed_by": user.email,
            "timestamp": datetime.now(tz=UTC).isoformat(),
        }
        if params.origin_simulation_id:
            provenance["origin_simulation_id"] = params.origin_simulation_id
        if params.origin_scenario_name:
            provenance["origin_scenario_name"] = params.origin_scenario_name

        result = OptimizationResult(
            status=opt_status,
            status_message=msg,
            solver_name=self.solver.name,
            solver_version=self.solver.version,
            solve_time_seconds=round(solve_time, 4),
            optimality_gap=gap,
            is_optimal=(opt_status == OptimizationStatus.OPTIMAL),
            is_feasible=(
                x_sol is not None
                and opt_status in (OptimizationStatus.OPTIMAL, OptimizationStatus.FEASIBLE)
            ),
            horizon=params.horizon,
            cadence=params.cadence,
            allocations=allocations,
            objective_breakdown=breakdown,
            constraint_validation=validation,
            baseline_comparison=baseline_comp,
            binding_constraints=binding,
            recommendations=recs,
            warnings=warns,
            provenance=provenance,
        )

        run_id = f"OPT-{uuid.uuid4().hex[:8].upper()}"

        # Generate evidence-based explanation package (Chunk 3.4)
        explanation = OptimizationExplanationGenerator.generate(
            run_id=run_id,
            params=params,
            result=result,
            problem=problem,
        )
        result.explanation = explanation

        doc = OptimizationRunDocument(
            run_id=run_id,
            plan_name=request.plan_name,
            parameters=params,
            result=result,
            created_by=user.user_id,
        )

        # In-memory session persistence
        self._session_runs[run_id] = doc

        # Database persistence
        if self.optimizations_repo:
            try:
                await self.optimizations_repo.create_optimization_run(doc)
            except Exception as e:
                logger.warning("Could not persist optimization run to database: %s", e)

        # Audit logging
        if self.audit_repo:
            try:
                audit_entry = AuditLogCreate(
                    actor_type=ActorType.USER,
                    actor_id=user.user_id,
                    action="OPTIMIZATION_RUN_EXECUTED",
                    entity_type="OPTIMIZATION",
                    entity_id=run_id,
                    timestamp=datetime.now(tz=UTC),
                    details={
                        "department_id": user.department_id,
                        "plan_name": request.plan_name,
                        "status": opt_status.value,
                        "objective_value": breakdown.weighted_objective_value
                        if breakdown
                        else None,
                        "solve_time": solve_time,
                    },
                )
                await self.audit_repo.create_audit_log(audit_entry)
            except Exception as e:
                logger.warning("Failed to record optimization audit log: %s", e)

        return OptimizationResponse(
            run_id=run_id,
            plan_name=request.plan_name,
            parameters=params,
            result=result,
            created_by=user.user_id,
            created_at=doc.created_at,
        )

    async def get_optimization(self, run_id: str) -> OptimizationResponse:
        """Retrieves a historical optimization plan by run_id."""
        doc: OptimizationRunDocument | None = None
        if run_id in self._session_runs:
            doc = self._session_runs[run_id]
        elif self.optimizations_repo:
            try:
                doc = await self.optimizations_repo.find_by_id(run_id)
            except Exception as e:
                logger.debug("Error querying optimizations_repo: %s", e)

        if not doc or not hasattr(doc, "run_id") or not isinstance(doc.run_id, str):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Optimization run '{run_id}' not found.",
            )

        # Backwards compatibility: generate explanation if missing from older runs
        if doc.result.explanation is None:
            doc.result.explanation = OptimizationExplanationGenerator.generate(
                run_id=doc.run_id,
                params=doc.parameters,
                result=doc.result,
            )

        return OptimizationResponse(
            run_id=doc.run_id,
            plan_name=doc.plan_name,
            parameters=doc.parameters,
            result=doc.result,
            created_by=doc.created_by,
            created_at=doc.created_at,
        )

    async def get_optimization_explanation(self, run_id: str) -> OptimizationExplanationResponse:
        """Retrieves the evidence-based explanation package for an optimization run (Chunk 3.4)."""
        run = await self.get_optimization(run_id)
        if run.result.explanation is None:
            run.result.explanation = OptimizationExplanationGenerator.generate(
                run_id=run.run_id,
                params=run.parameters,
                result=run.result,
            )

        return OptimizationExplanationResponse(
            run_id=run.run_id,
            plan_name=run.plan_name,
            explanation=run.result.explanation,
            created_at=run.created_at,
        )

    async def list_optimizations(
        self, page: int = 1, page_size: int = 20
    ) -> tuple[list[OptimizationResponse], int]:
        """Lists historical optimization runs ordered by creation timestamp."""
        skip = (page - 1) * page_size
        runs_dict: dict[str, OptimizationResponse] = {}

        for run_id, doc in self._session_runs.items():
            runs_dict[run_id] = OptimizationResponse(
                run_id=doc.run_id,
                plan_name=doc.plan_name,
                parameters=doc.parameters,
                result=doc.result,
                created_by=doc.created_by,
                created_at=doc.created_at,
            )

        if self.optimizations_repo:
            try:
                db_runs, _ = await self.optimizations_repo.list_optimization_runs(skip=0, limit=100)
                if isinstance(db_runs, list):
                    for doc in db_runs:
                        if (
                            hasattr(doc, "run_id")
                            and isinstance(doc.run_id, str)
                            and doc.run_id not in runs_dict
                        ):
                            runs_dict[doc.run_id] = OptimizationResponse(
                                run_id=doc.run_id,
                                plan_name=doc.plan_name,
                                parameters=doc.parameters,
                                result=doc.result,
                                created_by=doc.created_by,
                                created_at=doc.created_at,
                            )
            except Exception as e:
                logger.debug("Could not query optimization_runs from db: %s", e)

        all_runs = sorted(runs_dict.values(), key=lambda r: r.created_at, reverse=True)
        total = len(all_runs)
        paginated = all_runs[skip : skip + page_size]
        return paginated, total

    async def prepare_optimization_from_simulation(
        self, simulation_id: str
    ) -> SimulationToOptimizationPreview:
        """
        Derives validated, pre-populated optimization inputs directly from a what-if simulation run (Chunk 3.5).
        Maps the simulation horizon, scales department demands by simulated surges, aligns
        inventory bottlenecks, and records provenance without fabricating data.
        """
        sim_doc = None
        if simulation_id in SimulationService._session_runs:
            sim_doc = SimulationService._session_runs[simulation_id]
        elif self.simulations_repo:
            try:
                sim_doc = await self.simulations_repo.find_by_id(simulation_id)
            except Exception as e:
                logger.debug("Error querying simulations_repo: %s", e)

        if not sim_doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Simulation run '{simulation_id}' not found.",
            )

        horizon = min(30, max(1, sim_doc.parameters.horizon_days))
        cadence = CadenceType.DAILY
        default_depts, default_resources = await self.gather_default_baseline(horizon=horizon)

        scenario_type = (
            sim_doc.scenario_type.value
            if hasattr(sim_doc.scenario_type, "value")
            else str(sim_doc.scenario_type)
        )

        max_surge = 25
        rationale = ""

        sim_dept = sim_doc.parameters.department_id
        projections = list(getattr(sim_doc.outcome, "projections", None) or [])
        if scenario_type in (ScenarioType.ADMISSION_SURGE, "ADMISSION_SURGE") and sim_dept and projections:
            # Use the simulated demand itself for the simulated department:
            # prospective load = occupancy% x simulated capacity.
            summary = sim_doc.baseline_summary
            base_beds = summary.get("total_beds", 0) if isinstance(summary, dict) else summary.total_beds
            sim_capacity = max(1, int(base_beds) + sim_doc.parameters.capacity_delta_beds)
            series = [round(p.projected_occupancy_pct / 100.0 * sim_capacity, 1) for p in projections]
            for dept in default_depts:
                if dept.department_id == sim_dept:
                    dept.demand_series = (series + [series[-1]] * horizon)[:horizon]
            rationale = (
                f"{sim_dept} demand taken from the simulated trajectory "
                f"(admissions {sim_doc.parameters.admission_surge_pct:+.0f}%, "
                f"discharges {getattr(sim_doc.parameters, 'discharge_change_pct', 0.0):+.0f}%); "
                "other departments use their census forecast."
            )
        elif scenario_type in (ScenarioType.ADMISSION_SURGE, "ADMISSION_SURGE"):
            surge_pct = sim_doc.parameters.admission_surge_pct
            multiplier = 1.0 + (surge_pct / 100.0)
            for dept in default_depts:
                dept.demand_series = [
                    round(max(0.0, d * multiplier), 1) for d in dept.demand_series
                ]
            rationale = (
                f"Department demand series scaled by +{surge_pct}% across a {horizon}-day horizon "
                f"matching simulated prospective admission surge."
            )
        elif scenario_type in (ScenarioType.BED_CAPACITY_CHANGE, "BED_CAPACITY_CHANGE"):
            delta = sim_doc.parameters.capacity_delta_beds
            max_surge = max(5, 25 + delta)
            rationale = (
                f"Baseline department demands maintained while surge bed buffer pool adjusted to {max_surge} beds "
                f"reflecting simulated capacity alteration ({'+' if delta > 0 else ''}{delta} beds)."
            )
        elif scenario_type in (ScenarioType.RESOURCE_BOTTLENECK, "RESOURCE_BOTTLENECK"):
            r_type = sim_doc.parameters.resource_type or "VENTILATOR"
            ratio = sim_doc.parameters.resource_ratio_per_bed or 0.8
            avail_delta = sim_doc.parameters.resource_availability_delta or 0
            for res in default_resources:
                if res.resource_type == r_type:
                    res.available_inventory = max(0, res.available_inventory + avail_delta)
                    for dept_id in res.ratios_per_department:
                        res.ratios_per_department[dept_id] = ratio
            rationale = (
                f"Configured {r_type} demand ratio to {ratio} units/bed and adjusted available inventory "
                f"by {avail_delta} units matching the simulated equipment bottleneck."
            )
        else:
            rationale = f"Mapped baseline department demands and resource pool across {horizon}-day planning horizon."

        plan_name = f"Optimized Plan · {sim_doc.scenario_name}"

        params = OptimizationParameters(
            horizon=horizon,
            cadence=cadence,
            max_surge_beds=max_surge,
            objective_type=OptimizationObjectiveType.BALANCED,
            department_demands=default_depts,
            resource_requirements=default_resources,
            forecast_source=f"simulation:{scenario_type}:{sim_doc.simulation_id}",
            origin_simulation_id=sim_doc.simulation_id,
            origin_scenario_name=sim_doc.scenario_name,
        )

        return SimulationToOptimizationPreview(
            simulation_id=sim_doc.simulation_id,
            scenario_name=sim_doc.scenario_name,
            scenario_type=scenario_type,
            suggested_plan_name=plan_name,
            parameters=params,
            demand_derivation_rationale=rationale,
        )

    async def compare_simulation_and_optimization(
        self, simulation_id: str, run_id: str
    ) -> DecisionComparison:
        """
        Assembles a rigorous 3-way cross-workflow comparison between Baseline,
        Unmitigated Simulation, and Optimized Allocation Plan (Chunk 3.5).
        """
        sim_doc = None
        if simulation_id in SimulationService._session_runs:
            sim_doc = SimulationService._session_runs[simulation_id]
        elif self.simulations_repo:
            try:
                sim_doc = await self.simulations_repo.find_by_id(simulation_id)
            except Exception as e:
                logger.debug("Error querying simulations_repo: %s", e)

        if not sim_doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Simulation run '{simulation_id}' not found.",
            )

        opt_resp = await self.get_optimization(run_id)
        opt_res = opt_resp.result
        opt_breakdown = opt_res.objective_breakdown

        sim_out = sim_doc.outcome
        sim_peak_deficit = float(sim_out.peak_bed_deficit)
        sim_days_shortage = float(sim_out.days_in_shortage)
        sim_unmet = float(sim_out.total_unmet_admissions)
        sim_equip_def = float(sim_out.peak_resource_deficit or 0.0)

        opt_shortage = float(opt_breakdown.total_bed_shortage if opt_breakdown else 0.0)
        opt_equip_def = float(opt_breakdown.total_equipment_deficit if opt_breakdown else 0.0)
        opt_surge_used = int(opt_breakdown.total_surge_beds_activated if opt_breakdown else 0)
        opt_transfer_churn = float(
            opt_breakdown.total_equipment_transfers if opt_breakdown else 0.0
        )
        opt_score = float(opt_breakdown.weighted_objective_value if opt_breakdown else 0.0)

        # Compute peak bed deficit & shortage periods in the optimized plan
        opt_peak_deficit = 0.0
        opt_shortage_periods = 0
        for p in opt_res.allocations:
            if p.total_bed_shortage > opt_peak_deficit:
                opt_peak_deficit = round(p.total_bed_shortage, 1)
            if p.total_bed_shortage > 0.01:
                opt_shortage_periods += 1

        # Averted metrics with zero-baseline division protection
        averted_peak = max(0.0, sim_peak_deficit - opt_peak_deficit)
        peak_pct = (
            round((averted_peak / sim_peak_deficit) * 100.0, 1) if sim_peak_deficit > 0 else 0.0
        )

        averted_days = max(0.0, sim_days_shortage - float(opt_shortage_periods))
        days_pct = (
            round((averted_days / sim_days_shortage) * 100.0, 1) if sim_days_shortage > 0 else 0.0
        )

        averted_unmet = max(0.0, sim_unmet - opt_shortage)
        unmet_pct = round((averted_unmet / sim_unmet) * 100.0, 1) if sim_unmet > 0 else 0.0

        averted_equip = max(0.0, sim_equip_def - opt_equip_def)
        equip_pct = round((averted_equip / sim_equip_def) * 100.0, 1) if sim_equip_def > 0 else 0.0

        metrics = [
            DecisionMetricComparison(
                metric_name="Peak Bed Deficit",
                unit="beds",
                baseline_value=0.0,
                simulation_value=sim_peak_deficit,
                optimized_value=opt_peak_deficit,
                averted_shortage=round(averted_peak, 1),
                improvement_pct=peak_pct,
                notes=(
                    f"Peak bed shortage reduced from {sim_peak_deficit} to {opt_peak_deficit} beds."
                    if averted_peak > 0
                    else "No peak bed deficit observed."
                ),
            ),
            DecisionMetricComparison(
                metric_name="Shortage Duration",
                unit="days",
                baseline_value=0.0,
                simulation_value=sim_days_shortage,
                optimized_value=float(opt_shortage_periods),
                averted_shortage=round(averted_days, 1),
                improvement_pct=days_pct,
                notes=(
                    f"{int(averted_days)} days of hospital bed capacity shortage eliminated."
                    if averted_days > 0
                    else "Bed capacity remained sufficient."
                ),
            ),
            DecisionMetricComparison(
                metric_name="Cumulative Unmet Demand",
                unit="patient-days",
                baseline_value=0.0,
                simulation_value=sim_unmet,
                optimized_value=round(opt_shortage, 1),
                averted_shortage=round(averted_unmet, 1),
                improvement_pct=unmet_pct,
                notes=f"{round(averted_unmet, 1)} patient-days of unmet admissions averted.",
            ),
            DecisionMetricComparison(
                metric_name="Surge Capacity Deployed",
                unit="beds",
                baseline_value=0.0,
                simulation_value=0.0,
                optimized_value=float(opt_surge_used),
                averted_shortage=0.0,
                improvement_pct=None,
                notes=f"{opt_surge_used} surge beds activated out of {opt_resp.parameters.max_surge_beds} pool limit.",
            ),
            DecisionMetricComparison(
                metric_name="Equipment Deficit",
                unit="units",
                baseline_value=0.0,
                simulation_value=sim_equip_def,
                optimized_value=opt_equip_def,
                averted_shortage=round(averted_equip, 1),
                improvement_pct=equip_pct,
                notes=(
                    f"{round(averted_equip, 1)} equipment deficit units eliminated through dynamic allocation."
                    if averted_equip > 0
                    else "Equipment inventories fully satisfied demand."
                ),
            ),
        ]

        scenario_type = (
            sim_doc.scenario_type.value
            if hasattr(sim_doc.scenario_type, "value")
            else str(sim_doc.scenario_type)
        )

        decision_summary = (
            f"Under hypothetical scenario '{sim_doc.scenario_name}', unmitigated operations projected "
            f"a peak deficit of {sim_peak_deficit} beds across {int(sim_days_shortage)} shortage days. "
            f"The HiGHS MILP optimizer recommends activating {opt_surge_used} surge beds, "
            f"reducing the peak deficit to {opt_peak_deficit} beds ({peak_pct}% reduction) and "
            f"eliminating {int(averted_days)} shortage days ({days_pct}% reduction). "
            f"Total evaluated objective penalty score is {opt_score:.1f}."
        )

        return DecisionComparison(
            simulation_id=sim_doc.simulation_id,
            scenario_name=sim_doc.scenario_name,
            scenario_type=scenario_type,
            optimization_run_id=opt_resp.run_id,
            plan_name=opt_resp.plan_name,
            horizon=opt_resp.parameters.horizon,
            cadence=opt_resp.parameters.cadence,
            metrics=metrics,
            surge_beds_activated=opt_surge_used,
            max_surge_pool=opt_resp.parameters.max_surge_beds,
            equipment_deficit_resolved=round(averted_equip, 1),
            transfer_churn=round(opt_transfer_churn, 1),
            total_objective_score=round(opt_score, 2),
            solver_status=opt_res.status,
            is_optimal=opt_res.is_optimal,
            bottlenecks_encountered=opt_res.binding_constraints,
            decision_summary=decision_summary,
        )
