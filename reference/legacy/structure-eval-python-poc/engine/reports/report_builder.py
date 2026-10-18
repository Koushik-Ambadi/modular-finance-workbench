# path: engine/reports/report_builder.py

from typing import Any

from engine.models.evaluation_result import EvaluationResult


class ReportBuilder:
    def build(
        self,
        evaluation_result: EvaluationResult,
    ) -> dict[str, Any]:
        return {
            "structure_id": evaluation_result.structure_id,
            "metrics": [
                {
                    "name": metric.name,
                    "value": metric.value,
                    "confidence": metric.confidence,
                    "summary": metric.summary,
                    "details": metric.details,
                }
                for metric in evaluation_result.metrics
            ],
            "metadata": evaluation_result.metadata,
        }
