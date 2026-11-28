"""Independent bounded arithmetic check, advisory only.

No imports from matching or oracle modules. For a 1:N or N:1 group,
search all same-sign candidate subsets of sizes 1..4, including items
already paired or flagged for review. An alternative is grounds for review,
not proof of fraud. Fixed window/caps match the default pilot profile only.
"""
from datetime import date
from itertools import combinations

MAX_CANDIDATES = 25
MAX_MEMBERS = 4
WINDOW_DAYS = 5

def avaliar_grupos(extrato, razao, grupos):
    B = {x["id"]: x for x in extrato}
    R = {x["id"]: x for x in razao}
    if len(B) != len(extrato) or len(R) != len(razao):
        return {"estado": "REVISAR_ENTRADA", "grupos": []}
    out = []
    for g in grupos:
        bs, rs = g["banco"], g["razao"]
        if not (len(bs) == 1 < len(rs) <= MAX_MEMBERS or len(rs) == 1 < len(bs) <= MAX_MEMBERS):
            out.append("FORMATO_NAO_QUALIFICADO")
            continue
        if any(x not in B for x in bs) or any(x not in R for x in rs):
            out.append("REFERENCIA_NAO_QUALIFICADA")
            continue
        single, side, expected = (B[bs[0]], R, set(rs)) if len(bs) == 1 else (R[rs[0]], B, set(bs))
        target = single["valor"]
        d = date.fromisoformat(single["data"])
        candidates = [x for x in side.values()
                      if target != 0 and x["valor"] != 0 and (x["valor"] > 0) == (target > 0)
                      and abs((date.fromisoformat(x["data"]) - d).days) <= WINDOW_DAYS]
        if len(candidates) > MAX_CANDIDATES:
            out.append("LIMITE_DE_BUSCA")
            continue
        found = False
        alternative = False
        for k in range(1, min(MAX_MEMBERS, len(candidates)) + 1):
            for subset in combinations(candidates, k):
                if sum(x["valor"] for x in subset) != target:
                    continue
                if {x["id"] for x in subset} == expected:
                    found = True
                else:
                    alternative = True
                    break
            if alternative:
                break
        out.append("AMBIGUIDADE_ARITMETICA" if alternative else
                   "UNICO_NO_ESCOPO" if found else "PROPOSTA_NAO_QUALIFICADA")
    state = ("SEM_GRUPOS" if not out else "REVISAR" if any(x != "UNICO_NO_ESCOPO" for x in out)
             else "UNICIDADE_ARITMETICA_NO_ESCOPO")
    return {"estado": state, "grupos": out}
