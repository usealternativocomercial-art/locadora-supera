import datetime as dt
import tempfile
import unittest
from pathlib import Path
from db import Database, ErroValidacao, hoje, centavos, data_periodo
from relatorios import pdf_tabela

class SistemaTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.db=Database('sqlite:///'+str(Path(self.temp.name)/'teste.db'))
        self.db.iniciar()
        self.db.configurar_admin('TESTE','SenhaForte123!')
        self.autor='TESTE'
        self.cliente=self.db.salvar_cliente(self.autor,dict(nome='Cliente de teste',cpf='12345678901',telefone='16999999999'))
        self.moto=self.db.salvar_moto(self.autor,dict(placa='ABC1D23',marca='HONDA',modelo='CG 160',ano=2023,km=1000))
        self.d=hoje()-dt.timedelta(days=14)
    def tearDown(self): self.temp.cleanup()
    def locar(self):
        return self.db.criar_locacao(self.autor,self.cliente,self.moto,self.d,None,'SEMANAL',30000,5000,self.d,4,1000,'TESTE')
    def test_autenticacao(self):
        self.assertEqual(self.db.autenticar('teste','SenhaForte123!')['perfil'],'ADMINISTRADOR')
        self.assertIsNone(self.db.autenticar('teste','errada'))
        self.assertNotEqual(self.db.first('SELECT senha FROM usuarios')['senha'],'SenhaForte123!')
        op=self.db.salvar_usuario('TESTE','operador','Operador','OPERADOR','SenhaOperador1')
        self.assertEqual(self.db.usuario_atual(op)['perfil'],'OPERADOR')
        self.db.salvar_usuario('TESTE','operador','Operador','OPERADOR','SenhaOperador2',op)
        self.assertIsNone(self.db.autenticar('operador','SenhaOperador1'))
        self.assertIsNotNone(self.db.autenticar('operador','SenhaOperador2'))
        with self.assertRaises(ErroValidacao): self.db.salvar_usuario('TESTE','TESTE','Admin','OPERADOR',None,1)
    def test_bloqueio_login_persistente(self):
        for _ in range(5): self.assertIsNone(self.db.autenticar('TESTE','errada'))
        self.assertGreater(self.db.first('SELECT bloqueado_ate FROM usuarios')['bloqueado_ate'],0)
        self.assertIsNone(self.db.autenticar('TESTE','SenhaForte123!'))
        self.db.salvar_usuario('TESTE','TESTE','Admin','ADMINISTRADOR','NovaSenha123!',1)
        self.assertIsNotNone(self.db.autenticar('TESTE','NovaSenha123!'))
    def test_duplicidades(self):
        with self.assertRaises(ErroValidacao): self.db.salvar_cliente(self.autor,dict(nome='Repetido',cpf='123.456.789-01',telefone='1'))
        with self.assertRaises(ErroValidacao): self.db.salvar_moto(self.autor,dict(placa='ABC-1D23',marca='H',modelo='C',ano=2023,km=0))
        self.assertEqual(self.db.frota()[0]['situacao'],'DISPONÍVEL')
        self.locar()
        self.assertEqual(self.db.frota()[0]['situacao'],'ALUGADA')
        with self.assertRaises(ErroValidacao): self.locar()
    def test_locacao_pagamentos_prorrogacao_devolucao(self):
        l=self.locar(); p=self.db.parcelas()
        self.assertEqual(len(p),4)
        self.assertEqual([r['vencimento'] for r in p],[str(self.d+dt.timedelta(days=i*7)) for i in range(4)])
        self.assertEqual(p[0]['situacao'],'VENCIDA')
        pg=self.db.receber(self.autor,p[0]['id'],hoje(),10000,'PIX','')
        self.assertEqual(self.db.parcelas()[0]['saldo'],20000)
        with self.assertRaises(ErroValidacao): self.db.receber(self.autor,p[0]['id'],hoje(),20001,'PIX','')
        self.db.receber(self.autor,p[0]['id'],hoje(),20000,'PIX','')
        self.assertEqual(self.db.parcelas()[0]['situacao'],'PAGA')
        self.db.estornar(self.autor,pg)
        self.assertEqual(self.db.parcelas()[0]['saldo'],10000)
        self.db.estender(self.autor,l,2)
        self.assertEqual(len(self.db.parcelas()),6)
        self.assertEqual(self.db.parcelas()[-1]['vencimento'],str(self.d+dt.timedelta(days=35)))
        self.db.encerrar(self.autor,l,hoje(),1100,True)
        self.assertEqual(self.db.frota()[0]['situacao'],'DISPONÍVEL')
        self.assertEqual(self.db.frota()[0]['km'],1100)
        self.assertEqual(sum(r['cancelada'] for r in self.db.parcelas()),3)
        self.assertEqual(self.db.locacoes()[0]['status'],'ENCERRADA')
    def test_cancelamento(self):
        l=self.locar(); p=self.db.parcelas()[0]
        g=self.db.receber(self.autor,p['id'],hoje(),30000,'PIX','')
        with self.assertRaises(ErroValidacao): self.db.cancelar_locacao(self.autor,l)
        self.db.estornar(self.autor,g)
        self.db.cancelar_locacao(self.autor,l)
        self.assertTrue(all(r['cancelada'] and not r['saldo'] for r in self.db.parcelas()))
        self.assertEqual(self.db.frota()[0]['situacao'],'DISPONÍVEL')
    def test_manutencao(self):
        ordem=self.db.abrir_manutencao(self.autor,self.moto,hoje(),1001,'Óleo','Oficina',10000,True)
        self.assertEqual(self.db.frota()[0]['situacao'],'EM MANUTENÇÃO')
        with self.assertRaises(ErroValidacao): self.locar()
        self.db.fechar_manutencao(self.autor,ordem,hoje(),9000)
        self.assertEqual(self.db.manutencoes()[0]['custo'],9000)
        self.assertEqual(self.db.frota()[0]['situacao'],'DISPONÍVEL')
    def test_multas(self):
        l=self.locar()
        m=self.db.criar_multa(self.autor,self.moto,l,hoje(),hoje()+dt.timedelta(days=10),'0001','TESTE',10000,'')
        self.db.atualizar_multa(self.autor,m,10000,hoje(),10000,hoje())
        self.assertEqual(self.db.multas()[0]['cliente'],'CLIENTE DE TESTE')
        self.assertEqual(self.db.multas()[0]['valor_pago'],10000)
        self.assertEqual(self.db.multas()[0]['reembolso'],10000)
    def test_pdf_e_calculos(self):
        pdf=pdf_tabela('LOCADORA SUPERA','RELATÓRIO',['PLACA','VALOR'],[{'PLACA':'ABC1D23','VALOR':'R$ 300,00'}],['PERÍODO DE TESTE'])
        self.assertTrue(pdf.startswith(b'%PDF'))
        self.assertGreater(len(pdf),1000)
        self.assertEqual(centavos('12.345'),1235)
        self.assertEqual(data_periodo(dt.date(2028,1,31),'MENSAL',1),dt.date(2028,2,29))
    def test_edicao_e_inativacao(self):
        self.db.salvar_moto(self.autor,dict(placa='ABC1D23',marca='HONDA',modelo='CG 160',ano=2023,km=1000,ativo=0),self.moto)
        self.assertEqual(self.db.frota()[0]['situacao'],'INATIVA')
        with self.assertRaises(ErroValidacao): self.locar()

if __name__=='__main__': unittest.main(verbosity=2)
