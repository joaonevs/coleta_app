"""Verificações determinísticas de valores e datas. Divergência NÃO implica falsidade:
só sinaliza que é preciso conferir período, escopo, unidade ou versão do documento."""
import re
from datetime import date

_MULT = {"mil": 1e3, "milhao": 1e6, "milhoes": 1e6, "bilhao": 1e9, "bilhoes": 1e9,
         "trilhao": 1e12, "trilhoes": 1e12}
_MONEY = re.compile(r"R\$\s?(\d{1,3}(?:\.\d{3})*(?:,\d+)?|\d+(?:,\d+)?)(?:\s*(milh(?:ão|ões|ao|oes)|bilh(?:ão|ões|ao|oes)|trilh(?:ão|ões|ao|oes)|mil(?!h)))?", re.I)
_DATE_NUM = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
_MONTHS = {m: i + 1 for i, m in enumerate(["janeiro", "fevereiro", "março", "abril", "maio", "junho",
           "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"])}
_DATE_EXT = re.compile(r"\b(\d{1,2})\s+de\s+(" + "|".join(_MONTHS) + r")\s+de\s+(\d{4})\b", re.I)


def _fold_mult(s: str) -> str:
    return s.lower().replace("ã", "a").replace("õ", "o")


def extract_money(text: str) -> list[float]:
    vals = []
    for m in _MONEY.finditer(text):
        num = float(m.group(1).replace(".", "").replace(",", "."))
        if m.group(2):
            num *= _MULT.get(_fold_mult(m.group(2)), 1)
        vals.append(num)
    return vals


def extract_dates(text: str) -> list[date]:
    out = []
    for d, mo, y in _DATE_NUM.findall(text):
        try:
            out.append(date(int(y), int(mo), int(d)))
        except ValueError:
            pass
    for d, mo, y in _DATE_EXT.findall(text):
        try:
            out.append(date(int(y), _MONTHS[mo.lower()], int(d)))
        except ValueError:
            pass
    return out


def compare(claim_text: str, evidence_text: str, rel_tol: float = 0.005) -> list[str]:
    """Retorna notas de divergência (lista vazia = nada a sinalizar)."""
    notes = []
    cm, em = extract_money(claim_text), extract_money(evidence_text)
    if cm and em and not any(abs(c - e) <= rel_tol * max(c, e) for c in cm for e in em):
        notes.append(f"Valores monetários divergentes: afirmação {cm} x evidência {em}. "
                     "Conferir período, escopo e unidade antes de concluir.")
    cd, ed = extract_dates(claim_text), extract_dates(evidence_text)
    if cd and ed and not set(cd) & set(ed):
        notes.append("Datas divergentes: afirmação "
                     f"{[d.isoformat() for d in cd]} x evidência {[d.isoformat() for d in ed]}. "
                     "Conferir se se referem ao mesmo ato (publicação, assinatura, vigência).")
    return notes
