"""
AI Operations & Learning Service

Analyzes app operations, trading results, code quality, and generates
recommendations for improvement using Claude AI.

Components:
1. Operation Analyzer - Detects incidents and anomalies
2. Performance Evaluator - Tracks model and trading metrics
3. Code Analyst - Reviews code quality with AI
4. Feature Recommender - Suggests new features
5. Model Optimizer - Recommends model improvements
6. Report Generator - Creates comprehensive analysis reports
"""

import ast
import json
import logging
import re
from datetime import UTC, datetime, timedelta


def utc_now():
    """Return current UTC time (timezone-aware). Use instead of utc_now()."""
    return datetime.now(UTC)


from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import and_, desc
from sqlalchemy.orm import Session

from src.config.settings import config, get_settings
from src.database.ops_models import (
    AIAnalysisReport,
    AnalysisStatus,
    AnalysisTask,
    CodeIssue,
    FeatureRecommendation,
    IncidentSeverity,
    ModelOptimization,
    OperationIncident,
    PerformanceMetric,
)

logger = logging.getLogger(__name__)


# =============================================================================
# DATA CLASSES
# =============================================================================


@dataclass
class AnalysisContext:
    """Context for AI analysis"""

    time_period: str  # 'daily', 'weekly', 'monthly'
    start_date: datetime
    end_date: datetime
    incidents: list[dict] = field(default_factory=list)
    metrics: list[dict] = field(default_factory=list)
    code_issues: list[dict] = field(default_factory=list)
    user_feedback: list[dict] = field(default_factory=list)
    trading_data: dict = field(default_factory=dict)
    log_entries: list[str] = field(default_factory=list)


@dataclass
class HealthScores:
    """System health scores"""

    overall: float
    operational: float
    model: float
    code: float

    def to_dict(self) -> dict[str, float]:
        return {
            "overall": self.overall,
            "operational": self.operational,
            "model": self.model,
            "code": self.code,
        }


# =============================================================================
# MAIN SERVICE CLASS
# =============================================================================


class AIOperationsService:
    """
    Main AI Operations service that coordinates all analysis components.
    """

    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self._claude_client = None
        self._project_root = Path(__file__).parent.parent.parent

    @property
    def claude_client(self):
        """Lazy-load Claude client"""
        if self._claude_client is None:
            try:
                import anthropic

                api_key = config.ANTHROPIC_API_KEY
                if api_key:
                    self._claude_client = anthropic.Anthropic(api_key=api_key)
                    logger.info("Claude client initialized for AI Ops")
                else:
                    logger.warning("No Anthropic API key configured")
            except ImportError:
                logger.warning("Anthropic package not installed")
        return self._claude_client

    # =========================================================================
    # MAIN ANALYSIS ORCHESTRATION
    # =========================================================================

    def run_full_analysis(self, days_back: int = 7) -> AIAnalysisReport:
        """
        Run comprehensive analysis of all system components.

        Args:
            days_back: Number of days to analyze

        Returns:
            AIAnalysisReport with all findings
        """
        start_time = utc_now()
        end_date = utc_now()
        start_date = end_date - timedelta(days=days_back)

        # Create analysis task
        task = AnalysisTask(
            task_type="full_analysis",
            description=f"Full system analysis for past {days_back} days",
            status=AnalysisStatus.RUNNING,
            started_at=utc_now(),
            triggered_by="admin",
        )
        self.db.add(task)
        self.db.commit()

        try:
            # 1. Analyze operations and detect incidents
            task.current_step = "Analyzing operations..."
            task.progress = 10.0
            self.db.commit()

            incidents = self.analyze_operations(days_back)

            # 2. Evaluate performance metrics
            task.current_step = "Evaluating performance..."
            task.progress = 30.0
            self.db.commit()

            performance = self.evaluate_performance(start_date, end_date)

            # 3. Analyze code quality
            task.current_step = "Reviewing code quality..."
            task.progress = 50.0
            self.db.commit()

            code_issues = self.analyze_code_quality()

            # 4. Generate feature recommendations
            task.current_step = "Generating feature recommendations..."
            task.progress = 70.0
            self.db.commit()

            features = self.recommend_features()

            # 5. Generate model optimizations
            task.current_step = "Analyzing model performance..."
            task.progress = 85.0
            self.db.commit()

            optimizations = self.suggest_model_optimizations()

            # 6. Calculate health scores
            health = self._calculate_health_scores(incidents, code_issues, performance)

            # 7. Generate comprehensive report with Claude
            task.current_step = "Generating AI report..."
            task.progress = 95.0
            self.db.commit()

            context = AnalysisContext(
                time_period="weekly" if days_back >= 7 else "daily",
                start_date=start_date,
                end_date=end_date,
                incidents=[i.to_dict() for i in incidents],
                metrics=performance,
                code_issues=[i.to_dict() for i in code_issues],
                trading_data=self._get_trading_summary(start_date, end_date),
            )

            report = self._generate_report(context, health, features, optimizations)

            # Update task
            task.status = AnalysisStatus.COMPLETED
            task.completed_at = utc_now()
            task.progress = 100.0
            task.results_summary = {
                "health_score": health.overall,
                "incidents_found": len(incidents),
                "code_issues_found": len(code_issues),
                "features_recommended": len(features),
                "optimizations_suggested": len(optimizations),
            }
            self.db.commit()

            logger.info(f"Full analysis completed in {(utc_now() - start_time).seconds}s")
            return report

        except Exception as e:
            task.status = AnalysisStatus.FAILED
            task.error_message = str(e)
            self.db.commit()
            logger.error(f"Analysis failed: {e}")
            raise

    # =========================================================================
    # OPERATION ANALYZER
    # =========================================================================

    def analyze_operations(self, days_back: int = 7) -> list[OperationIncident]:
        """
        Analyze app operations and detect incidents from logs.
        """
        incidents = []
        _start_date = utc_now() - timedelta(days=days_back)

        # Parse log files
        log_entries = self._parse_logs(days_back)

        # Detect API errors
        api_errors = self._detect_api_errors(log_entries)
        for error in api_errors:
            incident = self._create_or_update_incident(
                title=f"API Error: {error['endpoint']}",
                description=f"API endpoint {error['endpoint']} returned {error['status_code']} errors",
                severity=IncidentSeverity.HIGH if error["count"] > 10 else IncidentSeverity.MEDIUM,
                incident_type="api_error",
                metrics=error,
                detected_by="operation_analyzer",
            )
            if incident:
                incidents.append(incident)

        # Detect exceptions
        exceptions = self._detect_exceptions(log_entries)
        for exc in exceptions:
            incident = self._create_or_update_incident(
                title=f"Exception: {exc['type']}",
                description=exc["message"],
                severity=IncidentSeverity.HIGH,
                incident_type="exception",
                stack_trace=exc.get("traceback"),
                detected_by="operation_analyzer",
            )
            if incident:
                incidents.append(incident)

        # Detect slow operations
        slow_ops = self._detect_slow_operations(log_entries)
        for op in slow_ops:
            incident = self._create_or_update_incident(
                title=f"Slow Operation: {op['operation']}",
                description=f"Operation {op['operation']} took {op['duration_ms']}ms (threshold: {op['threshold_ms']}ms)",
                severity=IncidentSeverity.MEDIUM,
                incident_type="performance",
                metrics=op,
                detected_by="operation_analyzer",
            )
            if incident:
                incidents.append(incident)

        logger.info(f"Detected {len(incidents)} operational incidents")
        return incidents

    def _parse_logs(self, days_back: int) -> list[dict]:
        """Parse log files from the logs directory."""
        log_entries = []
        logs_dir = self._project_root / "logs"

        if not logs_dir.exists():
            return log_entries

        cutoff_date = utc_now() - timedelta(days=days_back)

        for log_file in logs_dir.glob("*.log"):
            try:
                with open(log_file) as f:
                    for line in f:
                        try:
                            # Try to parse structured log entry
                            if line.strip():
                                entry = self._parse_log_line(line)
                                if entry and entry.get("timestamp"):
                                    if entry["timestamp"] >= cutoff_date:
                                        log_entries.append(entry)
                        except Exception:
                            continue
            except Exception as e:
                logger.warning(f"Could not parse log file {log_file}: {e}")

        return log_entries

    def _parse_log_line(self, line: str) -> dict | None:
        """Parse a single log line."""
        # Common log format: TIMESTAMP - LEVEL - MODULE - MESSAGE
        patterns = [
            r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}),?\d* - (\w+) - ([\w.]+) - (.+)",
            r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}) \[(\w+)\] (.+)",
        ]

        for pattern in patterns:
            match = re.match(pattern, line)
            if match:
                groups = match.groups()
                try:
                    timestamp = datetime.fromisoformat(groups[0].replace(",", "."))
                except (ValueError, TypeError):
                    timestamp = utc_now()

                return {
                    "timestamp": timestamp,
                    "level": groups[1] if len(groups) > 1 else "INFO",
                    "module": groups[2] if len(groups) > 2 else "unknown",
                    "message": groups[-1],
                    "raw": line,
                }

        return None

    def _detect_api_errors(self, log_entries: list[dict]) -> list[dict]:
        """Detect API errors from logs."""
        errors = {}

        for entry in log_entries:
            if entry.get("level") in ["ERROR", "WARNING"]:
                msg = entry.get("message", "")
                # Look for HTTP status codes
                status_match = re.search(r"(\d{3})\s*(error|failed|timeout)", msg.lower())
                if status_match:
                    endpoint = self._extract_endpoint(msg)
                    key = f"{endpoint}:{status_match.group(1)}"
                    if key not in errors:
                        errors[key] = {
                            "endpoint": endpoint,
                            "status_code": status_match.group(1),
                            "count": 0,
                            "first_seen": entry["timestamp"],
                            "last_seen": entry["timestamp"],
                        }
                    errors[key]["count"] += 1
                    errors[key]["last_seen"] = entry["timestamp"]

        return list(errors.values())

    def _detect_exceptions(self, log_entries: list[dict]) -> list[dict]:
        """Detect exceptions from logs."""
        exceptions = []

        for entry in log_entries:
            if entry.get("level") == "ERROR":
                msg = entry.get("message", "")
                if (
                    "exception" in msg.lower()
                    or "error" in msg.lower()
                    or "traceback" in msg.lower()
                ):
                    exc_type = self._extract_exception_type(msg)
                    exceptions.append(
                        {
                            "type": exc_type,
                            "message": msg[:500],
                            "traceback": entry.get("raw", ""),
                            "timestamp": entry["timestamp"],
                        }
                    )

        return exceptions[:50]  # Limit to 50 most recent

    def _detect_slow_operations(self, log_entries: list[dict]) -> list[dict]:
        """Detect slow operations from logs."""
        slow_ops = []
        threshold_ms = 5000  # 5 seconds

        for entry in log_entries:
            msg = entry.get("message", "")
            # Look for timing information
            time_match = re.search(r"took\s+(\d+\.?\d*)\s*(ms|s|seconds)", msg.lower())
            if time_match:
                duration = float(time_match.group(1))
                unit = time_match.group(2)

                if unit in ["s", "seconds"]:
                    duration *= 1000  # Convert to ms

                if duration > threshold_ms:
                    operation = self._extract_operation_name(msg)
                    slow_ops.append(
                        {
                            "operation": operation,
                            "duration_ms": duration,
                            "threshold_ms": threshold_ms,
                            "timestamp": entry["timestamp"],
                        }
                    )

        return slow_ops

    def _extract_endpoint(self, msg: str) -> str:
        """Extract API endpoint from log message."""
        match = re.search(r"(/[\w/\-]+)", msg)
        return match.group(1) if match else "unknown"

    def _extract_exception_type(self, msg: str) -> str:
        """Extract exception type from message."""
        match = re.search(r"(\w+Error|\w+Exception)", msg)
        return match.group(1) if match else "UnknownError"

    def _extract_operation_name(self, msg: str) -> str:
        """Extract operation name from message."""
        match = re.search(r"([\w_]+)\s+took", msg)
        return match.group(1) if match else "unknown_operation"

    def _create_or_update_incident(
        self,
        title: str,
        description: str,
        severity: IncidentSeverity,
        incident_type: str,
        metrics: dict = None,
        stack_trace: str = None,
        detected_by: str = "system",
    ) -> OperationIncident | None:
        """Create new incident or update existing one if similar."""
        # Check for existing similar incident
        existing = (
            self.db.query(OperationIncident)
            .filter(
                and_(
                    OperationIncident.title == title,
                    OperationIncident.is_resolved.is_(False),
                    OperationIncident.detected_at >= utc_now() - timedelta(days=1),
                )
            )
            .first()
        )

        if existing:
            existing.occurrence_count += 1
            existing.last_seen_at = utc_now()
            if metrics:
                existing.metrics = {**existing.metrics, **metrics} if existing.metrics else metrics
            self.db.commit()
            return None  # Return None since we just updated

        # Create new incident
        incident = OperationIncident(
            title=title,
            description=description,
            severity=severity,
            incident_type=incident_type,
            metrics=metrics or {},
            stack_trace=stack_trace,
            detected_by=detected_by,
        )
        self.db.add(incident)
        self.db.commit()

        return incident

    # =========================================================================
    # PERFORMANCE EVALUATOR
    # =========================================================================

    def evaluate_performance(self, start_date: datetime, end_date: datetime) -> list[dict]:
        """Evaluate system performance metrics."""
        metrics = []

        # Get existing metrics from database
        existing = (
            self.db.query(PerformanceMetric)
            .filter(PerformanceMetric.metric_date.between(start_date, end_date))
            .all()
        )

        metrics = [m.to_dict() for m in existing]

        # If no recent metrics, create placeholder
        if not metrics:
            # In real implementation, this would calculate from actual data
            logger.info("No performance metrics found for period, using defaults")

        return metrics

    def detect_model_drift(self) -> tuple[bool, float, str]:
        """
        Detect if model performance is degrading.

        Returns: (has_drift, drift_score, explanation)
        """
        # Get recent vs historical metrics
        recent = (
            self.db.query(PerformanceMetric)
            .filter(PerformanceMetric.metric_date >= utc_now() - timedelta(days=7))
            .all()
        )

        historical = (
            self.db.query(PerformanceMetric)
            .filter(
                and_(
                    PerformanceMetric.metric_date >= utc_now() - timedelta(days=30),
                    PerformanceMetric.metric_date < utc_now() - timedelta(days=7),
                )
            )
            .all()
        )

        if not recent or not historical:
            return False, 0.0, "Insufficient data for drift detection"

        # Calculate average accuracy
        recent_acc = sum(m.model_accuracy or 0 for m in recent) / len(recent)
        hist_acc = sum(m.model_accuracy or 0 for m in historical) / len(historical)

        if hist_acc == 0:
            return False, 0.0, "No historical accuracy data"

        accuracy_drop = (hist_acc - recent_acc) / hist_acc
        drift_score = min(abs(accuracy_drop), 1.0)

        has_drift = accuracy_drop > 0.1  # 10% drop threshold

        if has_drift:
            explanation = f"Model accuracy dropped {accuracy_drop * 100:.1f}% from {hist_acc * 100:.1f}% to {recent_acc * 100:.1f}%"
        else:
            explanation = f"Model performance stable (accuracy: {recent_acc * 100:.1f}%)"

        return has_drift, drift_score, explanation

    # =========================================================================
    # CODE ANALYST
    # =========================================================================

    def analyze_code_quality(self) -> list[CodeIssue]:
        """
        Analyze code quality using static analysis and AI review.
        """
        issues = []
        src_dir = self._project_root / "src"

        if not src_dir.exists():
            return issues

        # Scan Python files
        for py_file in src_dir.rglob("*.py"):
            if "__pycache__" in str(py_file):
                continue

            try:
                file_issues = self._analyze_file(py_file)
                issues.extend(file_issues)
            except Exception as e:
                logger.warning(f"Could not analyze {py_file}: {e}")

        # Save issues to database
        for issue in issues:
            self.db.add(issue)

        if issues:
            self.db.commit()

        logger.info(f"Found {len(issues)} code quality issues")
        return issues

    def _analyze_file(self, file_path: Path) -> list[CodeIssue]:
        """Analyze a single Python file for issues."""
        issues = []

        try:
            with open(file_path, encoding="utf-8") as f:
                content = f.read()
                lines = content.split("\n")
        except (OSError, UnicodeDecodeError) as e:
            logger.debug(f"Could not read file {file_path}: {e}")
            return issues

        rel_path = str(file_path.relative_to(self._project_root))

        # Check for long functions
        try:
            tree = ast.parse(content)
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef):
                    func_length = (
                        node.end_lineno - node.lineno if hasattr(node, "end_lineno") else 0
                    )
                    if func_length > 50:
                        issues.append(
                            CodeIssue(
                                issue_type="code_smell",
                                category="long_method",
                                severity=IncidentSeverity.MEDIUM,
                                priority=6,
                                file_path=rel_path,
                                function_name=node.name,
                                line_start=node.lineno,
                                line_end=node.end_lineno if hasattr(node, "end_lineno") else None,
                                title=f"Long function: {node.name}",
                                description=f"Function '{node.name}' is {func_length} lines long. Consider breaking it into smaller functions.",
                                suggested_fix="Extract logical sections into separate helper functions for better readability and maintainability.",
                                estimated_effort_hours=1.0,
                                complexity_before=func_length,
                            )
                        )
        except SyntaxError as e:
            logger.debug("Could not parse %s for AST analysis (syntax error): %s", rel_path, e)

        # Check for TODO/FIXME comments
        for i, line in enumerate(lines, 1):
            if "TODO" in line or "FIXME" in line:
                match = re.search(r"(TODO|FIXME):?\s*(.+)", line)
                if match:
                    issues.append(
                        CodeIssue(
                            issue_type="technical_debt",
                            category="todo_comment",
                            severity=IncidentSeverity.LOW,
                            priority=3,
                            file_path=rel_path,
                            line_start=i,
                            title=f"Unresolved {match.group(1)}",
                            description=match.group(2).strip(),
                            suggested_fix="Address the TODO/FIXME comment or create a ticket to track it.",
                            estimated_effort_hours=0.5,
                        )
                    )

        # Check for bare except clauses
        if "except:" in content and "except Exception" not in content:
            issues.append(
                CodeIssue(
                    issue_type="code_smell",
                    category="bare_except",
                    severity=IncidentSeverity.MEDIUM,
                    priority=5,
                    file_path=rel_path,
                    title="Bare except clause",
                    description="File contains bare 'except:' clauses which can catch unexpected exceptions.",
                    suggested_fix="Replace bare 'except:' with specific exception types like 'except Exception:' or more specific exceptions.",
                    estimated_effort_hours=0.5,
                )
            )

        # Check for hardcoded credentials (security)
        sensitive_patterns = [
            (r'password\s*=\s*["\'][^"\']+["\']', "hardcoded password"),
            (r'api_key\s*=\s*["\'][^"\']+["\']', "hardcoded API key"),
            (r'secret\s*=\s*["\'][^"\']+["\']', "hardcoded secret"),
        ]

        for pattern, issue_name in sensitive_patterns:
            if re.search(pattern, content, re.IGNORECASE):
                issues.append(
                    CodeIssue(
                        issue_type="security",
                        category="hardcoded_credentials",
                        severity=IncidentSeverity.CRITICAL,
                        priority=10,
                        file_path=rel_path,
                        title=f"Potential {issue_name}",
                        description=f"File may contain {issue_name}. This is a security risk.",
                        suggested_fix="Move sensitive values to environment variables or a secure secrets manager.",
                        estimated_effort_hours=0.5,
                    )
                )

        return issues

    # =========================================================================
    # FEATURE RECOMMENDER
    # =========================================================================

    def recommend_features(self) -> list[FeatureRecommendation]:
        """
        Generate feature recommendations using AI analysis.
        """
        recommendations = []

        # Get existing unimplemented recommendations count
        existing_count = (
            self.db.query(FeatureRecommendation)
            .filter(FeatureRecommendation.status == "proposed")
            .count()
        )

        if existing_count >= 20:
            logger.info("Already have 20+ pending feature recommendations, skipping generation")
            return []

        # Use Claude to generate recommendations if available
        if self.claude_client:
            recommendations = self._generate_ai_feature_recommendations()
        else:
            logger.info("Claude not available, using rule-based feature recommendations")
            recommendations = self._generate_rule_based_features()

        return recommendations

    def _generate_rule_based_features(self) -> list[FeatureRecommendation]:
        """Generate feature recommendations based on system analysis."""
        recommendations = []

        # Check for common missing features based on codebase analysis
        feature_ideas = [
            {
                "title": "Real-time Portfolio Alerts",
                "description": "Push notifications when portfolio value changes significantly or reaches targets",
                "category": "notification",
                "priority_score": 8.0,
                "estimated_effort_days": 5,
                "business_case": "Keeps users engaged and helps them make timely decisions",
            },
            {
                "title": "Strategy Performance Comparison",
                "description": "Visual comparison tool to compare performance of different investment strategies",
                "category": "analysis",
                "priority_score": 7.5,
                "estimated_effort_days": 3,
                "business_case": "Helps users choose the best strategy for their goals",
            },
            {
                "title": "Export Reports to PDF",
                "description": "Allow users to export analysis reports and portfolio summaries as PDF documents",
                "category": "reporting",
                "priority_score": 6.0,
                "estimated_effort_days": 2,
                "business_case": "Professional users need shareable reports",
            },
        ]

        for idea in feature_ideas:
            # Check if already exists
            exists = (
                self.db.query(FeatureRecommendation)
                .filter(FeatureRecommendation.title == idea["title"])
                .first()
            )

            if not exists:
                rec = FeatureRecommendation(
                    title=idea["title"],
                    description=idea["description"],
                    category=idea["category"],
                    priority_score=idea["priority_score"],
                    estimated_effort_days=idea["estimated_effort_days"],
                    business_case=idea["business_case"],
                    recommended_by="rule_based_analyzer",
                )
                self.db.add(rec)
                recommendations.append(rec)

        if recommendations:
            self.db.commit()

        return recommendations

    def _generate_ai_feature_recommendations(self) -> list[FeatureRecommendation]:
        """Use Claude to generate feature recommendations."""
        if not self.claude_client:
            return []

        # Prepare context about the app
        context = self._get_app_context()

        prompt = f"""You are analyzing a robo-advisor investment application. Based on the following context about the app, suggest 3 new features that would improve user experience and business value.

App Context:
{json.dumps(context, indent=2)}

For each feature, provide:
1. title: Short descriptive title
2. description: Detailed description of the feature
3. business_case: Why this feature would be valuable
4. category: One of [trading, analysis, reporting, notification, ui, admin]
5. priority_score: 1-10 (10 being highest priority)
6. estimated_effort_days: Development estimate in days
7. user_story: "As a [user type], I want to [action] so that [benefit]"

Respond with a JSON array of feature objects."""

        try:
            response = self.claude_client.messages.create(
                model=config.CLAUDE_MODEL,
                max_tokens=2000,
                messages=[{"role": "user", "content": prompt}],
            )

            # Parse response
            content = response.content[0].text

            # Extract JSON from response
            json_match = re.search(r"\[[\s\S]*\]", content)
            if json_match:
                features = json.loads(json_match.group())

                recommendations = []
                for f in features:
                    rec = FeatureRecommendation(
                        title=f.get("title", "Untitled Feature"),
                        description=f.get("description", ""),
                        business_case=f.get("business_case"),
                        user_story=f.get("user_story"),
                        category=f.get("category", "general"),
                        priority_score=float(f.get("priority_score", 5)),
                        estimated_effort_days=float(f.get("estimated_effort_days", 5)),
                        recommended_by="claude_ai",
                    )
                    self.db.add(rec)
                    recommendations.append(rec)

                if recommendations:
                    self.db.commit()

                return recommendations

        except Exception as e:
            logger.error(f"Error generating AI feature recommendations: {e}")

        return []

    def _get_app_context(self) -> dict:
        """Get context about the app for AI analysis."""
        return {
            "app_type": "Robo-advisor investment platform",
            "features": [
                "AI-powered stock analysis",
                "Portfolio management",
                "Multiple investment strategies",
                "Paper trading",
                "Live trading via SnapTrade",
                "News sentiment analysis",
                "Technical indicators",
                "Subscription billing",
            ],
            "user_types": ["beginner investor", "professional trader", "admin"],
            "tech_stack": ["Python", "FastAPI", "Next.js", "PostgreSQL", "Claude AI"],
            "current_focus": "Improving user engagement and analysis accuracy",
        }

    # =========================================================================
    # MODEL OPTIMIZER
    # =========================================================================

    def suggest_model_optimizations(self) -> list[ModelOptimization]:
        """Suggest optimizations for ML models."""
        optimizations = []

        # Check for model drift
        has_drift, drift_score, explanation = self.detect_model_drift()

        if has_drift:
            opt = ModelOptimization(
                model_name="price_predictor",
                optimization_type="retraining",
                current_config={"last_trained": "unknown"},
                current_metrics={"drift_score": drift_score},
                recommended_config={"action": "retrain_with_recent_data"},
                expected_improvement=10.0,
                rationale=f"Model drift detected: {explanation}. Recommend retraining with more recent market data.",
                recommended_by="drift_detector",
            )
            self.db.add(opt)
            optimizations.append(opt)

        if optimizations:
            self.db.commit()

        return optimizations

    # =========================================================================
    # REPORT GENERATION
    # =========================================================================

    def _calculate_health_scores(
        self, incidents: list[OperationIncident], code_issues: list[CodeIssue], metrics: list[dict]
    ) -> HealthScores:
        """Calculate overall system health scores."""

        # Operational health (based on incidents)
        operational = 100.0
        for incident in incidents:
            if incident.severity == IncidentSeverity.CRITICAL:
                operational -= 25
            elif incident.severity == IncidentSeverity.HIGH:
                operational -= 15
            elif incident.severity == IncidentSeverity.MEDIUM:
                operational -= 5
            elif incident.severity == IncidentSeverity.LOW:
                operational -= 2
        operational = max(0, operational)

        # Code health (based on issues)
        code = 100.0
        for issue in code_issues:
            if issue.severity == IncidentSeverity.CRITICAL:
                code -= 15
            elif issue.severity == IncidentSeverity.HIGH:
                code -= 8
            elif issue.severity == IncidentSeverity.MEDIUM:
                code -= 3
            elif issue.severity == IncidentSeverity.LOW:
                code -= 1
        code = max(0, code)

        # Model health (based on metrics)
        model = 75.0  # Default if no metrics
        if metrics:
            accuracies = [m.get("model_accuracy") for m in metrics if m.get("model_accuracy")]
            if accuracies:
                model = sum(accuracies) / len(accuracies) * 100

        # Overall score (weighted average)
        overall = operational * 0.4 + model * 0.35 + code * 0.25

        return HealthScores(
            overall=round(overall, 1),
            operational=round(operational, 1),
            model=round(model, 1),
            code=round(code, 1),
        )

    def _generate_report(
        self,
        context: AnalysisContext,
        health: HealthScores,
        features: list[FeatureRecommendation],
        optimizations: list[ModelOptimization],
    ) -> AIAnalysisReport:
        """Generate comprehensive analysis report."""

        # Generate executive summary with Claude if available
        if self.claude_client:
            summary = self._generate_ai_summary(context, health)
        else:
            summary = self._generate_basic_summary(context, health)

        # Compile critical findings
        critical_findings = []
        for incident in context.incidents:
            if incident.get("severity") in ["critical", "high"]:
                critical_findings.append(incident.get("title", "Unknown incident"))

        for issue in context.code_issues:
            if issue.get("severity") in ["critical", "high"]:
                critical_findings.append(f"Code: {issue.get('title', 'Unknown issue')}")

        # Compile top recommendations
        top_recommendations = []
        for f in sorted(features, key=lambda x: x.priority_score, reverse=True)[:5]:
            top_recommendations.append(
                {
                    "type": "feature",
                    "title": f.title,
                    "priority": f.priority_score,
                    "effort": f.estimated_effort_days,
                }
            )

        for o in optimizations[:3]:
            top_recommendations.append(
                {
                    "type": "optimization",
                    "title": f"{o.model_name}: {o.optimization_type}",
                    "expected_improvement": o.expected_improvement,
                }
            )

        # Create report
        report = AIAnalysisReport(
            report_date=utc_now(),
            period=context.time_period,
            period_start=context.start_date,
            period_end=context.end_date,
            overall_health_score=health.overall,
            operational_health=health.operational,
            model_health=health.model,
            code_health=health.code,
            executive_summary=summary,
            critical_findings=critical_findings[:10],
            key_insights=self._extract_key_insights(context),
            incidents_detected=len(context.incidents),
            critical_incidents=len(
                [i for i in context.incidents if i.get("severity") == "critical"]
            ),
            code_issues_found=len(context.code_issues),
            features_recommended=len(features),
            optimizations_suggested=len(optimizations),
            top_recommendations=top_recommendations,
        )

        self.db.add(report)
        self.db.commit()

        return report

    def _generate_ai_summary(self, context: AnalysisContext, health: HealthScores) -> str:
        """Generate executive summary using Claude."""
        if not self.claude_client:
            return self._generate_basic_summary(context, health)

        prompt = f"""Generate a brief executive summary (3-4 sentences) for a system health report.

Health Scores:
- Overall: {health.overall}/100
- Operational: {health.operational}/100
- Model Performance: {health.model}/100
- Code Quality: {health.code}/100

Period: {context.time_period} ({context.start_date.date()} to {context.end_date.date()})
Incidents Found: {len(context.incidents)}
Code Issues: {len(context.code_issues)}

Focus on the most important findings and actionable recommendations."""

        try:
            response = self.claude_client.messages.create(
                model=config.CLAUDE_MODEL,
                max_tokens=500,
                messages=[{"role": "user", "content": prompt}],
            )
            return response.content[0].text
        except Exception as e:
            logger.error(f"Error generating AI summary: {e}")
            return self._generate_basic_summary(context, health)

    def _generate_basic_summary(self, context: AnalysisContext, health: HealthScores) -> str:
        """Generate basic summary without AI."""
        status = (
            "healthy"
            if health.overall >= 80
            else "needs attention"
            if health.overall >= 60
            else "requires immediate action"
        )

        return f"""System health is {status} with an overall score of {health.overall}/100.
        Operational health: {health.operational}/100, Model performance: {health.model}/100, Code quality: {health.code}/100.
        Found {len(context.incidents)} operational incidents and {len(context.code_issues)} code quality issues during the {context.time_period} analysis period."""

    def _extract_key_insights(self, context: AnalysisContext) -> list[str]:
        """Extract key insights from analysis context."""
        insights = []

        if context.incidents:
            critical_count = len([i for i in context.incidents if i.get("severity") == "critical"])
            if critical_count > 0:
                insights.append(
                    f"🔴 {critical_count} critical incidents require immediate attention"
                )

        if context.code_issues:
            security_issues = len(
                [i for i in context.code_issues if i.get("issue_type") == "security"]
            )
            if security_issues > 0:
                insights.append(f"🔒 {security_issues} security-related code issues detected")

        if not insights:
            insights.append("✅ No critical issues detected during this period")

        return insights

    def _get_trading_summary(self, start_date: datetime, end_date: datetime) -> dict:
        """Get trading performance summary."""
        # This would query actual trading data in production
        return {
            "period_start": start_date.isoformat(),
            "period_end": end_date.isoformat(),
            "trades_executed": 0,
            "total_pnl": 0.0,
        }

    # =========================================================================
    # PUBLIC API
    # =========================================================================

    def get_latest_report(self) -> AIAnalysisReport | None:
        """Get the most recent analysis report."""
        return self.db.query(AIAnalysisReport).order_by(desc(AIAnalysisReport.report_date)).first()

    def get_open_incidents(self, severity: IncidentSeverity = None) -> list[OperationIncident]:
        """Get unresolved incidents."""
        query = self.db.query(OperationIncident).filter(OperationIncident.is_resolved.is_(False))

        if severity:
            query = query.filter(OperationIncident.severity == severity)

        return query.order_by(desc(OperationIncident.detected_at)).all()

    def get_pending_features(self) -> list[FeatureRecommendation]:
        """Get unimplemented feature recommendations."""
        return (
            self.db.query(FeatureRecommendation)
            .filter(FeatureRecommendation.status == "proposed")
            .order_by(desc(FeatureRecommendation.priority_score))
            .all()
        )

    def get_pending_optimizations(self) -> list[ModelOptimization]:
        """Get unapplied model optimizations."""
        return (
            self.db.query(ModelOptimization)
            .filter(ModelOptimization.status == "proposed")
            .order_by(desc(ModelOptimization.expected_improvement))
            .all()
        )

    def resolve_incident(self, incident_id: int, resolution: str, resolved_by: str = None) -> bool:
        """Mark an incident as resolved."""
        incident = self.db.query(OperationIncident).get(incident_id)
        if incident:
            incident.is_resolved = True
            incident.resolution = resolution
            incident.resolved_at = utc_now()
            incident.resolved_by = resolved_by
            self.db.commit()
            return True
        return False

    def update_feature_status(self, rec_id: int, status: str, notes: str = None) -> bool:
        """Update feature recommendation status."""
        rec = self.db.query(FeatureRecommendation).get(rec_id)
        if rec:
            rec.status = status
            if notes:
                rec.implementation_notes = notes
            if status == "implemented":
                rec.implemented_at = utc_now()
            self.db.commit()
            return True
        return False

    def apply_optimization(self, opt_id: int, applied_by: str = None) -> bool:
        """Mark optimization as applied."""
        opt = self.db.query(ModelOptimization).get(opt_id)
        if opt:
            opt.status = "applied"
            opt.applied_at = utc_now()
            opt.applied_by = applied_by
            self.db.commit()
            return True
        return False
