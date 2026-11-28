from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app import schemas as sc
from app.api.deps import get_db
from app.core.security import require_api_key
from app.models import Claim
from app.verification import candidates as cand
from app.verification import series_bridge as bridge

router = APIRouter(prefix="/api/v1/claims", tags=["verificação: candidatos e pontes de evidência"])


def _claim(db: Session, cid: int) -> Claim:
    c = db.get(Claim, cid)
    if c is None:
        raise HTTPException(404, "Afirmação não encontrada.")
    return c


@router.get("/{cid}/series-candidates")
def series_candidates(cid: int, limit: int = Query(10, ge=1, le=50), db: Session = Depends(get_db)):
    """Séries do catálogo que podem tratar do assunto da afirmação (por sobreposição de palavras).
    É apenas uma SUGESTÃO: confirme a série, o período e a unidade antes de registrar evidência."""
    claim = _claim(db, cid)
    return {"claim_id": cid, "detected": cand.detected_in_claim(claim.text),
            "candidates": cand.series_candidates(db, claim, limit),
            "note": "Sugestões por texto; não equivalem a confirmação. Busca manual: GET /api/v1/series?q=..."}


@router.get("/{cid}/evidence-candidates")
def evidence_candidates(cid: int, limit: int = Query(10, ge=1, le=50), db: Session = Depends(get_db)):
    """Trechos de outros documentos coletados (de outros sites) que tratam do mesmo assunto.
    Cada item traz `suggested_evidence`; para registrar, envie-o a POST /claims/{id}/evidence
    informando a `relation` (apoio, contradicao ou contexto) após ler o trecho."""
    claim = _claim(db, cid)
    return {"claim_id": cid, "candidates": cand.evidence_candidates(db, claim, limit),
            "note": "Candidatos NÃO são evidência até serem registrados com uma relação escolhida por você."}


@router.post("/{cid}/evidence/from-series", status_code=201, dependencies=[Depends(require_api_key)])
def evidence_from_series(cid: int, body: sc.SeriesEvidenceIn, db: Session = Depends(get_db)):
    claim = _claim(db, cid)
    try:
        ev, cmp, warnings = bridge.evidence_from_series(
            db, claim, series_code=body.series_code, period=body.period, claimed_value=body.claimed_value,
            tolerance_pct=body.tolerance_pct, relation=body.relation, is_primary=body.is_primary,
            territory_level=body.territory_level, territory_code=body.territory_code)
    except bridge.BridgeError as e:
        raise HTTPException(e.status, e.message)
    return {"evidence": sc.EvidenceOut.model_validate(ev),
            "comparison": {k: v for k, v in vars(cmp).items() if k != "warnings"},
            "warnings": warnings,
            "next_step": f"POST /api/v1/claims/{cid}/verify para recalcular o status da afirmação."}
