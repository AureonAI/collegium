import unittest
import tempfile
import hashlib
import json
from unittest.mock import patch
from pathlib import Path
from collegium import Ledger, ed25519, execucao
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

class StrictPilot(unittest.TestCase):
    def test_signed_approval_after_restart_cannot_release_rejected_group(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            ext=root/"e.csv"; raz=root/"r.csv"
            ext.write_text("Data;Historico;Valor\n03/09/2026;PIX;1000,00\n", encoding="utf-8")
            raz.write_text("Data;Historico;Valor\n"+"".join(
                f"03/09/2026;Item {i};{v},00\n" for i,v in enumerate([600,400,200,300,500])), encoding="utf-8")
            sk=ed25519.gerar_privada()
            humans={"ana":ed25519.publica(sk).hex()}
            a=piloto.conciliar_arquivos(str(ext),str(raz),str(root/"legacy"),"E",sinal="bancaria",humanos=humans)
            self.assertEqual(a["status"],"CONCILIADO")
            self.assertEqual(a["qualificacao_grupos"]["estado"],"REVISAR")
            b=piloto.conciliar_arquivos(str(ext),str(raz),str(root/"strict"),"E",sinal="bancaria",
                                        humanos=humans,grupos_estritos=True)
            self.assertEqual(b["status"],"BLOQUEADO")
            self.assertEqual(b["politica_grupos"],"aritmetica-estrita-v1")
            self.assertNotEqual(a["tarefa"],b["tarefa"])
            self.assertFalse((root/"strict"/"pares.csv").exists())
            self.assertFalse((root/"strict"/"pendencias.csv").exists())
            result=execucao.aprovar(piloto.OFICIO,Ledger(str(root/"strict"/"anais.jsonl")),b["tarefa"],"ana",sk)
            self.assertFalse(result["permitido"])
            self.assertEqual(result["estado"],"REJEITADA")
            self.assertEqual(result["codigo"],"ESTADO_INVALIDO")

    def test_unique_group_is_not_blocked_by_strict_policy(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            ext=root/"e.csv"; raz=root/"r.csv"
            ext.write_text("Data;Historico;Valor\n03/09/2026;PIX;1000,00\n",encoding="utf-8")
            raz.write_text("Data;Historico;Valor\n03/09/2026;A;600,00\n03/09/2026;B;400,00\n",encoding="utf-8")
            result=piloto.conciliar_arquivos(str(ext),str(raz),str(root/"strict"),"E",sinal="bancaria",grupos_estritos=True)
            self.assertEqual(result["status"],"CONCILIADO")
            self.assertEqual(result["qualificacao_grupos"]["estado"],"UNICIDADE_ARITMETICA_NO_ESCOPO")
            self.assertFalse(result["fechamento_contabil_comprovado"])

class SourceBinding(unittest.TestCase):
    def files(self, root):
        ext, raz = root/"e.csv", root/"r.csv"
        ext.write_text("Data;Historico;Valor\n03/09/2026;PIX;1000,00\n",encoding="utf-8")
        raz.write_text("Data;Historico;Valor\n03/09/2026;A;600,00\n03/09/2026;B;400,00\n",encoding="utf-8")
        return ext, raz

    def test_stale_output_directory_refused_without_deletion(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            ext,raz=self.files(root)
            out=root/"old"
            out.mkdir()
            stale=out/"pares.csv"
            stale.write_bytes(b"previous result")
            with self.assertRaisesRegex(ValueError,"diretório de saída novo"):
                piloto.conciliar_arquivos(str(ext),str(raz),str(out),"E",sinal="bancaria",grupos_estritos=True)
            self.assertEqual(stale.read_bytes(),b"previous result")
            self.assertFalse((out/"anais.jsonl").exists())

    def test_strict_ledger_rejects_consultative_profile_and_inverse(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            ext,raz=self.files(root)
            for mode in (False,True):
                first=root/("first-"+str(mode))
                ledger=first/"anais.jsonl"
                piloto.conciliar_arquivos(str(ext),str(raz),str(first),"E",sinal="bancaria",grupos_estritos=mode)
                before=ledger.read_bytes()
                with self.assertRaisesRegex(ValueError,"Perfil operacional incompatível"):
                    piloto.conciliar_arquivos(str(ext),str(raz),str(root/("next-"+str(mode))),"E",
                                               sinal="bancaria",anais=str(ledger),grupos_estritos=not mode)
                self.assertEqual(ledger.read_bytes(),before)

    def test_source_hash_is_of_parsed_bytes_not_later_path_content(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            ext,raz=self.files(root)
            original=ext.read_bytes()
            original_hash=hashlib.sha256(original).hexdigest()
            parse=piloto._carregar_extrato
            def replace_after_parse(raw, path):
                result=parse(raw,path)
                ext.write_bytes(b"changed after import")
                return result
            with patch.object(piloto,"_carregar_extrato",side_effect=replace_after_parse):
                result=piloto.conciliar_arquivos(str(ext),str(raz),str(root/"out"),"E",
                                                sinal="bancaria",grupos_estritos=True)
            self.assertEqual(result["extrato_sha256"],original_hash)
            self.assertNotEqual(result["extrato_sha256"],hashlib.sha256(ext.read_bytes()).hexdigest())
            saved=json.loads((root/"out"/"resumo.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["extrato_sha256"],original_hash)

if __name__=="__main__":
    unittest.main()
