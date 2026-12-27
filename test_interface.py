"""Teste de integração da interface em memória, sem dados reais."""
import os
import tempfile
import datetime as dt
from pathlib import Path
from streamlit.testing.v1 import AppTest
from db import Database, hoje

with tempfile.TemporaryDirectory() as base:
    os.environ['DATABASE_URL']='sqlite:///'+str(Path(base)/'interface.db')
    db=Database(os.environ['DATABASE_URL']); db.iniciar(); db.configurar_admin('TESTE','SenhaTeste123!')
    db.salvar_usuario('TESTE','OPERADOR','Operador','OPERADOR','SenhaTeste123!')
    cli=db.salvar_cliente('TESTE',dict(nome='Locatário Fictício',cpf='12345678901',telefone='16000000000'))
    m=db.salvar_moto('TESTE',dict(placa='ABC1D23',marca='HONDA',modelo='CG 160',ano=2025,km=1000))
    m2=db.salvar_moto('TESTE',dict(placa='XYZ2A34',marca='YAMAHA',modelo='FACTOR',ano=2024,km=800))
    m3=db.salvar_moto('TESTE',dict(placa='ABC2A33',marca='HONDA',modelo='BIZ',ano=2024,km=500))
    d=hoje()-dt.timedelta(days=7)
    l=db.criar_locacao('TESTE',cli,m,d,None,'SEMANAL',25000,10000,d,4,1000,'TESTE')
    pg=db.receber('TESTE',db.parcelas()[0]['id'],hoje(),10000,'PIX','')
    db.abrir_manutencao('TESTE',m3,hoje(),500,'REVISÃO','OFICINA',10000,True)
    db.criar_multa('TESTE',m,l,hoje(),None,'PROTOCOLO TESTE','MULTA TESTE',10000,'')
    at=AppTest.from_file('app.py',default_timeout=20).run()
    def check(at,name):
        assert not at.exception, f'{name}: '+str([str(e.message) for e in at.exception])
        print('OK:',name)
    check(at,'TELA DE LOGIN')
    at.text_input[0].input('TESTE'); at.text_input[1].input('SenhaTeste123!'); at.button[0].click().run()
    check(at,'LOGIN ADMINISTRADOR')
    for page in ('VISÃO GERAL','FROTA DE MOTOS','LOCATÁRIOS','CONTRATOS DE LOCAÇÃO','FINANCEIRO','MANUTENÇÃO','MULTAS','RELATÓRIOS GERENCIAIS','GESTÃO DE USUÁRIOS'):
        at.button(key='nav_'+page).click().run(); check(at,page)
    at.button(key='nav_RELATÓRIOS GERENCIAIS').click().run();
    for report in ('FROTA','LOCATÁRIOS','CONTRATOS','PARCELAS E INADIMPLÊNCIA','RECEBIMENTOS','MANUTENÇÃO','MULTAS','RESULTADO FINANCEIRO'):
        at.selectbox[0].select(report).run(); check(at,'RELATÓRIO '+report)
    at.button(key='nav_FROTA DE MOTOS').click().run()
    next(w for w in at.text_input if w.label=='PLACA *').input('DEF3A21')
    next(w for w in at.text_input if w.label=='MARCA *').input('HONDA')
    next(w for w in at.text_input if w.label=='MODELO *').input('POP 110')
    next(w for w in at.button if w.label=='SALVAR MOTO').click().run()
    check(at,'CADASTRO REAL POR FORMULÁRIO')
    assert any(r['placa']=='DEF3A21' for r in db.frota())
    at.button(key='nav_LOCATÁRIOS').click().run()
    next(w for w in at.text_input if w.label=='NOME COMPLETO / RAZÃO SOCIAL *').input('CLIENTE TESTE NOVO')
    next(w for w in at.text_input if w.label=='CPF/CNPJ *').input('32145678901')
    next(w for w in at.text_input if w.label=='TELEFONE *').input('16000000001')
    next(w for w in at.button if w.label=='SALVAR LOCATÁRIO').click().run()
    check(at,'CADASTRO DE LOCATÁRIO POR FORMULÁRIO')
    assert db.first('SELECT * FROM clientes WHERE cpf=?',('32145678901',))
    op=AppTest.from_file('app.py',default_timeout=20).run()
    op.text_input[0].input('OPERADOR'); op.text_input[1].input('SenhaTeste123!'); op.button[0].click().run()
    check(op,'LOGIN OPERADOR')
    assert all(b.key!='nav_FINANCEIRO' and b.key!='nav_GESTÃO DE USUÁRIOS' for b in op.button)
    print('OK: RESTRIÇÃO DE ACESSO DO OPERADOR')
