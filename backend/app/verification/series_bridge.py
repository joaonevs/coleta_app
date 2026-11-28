"""Ponte série estatística -> evidência.

A pessoa (ou a chamada à API) escolhe a série e o período; o sistema lê o valor JÁ SINCRONIZADO,
compara com o número citado e registra uma evidência rastreável. Regras:
- nada é escolhido automaticamente (série, período, relação final dependem de quem chama);
- divergência de valor NUNCA vira falsidade: vira evidência 'contradicao' que, pelas regras de
  `assess`, segue para revisão humana (ou fica inconclusiva se a fonte não for primária);
- o valor é comparado também após aplicar o multiplicador da série (mil, milhões...), para não
  tratar diferença de escala como divergência.
"""
import re
from dataclasses import dataclass, field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.collectors.normalize import fold
from app.models import Claim, Evidence, SeriesValue, StatSeries
from app.providers import citation_url, provider_label
from app.verification import numbers
from app.verification import service as vsvc

_SCALE = {"mil": 1e3, "milhao": 1e6, "milhoes": 1e6, "bilhao": 1e9, "bilhoes": 1e9,
          "trilhao": 1e12, "trilhoes": 1e12}


class BridgeError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


@dataclass
class Comparison:
    claimed: float | None
    stored: float | None
    stored_scaled: float | None
    scale: float
    matched: bool | None  # None = sem valor citado para comparar
    matched_after_scale: bool
    relative_diff: float | None
    tolerance_pct: float
    warnings: list[str] = field(default_factory=list)


def scale_of(multiplier: str | None) -> float:
    return _SCALE.get(fold(multiplier or "").strip(), 1.0)


def compare_values(claimed: float | None, stored: float, multiplier: str | None, tol_pct: float) -> Comparison:
    scale = scale_of(multiplier)
    scaled = stored * scale
    if claimed is None:
        return Comparison(None, stored, scaled, scale, None, False, None, tol_pct)

    def close(a: float, b: float) -> bool:
        return abs(a - b) <= max(tol_pct / 100 * max(abs(a), abs(b)), 1e-9)

    raw_ok, scaled_ok = close(claimed, stored), scale != 1.0 and close(claimed, scaled)
    ref = max(abs(claimed), abs(stored), 1e-12)
    cmp = Comparison(claimed, stored, scaled, scale, raw_ok or scaled_ok, scaled_ok and not raw_ok,
                     round(abs(claimed - stored) / ref, 6), tol_pct)
    if scaled_ok and not raw_ok:
        cmp.warnings.append(f"O valor citado só confere após aplicar o multiplicador da série "
                            f"('{multiplier}', x{scale:g}). Confirme a unidade.")
    if not cmp.matched:
        cmp.warnings.append("Valores divergentes. Antes de concluir, confirme: é a mesma série/medida, o mesmo "
                            "período, a mesma unidade/escala e a mesma versão do dado (séries são revisadas).")
    return cmp


def resolve_point(session: Session, series: StatSeries, period: str, level: str | None,
                  code: str | None) -> SeriesValue:
    if not re.fullmatch(r"\d{4}(-\d{2}(-\d{2})?)?", period):
        raise BridgeError(422, "Período inválido. Use AAAA, AAAA-MM ou AAAA-MM-DD.")
    try:
        start, end = numbers.period_bounds(period)
    except ValueError:
        raise BridgeError(422, f"Período inexistente: {period}")
    stmt = select(SeriesValue).where(SeriesValue.series_code == series.code,
                                     SeriesValue.ref_date >= start, SeriesValue.ref_date <= end)
    if level is not None:
        stmt = stmt.where(SeriesValue.territory_level == level)
    if code is not None:
        stmt = stmt.where(SeriesValue.territory_code == code)
    rows = list(session.scalars(stmt.order_by(SeriesValue.ref_date)))
    if not rows:
        raise BridgeError(404, f"A série {series.code} não tem ponto sincronizado em {period}.")
    if len({(r.territory_level, r.territory_code) for r in rows}) > 1 and level is None and code is None:
        raise BridgeError(422, "A série tem vários territórios; informe territory_level/territory_code.")
    if len({r.ref_date for r in rows}) > 1:
        sample = ", ".join(r.ref_date.isoformat() for r in rows[:3])
        raise BridgeError(422, f"Período ambíguo: a série tem {len({r.ref_date for r in rows})} pontos em "
                               f"{period} (ex.: {sample}). Informe a data completa (AAAA-MM-DD).")
    return rows[0]


def build_excerpt(series: StatSeries, point: SeriesValue) -> str:
    parts = [f"{provider_label(series.provider)} — série {series.code} «{series.name or 'sem nome'}»: "
             f"{point.ref_date.isoformat()} = {point.value:g}"]
    if series.unit:
        parts[0] += f" {series.unit}"
    extra = []
    if series.multiplier and fold(series.multiplier) not in ("", "-"):
        extra.append(f"multiplicador: {series.multiplier}")
    if point.territory_level or point.territory_code:
        extra.append(f"território: {point.territory_level} {point.territory_code}".strip())
    if series.source_acronym or series.source_name:
        extra.append(f"fonte original: {series.source_acronym or series.source_name}")
    if series.provider_updated_at:
        extra.append(f"série atualizada em {series.provider_updated_at:%Y-%m-%d}")
    return parts[0] + (" (" + "; ".join(extra) + ")" if extra else "")


def evidence_from_series(session: Session, claim: Claim, *, series_code: str, period: str,
                         claimed_value: float | None = None, tolerance_pct: float = 0.5,
                         relation: str = "auto", is_primary: bool = False,
                         territory_level: str | None = None, territory_code: str | None = None
                         ) -> tuple[Evidence, Comparison, list[str]]:
    series = session.get(StatSeries, series_code)
    if series is None:
        raise BridgeError(404, "Série não encontrada no catálogo local.")
    if not (series.values_count or 0):
        raise BridgeError(409, "Os valores desta série ainda não foram sincronizados. Sincronize-os antes.")
    url = citation_url(series)
    if not url:
        raise BridgeError(422, f"O provedor '{series.provider}' não tem URL de citação registrada "
                               "(ver app/providers.py); sem ela a evidência não seria verificável.")
    point = resolve_point(session, series, period, territory_level, territory_code)
    if point.value is None:
        raise BridgeError(422, f"A série não informa valor em {point.ref_date.isoformat()} (ponto sem dado).")
    cmp = compare_values(claimed_value, point.value, series.multiplier, tolerance_pct)
    if relation == "auto":
        relation = "contexto" if cmp.matched is None else ("apoio" if cmp.matched else "contradicao")
    warnings = list(cmp.warnings)
    if not is_primary:
        warnings.append("Registrada como NÃO primária: séries de um agregador não são o documento original. "
                        "Use is_primary=true apenas se o provedor for o órgão que produz o dado.")
    origin = series.source_acronym or series.source_name or provider_label(series.provider)
    ev = vsvc.add_evidence(session, claim, url=url, excerpt=build_excerpt(series, point), relation=relation,
                           is_primary=is_primary, registered_by=f"serie:{series.provider}", origin=origin)
    return ev, cmp, warnings
