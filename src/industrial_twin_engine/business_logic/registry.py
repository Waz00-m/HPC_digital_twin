"""ModelRegistry: ordered, pillar-aware registry and runner for pluggable Digital Twin models."""

from __future__ import annotations

from typing import Any

from industrial_twin_engine.business_logic.base import (
    ModelContext,
    ModelOutput,
    ModelPillar,
    ModelStage,
    TwinModel,
)


class ModelRegistry:
    """Ordered registry of pluggable Digital Twin business-logic models organized by Pillar."""

    def __init__(self) -> None:
        self._models: dict[str, TwinModel] = {}

    def register(self, model: TwinModel) -> None:
        if model.model_id in self._models:
            raise ValueError(f"Duplicate model_id registered: {model.model_id!r}")
        self._models[model.model_id] = model

    def get(self, model_id: str) -> TwinModel:
        if model_id not in self._models:
            raise KeyError(f"Unknown business-logic model_id: {model_id!r}")
        return self._models[model_id]

    def list_models(
        self,
        *,
        stage: ModelStage | None = None,
        pillar: ModelPillar | None = None,
    ) -> list[dict[str, Any]]:
        models = sorted(self._models.values(), key=lambda m: (m.order, m.model_id))
        if stage is not None:
            models = [m for m in models if m.stage in (stage, ModelStage.BOTH)]
        if pillar is not None:
            models = [m for m in models if m.pillar == pillar]
        return [
            {
                "model_id": m.model_id,
                "model_name": m.model_name,
                "pillar": m.pillar.value,
                "stage": m.stage.value,
                "order": m.order,
                "description": m.description,
            }
            for m in models
        ]

    def list_by_pillar(self) -> dict[str, list[dict[str, Any]]]:
        grouped: dict[str, list[dict[str, Any]]] = {p.value: [] for p in ModelPillar}
        for info in self.list_models():
            grouped[info["pillar"]].append(info)
        return grouped

    def run_pipeline(
        self,
        context: ModelContext,
        *,
        stage: ModelStage = ModelStage.PROVISIONING,
        selected_model_ids: list[str] | None = None,
        selected_pillars: list[ModelPillar] | None = None,
    ) -> dict[str, Any]:
        """Execute matching registered models in deterministic order and return per-pillar summaries."""
        models = sorted(self._models.values(), key=lambda m: (m.order, m.model_id))
        if selected_model_ids is not None:
            wanted = set(selected_model_ids)
            models = [m for m in models if m.model_id in wanted]
        else:
            models = [m for m in models if m.stage in (stage, ModelStage.BOTH)]
            if selected_pillars is not None:
                pillar_set = set(selected_pillars)
                models = [m for m in models if m.pillar in pillar_set]

        outputs: list[ModelOutput] = []
        pillar_counts: dict[str, int] = {p.value: 0 for p in ModelPillar}
        for model in models:
            result = model.execute(context)
            outputs.append(result)
            pillar_counts[model.pillar.value] = pillar_counts.get(model.pillar.value, 0) + 1

        return {
            "industry": context.industry,
            "namespace": context.namespace,
            "stage": stage.value,
            "executed_count": len(outputs),
            "pillar_counts": pillar_counts,
            "results": [o.to_dict() for o in outputs],
        }
