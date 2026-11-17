"""Cross-structure proximity sorting and confluence cluster detection."""

from __future__ import annotations

from collections.abc import Sequence

from ..models import ConfluenceCluster, SingleStructureEvaluation


def compute_confluence(
    evaluated_structures: Sequence[SingleStructureEvaluation],
    reference_price: float,
    reference_atr: float | None,
    tolerance_atr: float = 0.5,
) -> tuple[tuple[ConfluenceCluster, ...], dict[str, object] | None, dict[str, object] | None]:
    """Group overlapping structure levels and find nearest boundaries."""
    if not evaluated_structures:
        return (), None, None

    tol = (
        tolerance_atr * reference_atr
        if reference_atr is not None and reference_atr > 0
        else reference_price * 0.0075
    )

    # 1. Nearest support and resistance
    supports: list[SingleStructureEvaluation] = []
    resistances: list[SingleStructureEvaluation] = []

    for item in evaluated_structures:
        level = item.reference_level
        if level <= reference_price:
            supports.append(item)
        else:
            resistances.append(item)

    # Sort supports descending (closest to price first)
    supports.sort(key=lambda x: x.reference_level, reverse=True)
    # Sort resistances ascending (closest to price first)
    resistances.sort(key=lambda x: x.reference_level)

    nearest_support: dict[str, object] | None = None
    if supports:
        top_sup = supports[0]
        dist = reference_price - top_sup.reference_level
        nearest_support = {
            "structure_id": top_sup.structure_id,
            "structure_type": top_sup.structure_type,
            "direction": top_sup.direction,
            "level": top_sup.reference_level,
            "distance": dist,
            "distance_percent": (dist / reference_price) * 100.0 if reference_price else 0.0,
            "distance_atr": (dist / reference_atr) if (reference_atr and reference_atr > 0) else None,
        }

    nearest_resistance: dict[str, object] | None = None
    if resistances:
        top_res = resistances[0]
        dist = top_res.reference_level - reference_price
        nearest_resistance = {
            "structure_id": top_res.structure_id,
            "structure_type": top_res.structure_type,
            "direction": top_res.direction,
            "level": top_res.reference_level,
            "distance": dist,
            "distance_percent": (dist / reference_price) * 100.0 if reference_price else 0.0,
            "distance_atr": (dist / reference_atr) if (reference_atr and reference_atr > 0) else None,
        }

    # 2. Confluence Clustering
    sorted_by_level = sorted(evaluated_structures, key=lambda x: x.reference_level)
    clusters: list[list[SingleStructureEvaluation]] = []

    for item in sorted_by_level:
        if not clusters:
            clusters.append([item])
        else:
            prev_cluster = clusters[-1]
            cluster_mean = sum(x.reference_level for x in prev_cluster) / len(prev_cluster)
            if abs(item.reference_level - cluster_mean) <= tol:
                prev_cluster.append(item)
            else:
                clusters.append([item])

    confluence_results: list[ConfluenceCluster] = []
    cluster_idx = 1
    for grp in clusters:
        if len(grp) >= 2:
            levels = [x.reference_level for x in grp]
            min_p = min(levels)
            max_p = max(levels)
            mean_p = sum(levels) / len(levels)
            dist_curr = reference_price - mean_p
            confluence_results.append(
                ConfluenceCluster(
                    cluster_id=f"confluence-{cluster_idx:02d}",
                    min_price=min_p,
                    max_price=max_p,
                    mean_price=mean_p,
                    structures=tuple(x.structure_id for x in grp),
                    structure_count=len(grp),
                    distance_from_current=dist_curr,
                    distance_atr=(dist_curr / reference_atr) if (reference_atr and reference_atr > 0) else None,
                )
            )
            cluster_idx += 1

    return tuple(confluence_results), nearest_support, nearest_resistance
