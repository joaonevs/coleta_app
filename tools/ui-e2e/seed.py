"""Dados de teste para o roteiro de navegador (smoke.mjs). Rode DEPOIS de coletar ao menos 2 documentos
(ex.: cadastre o feed https://pypi.org/rss/updates.xml pela interface). Uso, dentro de backend/:
    DATABASE_URL=sqlite:////tmp/ui.db API_KEY=chave-de-teste python ../tools/ui-e2e/seed.py
"""
import datetime as dt
import httpx
from app.core.config import get_settings
from app.db.base import utcnow
from app.db.session import make_engine, make_session_factory
from app.models import SeriesValue, StatSeries, Theme

S = make_session_factory(make_engine(get_settings().database_url))
with S() as db:
    for code, parent, name in [(7, None, "Preços"), (70, 7, "Inflação"), (8, None, "Câmbio"), (91, 18, "Deputado Estadual")]:
        db.merge(Theme(code=code, parent_code=parent, name=name, synced_at=utcnow()))
    db.merge(StatSeries(code="PRECOS12_IPCA12", provider="ipeadata", name="IPCA - geral - índice (dez. 1993 = 100)",
                        comment="Índice nacional de preços ao consumidor amplo.", unit="(P/ índice)", multiplier="-",
                        source_acronym="IBGE", source_name="Instituto Brasileiro de Geografia e Estatística",
                        periodicity="Mensal", base_name="Macroeconômico", status="A", theme_code=70, synced_at=utcnow(),
                        values_count=72, provider_updated_at=utcnow(), values_synced_at=utcnow()))
    db.merge(StatSeries(code="CAMBIO_USD", provider="ipeadata", name="Taxa de câmbio comercial - R$/US$ - venda", unit="R$",
                        periodicity="Diária", source_acronym="BCB", theme_code=8, synced_at=utcnow(), values_count=0))
    db.flush()
    v = 6500.0
    for i in range(72):
        v *= 1.0 + 0.004 + 0.003 * ((i * 7) % 5 - 2) / 5
        y, m = divmod(9 + i, 12)
        db.merge(SeriesValue(id=i + 1, series_code="PRECOS12_IPCA12", ref_date=dt.date(2020 + y, m + 1, 1), value=round(v, 2)))
    db.commit()
H = {"X-API-Key": "chave-de-teste"}
B = "http://localhost:8801/api/v1"
c = httpx.Client(headers=H, timeout=30)
for n, t in [("Software e pacotes", ["python", "markdown"]), ("Licitações públicas", ["licitação", "pregão"])]:
    c.post(f"{B}/searches", json={"name": n, "terms": t})
cl = c.post(f"{B}/claims", json={"document_id": 1, "text": "O índice de preços IPCA fechou setembro de 2026 em 7.695,82 pontos."}).json()
c.post(f"{B}/claims/{cl['id']}/evidence/from-series", json={"series_code": "PRECOS12_IPCA12", "period": "2026-09", "claimed_value": 7695.82})
c.post(f"{B}/claims/{cl['id']}/verify")
cl2 = c.post(f"{B}/claims", json={"document_id": 2, "text": "O governo anunciou investimento de R$ 500 milhões em obras em 2026.", "high_impact": True}).json()
c.post(f"{B}/claims/{cl2['id']}/evidence", json={"url": "https://exemplo.gov.br/edital", "excerpt": "Edital: valor estimado de R$ 500 milhões em obras, publicado em 2026.", "relation": "apoio", "is_primary": True, "origin": "Ministério"})
c.post(f"{B}/claims/{cl2['id']}/verify")
print("semeado.")
