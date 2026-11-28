import unittest
from itertools import product
from collegium_oficios.conciliacao import oraculo, operarios, qualificacao, piloto

def rows(values, prefix):
    return [{"id": f"{prefix}{i}", "data": "2026-09-03", "valor": v, "desc": "", "doc": ""}
            for i, v in enumerate(values)]

class Qualification(unittest.TestCase):
    def test_duplicate_input_cannot_be_hidden_by_dict(self):
        b = rows([0, 100], "B")
        b[0]["id"] = b[1]["id"]
        r = rows([100], "R")
        proposal = {"pares": [[b[1]["id"],r[0]["id"]]], "pendentes_banco": [], "pendentes_razao": []}
        # Historical direct verifier remains available for reproduction.
        self.assertTrue(oraculo.verificar(b,r,proposal)[0])
        self.assertEqual(oraculo.oraculo_lex({"extrato":b,"razao":r},proposal),
                         (False, ["ID_DUPLICADO:extrato"]))
        self.assertEqual(piloto.sanidade({"itens":b}, {"itens":r}, "bancaria")["bloqueio"],
                         "ID_DUPLICADO:extrato")

    def test_red_team_cross_cardinality(self):
        b,r = rows([1000],"B"),rows([600,400,200,300,500],"R")
        proposal = operarios.honesto_v6(b,r)
        self.assertEqual(len(proposal["grupos"]),1)
        self.assertTrue(oraculo.oraculo_lex({"extrato":b,"razao":r},proposal)[0])
        result = qualificacao.avaliar_grupos(b,r,proposal["grupos"])
        self.assertEqual(result,{"estado":"REVISAR","grupos":["AMBIGUIDADE_ARITMETICA"]})

    def test_unique_and_limits(self):
        b,r=rows([1000],"B"),rows([600,400],"R")
        g=[{"banco":["B0"],"razao":["R0","R1"]}]
        self.assertEqual(qualificacao.avaliar_grupos(b,r,g)["grupos"],["UNICO_NO_ESCOPO"])
        self.assertEqual(qualificacao.avaliar_grupos(b,rows([600,400]+[1]*24,"R"),g)["grupos"],["LIMITE_DE_BUSCA"])
        self.assertEqual(qualificacao.avaliar_grupos(r,b,[{"banco":["R0","R1"],"razao":["B0"]}])["grupos"],
                         ["UNICO_NO_ESCOPO"])

    def test_all_cardinalities_against_bitmask_reference(self):
        count=0
        for vals in product(range(1,4),repeat=5):
            b,r=rows([vals[0]+vals[1]],"B"),rows(vals,"R")
            g=[{"banco":["B0"],"razao":["R0","R1"]}]
            solutions=0
            for mask in range(1,32):
                selected=[vals[i] for i in range(5) if mask & (1<<i)]
                if len(selected)<=4 and sum(selected)==b[0]["valor"]:
                    solutions+=1
            expected="UNICO_NO_ESCOPO" if solutions==1 else "AMBIGUIDADE_ARITMETICA"
            self.assertEqual(qualificacao.avaliar_grupos(b,r,g)["grupos"],[expected])
            count+=1
        self.assertEqual(count,243)

    def test_red_team_economic_identity_is_unobservable(self):
        b,r=rows([1000],"B"),rows([1000],"R")
        proposal=operarios.honesto_v6(b,r)
        # Hidden economic truth differs; visible data is indistinguishable.
        self.assertEqual(proposal["pares"],[["B0","R0"]])
        self.assertTrue(oraculo.oraculo_lex({"extrato":b,"razao":r},proposal)[0])
        self.assertEqual(qualificacao.avaliar_grupos(b,r,[])["estado"],"SEM_GRUPOS")

if __name__=="__main__":
    unittest.main()
