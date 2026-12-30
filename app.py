"""LOCADORA SUPERA — Controle de locações, frota e financeiro."""
import datetime as dt
import json
import os
import time
import traceback
import pandas as pd
import streamlit as st
import db as banco_modulo
from db import Database, ErroValidacao, caixa, digitos, placa_normalizada, centavos, moeda, br, hoje, data_periodo, CATEGORIAS_MANUTENCAO, MOVIMENTOS_RENTABILIDADE
from relatorios import pdf_tabela
from marca import LOGO_PATH, logo_bytes
from contratos import (TIPOS, CONVENCIONAL, PROMESSA, RAZAO_SOCIAL, CNPJ, ENDERECO_PADRAO, CIDADE_PADRAO, ENCARGOS, prazo_final, vencimentos_periodo, gerar_contrato_pdf)

st.set_page_config(page_title='SUPERA RENT | Gestão de Veículos', page_icon=str(LOGO_PATH) if LOGO_PATH.is_file() else '🚘', layout='wide', initial_sidebar_state='expanded')

def mostrar_logo(posicao='modulo'):
    with st.container(key='marca_'+posicao):
        if logo_bytes():
            st.image(logo_bytes(),width='stretch',alt='SUPERA RENT — LOCAÇÃO DE VEÍCULOS')
        else:
            st.markdown('**SUPERA RENT** — LOCAÇÃO DE VEÍCULOS')


if getattr(banco_modulo,'VERSAO_MODULO',None)!='4.5':
    mostrar_logo('login')
    st.error('VERSÃO DO BANCO INCOMPATÍVEL. CONFIRA O db.py DA V4.5 NO GITHUB E USE MANAGE APP → REBOOT APP.')
    st.stop()
try:
    from integracoes import CAMPOS_ENDERECO, UF_BR, validar_cpf, validar_cep, buscar_cep, consultar_nome, executar_scpc, prazo_retencao, montar_endereco
    from oleo import TIPOS_VEICULO, STATUS_OLEO, REGRAS_OLEO, RESPONSAVEIS, MAX_KM
    from vistorias import TIPOS_VISTORIA, checklist_veiculo, CONDICOES, COMBUSTIVEL, FOTO_EXT, VIDEO_EXT, MB, MAX_FOTO, MAX_VIDEO, MAX_TOTAL, MAX_ARQUIVOS, agora_local, tamanho_mb, uploads_para_anexos
except ImportError:
    st.error('ARQUIVOS integracoes.py, oleo.py E vistorias.py DA V4.5 NÃO ENCONTRADO OU DESATUALIZADO. CONFIRA O GITHUB E REINICIE O APP.')
    st.stop()

def config(k, default=''):
    value=os.getenv(k)
    if value is not None: return value
    try: return st.secrets.get(k,default)
    except Exception: return default

EMPRESA=caixa(config('EMPRESA','LOCADORA SUPERA'))
URL=config('DATABASE_URL','sqlite:///locadora.db')

st.markdown('''<style>
.block-container {padding-top: 2rem; max-width: 1540px; padding-bottom: 3rem;}
[data-testid="stSidebar"] {background: #132F40;}
[data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3, [data-testid="stSidebar"] p, [data-testid="stSidebar"] label {color: #F4F8FA !important;}
[data-testid="stSidebar"] button {border:1px solid #416374 !important; width:100%; justify-content:flex-start; min-height:44px; background:#1B3B4E; color:#F4F8FA !important; border-radius:8px;}
[data-testid="stSidebar"] button[kind="primary"] {background:#087F8C; border-color:#087F8C !important;}
[data-testid="stSidebar"] .stButton button:hover {background:#24556A; color:white !important;}
[data-testid="stSidebar"] .stButton button p {font-size:15px; font-weight:600; color:white !important;}
[data-testid="stMetric"] {background:white; border:1px solid #DCE6EB; border-radius:12px; padding:16px 18px; min-height:112px; box-shadow:0 3px 10px rgba(16,47,65,.04);}
[data-testid="stMetricLabel"] p {font-size:12px; font-weight:700; letter-spacing:.045em; color:#446270;}
.stTabs [data-baseweb="tab"] {font-weight:600; font-size:14px;}
.stForm {background:#FFFFFF; border:1px solid #DCE6EB; border-radius:12px; padding:18px;}
[data-testid="stDataFrame"] {border-radius:10px;}
.st-key-marca_login, .st-key-marca_sidebar, .st-key-marca_modulo {background:#fff; overflow:hidden; border-radius:8px; box-sizing:border-box; border:1px solid #E0E9EF;}
.st-key-marca_login [data-testid="stImage"], .st-key-marca_sidebar [data-testid="stImage"], .st-key-marca_modulo [data-testid="stImage"] {overflow:hidden;}
.st-key-marca_login [data-testid="stImage"] img, .st-key-marca_sidebar [data-testid="stImage"] img, .st-key-marca_modulo [data-testid="stImage"] img {display:block; width:100%; height:auto; margin:-6.5% 0; object-fit:contain;}
.st-key-marca_login {max-width:520px; width:100%; margin:14px auto 20px; padding:8px 12px;}
.st-key-marca_sidebar p {color:#0B3266 !important;}
.st-key-marca_sidebar {width:100%; max-width:320px; margin:3px auto 12px; padding:7px 8px;}
.st-key-marca_modulo {max-width:340px; width:100%; margin:0 0 8px auto; padding:5px 10px;}
@media(max-width:640px) {.st-key-marca_modulo {max-width:300px; margin:0 auto 8px;} .st-key-marca_login {max-width:420px;}}
</style>''', unsafe_allow_html=True)

@st.cache_resource(show_spinner=False)
def conectar(url, versao):
    obj=Database(url)
    obj.iniciar()
    return obj

try:
    db=conectar(URL, "4.5")
    if not db.possui_usuarios():
        u,p=config('ADMIN_USER'),config('ADMIN_PASSWORD')
        if not u or not p:
            mostrar_logo('login')
            st.title(EMPRESA)
            st.warning('CONFIGURAÇÃO INICIAL NECESSÁRIA')
            st.write('DEFINA ADMIN_USER E ADMIN_PASSWORD NAS VARIÁVEIS DE AMBIENTE OU NO ARQUIVO .streamlit/secrets.toml. NÃO HÁ SENHA PADRÃO.')
            st.stop()
        db.configurar_admin(u,p)
except ErroValidacao as e:
    mostrar_logo('login')
    st.error(str(e)); st.stop()
except Exception:
    mostrar_logo('login')
    traceback.print_exc(); st.error('NÃO FOI POSSÍVEL CONECTAR À BASE DE DADOS. VERIFIQUE DATABASE_URL E AS CONFIGURAÇÕES.'); st.stop()

# Sessão e autenticação. Perfis e ativação são consultados a cada interação.
if 'uid' not in st.session_state:
    st.session_state.uid=None
usuario=db.usuario_atual(st.session_state.uid) if st.session_state.uid else None
if not usuario:
    st.session_state.uid=None
    a,b,c=st.columns([1,1.3,1])
    with b:
        mostrar_logo('login')
        with st.form('login'):
            st.subheader('ACESSO AO SISTEMA')
            login=st.text_input('USUÁRIO')
            senha=st.text_input('SENHA',type='password')
            entrar=st.form_submit_button('ENTRAR',type='primary',width='stretch')
        if entrar:
            if time.time()<st.session_state.get('login_ate',0):
                st.error('MUITAS TENTATIVAS. AGUARDE 30 SEGUNDOS E TENTE NOVAMENTE.')
            else:
                u=db.autenticar(login,senha)
                if u:
                    st.session_state.uid=u['id']; st.session_state.pagina='VISÃO GERAL'; st.session_state.tentativas=0; st.rerun()
                else:
                    st.session_state.tentativas=st.session_state.get('tentativas',0)+1
                    if st.session_state.tentativas>=5:
                        st.session_state.login_ate=time.time()+30; st.session_state.tentativas=0
                    st.error('USUÁRIO OU SENHA INVÁLIDOS.')
    st.stop()

ADMIN=usuario['perfil']=='ADMINISTRADOR'
AUTOR=usuario['usuario']


def op(fn, msg='REGISTRO SALVO COM SUCESSO.'):
    try:
        with st.spinner('CARREGANDO...'):
            fn()
        st.session_state.flash=msg
        st.rerun()
    except ErroValidacao as e:
        st.error(str(e))
    except Exception:
        traceback.print_exc()
        st.error('NÃO FOI POSSÍVEL CONCLUIR A OPERAÇÃO. VERIFIQUE OS DADOS E TENTE NOVAMENTE.')


def tabela(registros,colunas=None):
    if registros:
        st.dataframe(pd.DataFrame(registros, columns=colunas), width='stretch', hide_index=True)
    else:
        st.info('NENHUM REGISTRO ENCONTRADO.')


def exportar(titulo, registros, colunas, key, resumo=None, nota=None, csv_colunas=None):
    df=pd.DataFrame(registros,columns=csv_colunas or colunas)
    a,b=st.columns(2)
    a.download_button('EXPORTAR CSV', df.to_csv(index=False,sep=';').encode('utf-8-sig'),file_name=key+'.csv',mime='text/csv',key='csv_'+key,width='stretch')
    b.download_button('GERAR RELATÓRIO PDF',pdf_tabela(EMPRESA,titulo,colunas,registros,resumo,nota),file_name=key+'.pdf',mime='application/pdf',key='pdf_'+key,width='stretch')


def select_reg(rotulo, registros, descricao, key):
    mapa={r['id']:r for r in registros}
    if not mapa: return None
    return mapa[st.selectbox(rotulo,list(mapa),format_func=lambda x:descricao(mapa[x]),key=key)]


def datas(valor):
    return dt.date.fromisoformat(valor) if valor else None


def motos_tab(rows):
    return [{'PLACA':r['placa'],'TIPO':r['tipo_veiculo'],'MARCA':r['marca'],'MODELO':r['modelo'],'ANO':r['ano'],'COR':r['cor'],'KM':r['km'],'SITUAÇÃO':r['situacao']} for r in rows]


def clientes_tab(rows):
    return [{'CÓDIGO':r['id'],'NOME':r['nome'],'CPF/CNPJ':r['cpf'],'TELEFONE':r['telefone'],'CNH':r['cnh'],'VALIDADE CNH':br(r['validade_cnh']),'SITUAÇÃO':'ATIVO' if r['ativo'] else 'INATIVO'} for r in rows]


def locacoes_tab(rows):
    return [{'CONTRATO':f"#{r['numero_contrato']:06d}",'TIPO':r.get('tipo_contrato','LEGADO'),'LOCATÁRIO':r['cliente'],'PLACA':r['placa'],'INÍCIO':br(r['inicio']),'PRAZO MÍNIMO ATÉ':br(r.get('prazo_minimo_fim')),'PREV. DEVOLUÇÃO':br(r['previsao_fim']),'DEVOLUÇÃO':br(r['fim']),'VALOR / SEMANA':moeda(r['valor']),'SITUAÇÃO':r['status']} for r in rows]


def parcelas_tab(rows):
    return [{'CONTRATO':f"#{r['numero_contrato']:06d}",'PARCELA':r['numero'],'LOCATÁRIO':r['cliente'],'PLACA':r['placa'],'VENCIMENTO':br(r['vencimento']),'VALOR':moeda(r['valor']),'RECEBIDO':moeda(r['recebido']),'SALDO':moeda(r['saldo']),'SITUAÇÃO':r['situacao']} for r in rows]


def pag_tab(rows):
    return [{'COMPROVANTE':r['id'],'CONTRATO':f"#{r['numero_contrato']:06d}",'PARCELA':r['numero'],'LOCATÁRIO':r['cliente'],'PLACA':r['placa'],'DATA':br(r['data']),'VALOR':moeda(r['valor']),'FORMA':r['forma'],'SITUAÇÃO':'ESTORNADO' if r['estornado'] else 'RECEBIDO'} for r in rows]


COLUNAS_DESPESAS=['ORDEM','PLACA','TIPO','CATEGORIA','ABERTURA','CONCLUSÃO','DESCRIÇÃO','FORNECEDOR','KM','RESPONSÁVEL','LOCATÁRIO','CONTRATO','CUSTO','VENDA','MARGEM BRUTA','RECEBIDO','SALDO','RESULTADO RECEBIDO - CUSTO','VENCIMENTO','COBRANÇA','SITUAÇÃO']
COLUNAS_REL_DESPESAS=['ORDEM / STATUS','VEÍCULO / KM','DATAS (ABERT. / CONCL.)','SERVIÇO / PRESTADOR','RESPONSÁVEL / CONTRATO','CUSTO','VENDA','MARGEM BRUTA','RECEBIDO','SALDO','COBRANÇA / VENCIMENTO']
COLUNAS_COBRANCAS=['ORDEM','PLACA','LOCATÁRIO','CONTRATO','DESCRIÇÃO','VENCIMENTO','VENDA','RECEBIDO','SALDO','COBRANÇA']
COLUNAS_PAG_MANUT=['COMPROVANTE','ORDEM','CONTRATO','LOCATÁRIO','PLACA','DATA','VALOR','FORMA','SITUAÇÃO']

def manut_tab(rows):
    return [{'ORDEM':r['id'],'PLACA':r['placa'],'TIPO':r['tipo_veiculo'],'CATEGORIA':r['categoria'],'ABERTURA':br(r['abertura']),'CONCLUSÃO':br(r['fechamento']),'DESCRIÇÃO':r['descricao'],'FORNECEDOR':r['fornecedor'],'KM':r['km'],'RESPONSÁVEL':r['responsavel'],'LOCATÁRIO':r['cliente'] or '—','CONTRATO':f"#{r['numero_contrato']:06d}" if r['numero_contrato'] is not None else '—','CUSTO':moeda(r['custo']),'VENDA':moeda(r['valor_venda']) if r['locacao_id'] else '—','MARGEM BRUTA':moeda(r['margem_prevista']) if r['margem_prevista'] is not None else '—','RECEBIDO':moeda(r['recebido']) if r['locacao_id'] else '—','SALDO':moeda(r['saldo']) if r['locacao_id'] and r['status']=='CONCLUÍDA' else '—','RESULTADO RECEBIDO - CUSTO':moeda(r['resultado_recebido']) if r['resultado_recebido'] is not None else '—','VENCIMENTO':br(r['vencimento_repasse']),'COBRANÇA':r['situacao_cobranca'],'SITUAÇÃO':r['status']} for r in rows]

def manut_rel_tab(rows):
    res=manut_tab(rows)
    for r in res:
        r.update({'ORDEM / STATUS':f"#{r['ORDEM']} | {r['SITUAÇÃO']}",'VEÍCULO / KM':f"{r['PLACA']} | {r['TIPO']} | {r['KM']} KM",'DATAS (ABERT. / CONCL.)':f"{r['ABERTURA']} / {r['CONCLUSÃO'] or '—'}",'SERVIÇO / PRESTADOR':f"{r['CATEGORIA']} | {r['DESCRIÇÃO']} | {r['FORNECEDOR'] or '—'}",'RESPONSÁVEL / CONTRATO':f"{r['RESPONSÁVEL']} | {r['LOCATÁRIO']} | {r['CONTRATO']}",'COBRANÇA / VENCIMENTO':f"{r['COBRANÇA']} | {r['VENCIMENTO'] or '—'}"})
    return res

def pag_manut_tab(rows):
    return [{'COMPROVANTE':f"M-{r['id']}",'ORDEM':r['manutencao_id'],'CONTRATO':f"#{r['numero_contrato']:06d}",'LOCATÁRIO':r['cliente'],'PLACA':r['placa'],'DATA':br(r['data']),'VALOR':moeda(r['valor']),'FORMA':r['forma'],'SITUAÇÃO':'ESTORNADO' if r['estornado'] else 'RECEBIDO'} for r in rows]

def resumo_manutencao(rows):
    concluidas=[r for r in rows if r['status']=='CONCLUÍDA']
    rep=[r for r in concluidas if r['locacao_id']]
    custo=sum(r['custo'] for r in concluidas)
    custo_repassado=sum(r['custo'] for r in rep)
    venda=sum(r['valor_venda'] for r in rep)
    recebido=sum(r['recebido'] for r in rep)
    return {'custo':custo,'custo_locadora':custo-custo_repassado,'custo_repassado':custo_repassado,'venda':venda,'margem':venda-custo_repassado,'recebido':recebido,'saldo':sum(r['saldo'] for r in rep),'resultado_recebido':recebido-custo_repassado,'estimado':sum(r['custo'] for r in rows if r['status']=='ABERTA')}

def metricas_manutencao(rows):
    r=resumo_manutencao(rows)
    a,b,c,d=st.columns(4)
    a.metric('CUSTOS CONCLUÍDOS',moeda(r['custo']))
    b.metric('CUSTO DA LOCADORA (SEM REPASSE)',moeda(r['custo_locadora']))
    c.metric('VALOR COBRADO DO LOCATÁRIO',moeda(r['venda']))
    d.metric('MARGEM BRUTA PREVISTA DOS REPASSES',moeda(r['margem']))
    a,b,c,d=st.columns(4)
    a.metric('RECEBIDO DOS LOCATÁRIOS',moeda(r['recebido']))
    b.metric('SALDO A RECEBER',moeda(r['saldo']))
    c.metric('RECEBIDO MENOS CUSTO DOS REPASSES',moeda(r['resultado_recebido']))
    d.metric('ORDENS ABERTAS (ESTIMATIVA)',moeda(r['estimado']))
    st.caption('MARGEM BRUTA = VENDA − CUSTO. RESULTADO DO REPASSE = RECEBIMENTOS NÃO ESTORNADOS − CUSTO. ORDENS ABERTAS NÃO GERAM COBRANÇA ATÉ A CONCLUSÃO.')

def multa_tab(rows):
    return [{'MULTA':r['id'],'PLACA':r['placa'],'LOCATÁRIO':r['cliente'] or 'NÃO VINCULADO','CONTRATO':f"#{r['numero_contrato']:06d}" if r['numero_contrato'] is not None else '—','INFRAÇÃO':br(r['data_infracao']),'VENCIMENTO':br(r['vencimento']),'DESCRIÇÃO':r['descricao'],'VALOR':moeda(r['valor']),'PAGO':moeda(r['valor_pago']),'REEMBOLSO':moeda(r['reembolso']),'SITUAÇÃO':'QUITADA' if r['valor_pago']>=r['valor'] else 'PENDENTE'} for r in rows]


def busca(rows, termo, campos):
    termo=caixa(termo)
    if not termo: return rows
    compacto=placa_normalizada(termo)
    return [r for r in rows if any(termo in caixa(r.get(k)) or (k=='numero_contrato' and r.get(k) is not None and termo.lstrip('#') in f'{r[k]:06d}') or (k in ('placa','cpf') and compacto and compacto in placa_normalizada(r.get(k))) for k in campos)]


def header(titulo, subtitulo):
    texto, marca=st.columns([3,1.1], vertical_alignment='center')
    with texto:
        st.title(titulo)
        st.caption(subtitulo)
    with marca:
        mostrar_logo('modulo')


def dashboard():
    header('VISÃO GERAL','ACOMPANHE A OPERAÇÃO DA LOCADORA.')
    frota=db.frota()
    cont=lambda s:sum(r['situacao']==s for r in frota)
    cols=st.columns(4)
    cols[0].metric('FROTA ATIVA',sum(r['ativo'] for r in frota))
    cols[1].metric('DISPONÍVEIS',cont('DISPONÍVEL'))
    cols[2].metric('ALUGADAS',cont('ALUGADA'))
    cols[3].metric('EM MANUTENÇÃO',cont('EM MANUTENÇÃO'))
    painel_oleo()
    if ADMIN:
        p=db.parcelas(); g=db.pagamentos()+db.pagamentos_manutencao(); cobrancas=db.manutencoes(); data=hoje(); inicio=str(data.replace(day=1)); fim=str(data)
        cols=st.columns(4)
        cols[0].metric('RECEBIDO NO MÊS',moeda(sum(r['valor'] for r in g if not r['estornado'] and inicio<=r['data']<=fim)))
        cols[1].metric('SALDO A RECEBER',moeda(sum(r['saldo'] for r in p)+sum(r['saldo'] for r in cobrancas)))
        cols[2].metric('SALDO EM ATRASO',moeda(sum(r['saldo'] for r in p if r['situacao']=='VENCIDA')+sum(r['saldo'] for r in cobrancas if r['situacao_cobranca']=='VENCIDA')))
        cols[3].metric('PARCELAS VENCIDAS',sum(r['situacao']=='VENCIDA' for r in p))
    a,b=st.columns([1,2])
    with a:
        st.subheader('OCUPAÇÃO DA FROTA')
        ativas=sum(r['ativo'] for r in frota)
        taxa=cont('ALUGADA')/ativas if ativas else 0
        st.markdown(f'### {taxa:.0%}')
        st.progress(taxa)
        tabela([{'SITUAÇÃO':s,'TOTAL':cont(s)} for s in ('DISPONÍVEL','ALUGADA','EM MANUTENÇÃO','INATIVA')])
    with b:
        st.subheader('LOCAÇÕES ATIVAS')
        tabela(locacoes_tab([r for r in db.locacoes() if r['status']=='ATIVA'][:20]))
    if ADMIN:
        st.subheader('VENCIMENTOS NOS PRÓXIMOS 7 DIAS')
        tabela(parcelas_tab([r for r in p if r['saldo']>0 and fim<=r['vencimento']<=str(data+dt.timedelta(days=7))]))
        st.subheader('COBRANÇAS DE MANUTENÇÃO VENCIDAS OU A VENCER EM 7 DIAS')
        tabela(manut_tab([r for r in cobrancas if r['saldo']>0 and r['vencimento_repasse']<=str(data+dt.timedelta(days=7))]),COLUNAS_COBRANCAS)


def form_moto(r=None):
    r=r or {}
    with st.form('moto_'+str(r.get('id','nova')),clear_on_submit=not r):
        a,b,c=st.columns(3)
        placa=a.text_input('PLACA *',r.get('placa',''),max_chars=8)
        tipo=st.selectbox('TIPO DE VEÍCULO *',TIPOS_VEICULO,index=TIPOS_VEICULO.index(r.get('tipo_veiculo','MOTO')))
        marca=b.text_input('MARCA *',r.get('marca',''))
        modelo=c.text_input('MODELO *',r.get('modelo',''))
        a,b,c=st.columns(3)
        ano=a.number_input('ANO *',min_value=1900,max_value=hoje().year+2,value=int(r.get('ano',hoje().year)),step=1)
        cor=b.text_input('COR',r.get('cor',''))
        km=c.number_input('QUILOMETRAGEM ATUAL (KM)',min_value=0,max_value=MAX_KM,value=int(r.get('km',0)),step=1)
        a,b=st.columns(2)
        renavam=a.text_input('RENAVAM',r.get('renavam',''))
        chassi=b.text_input('CHASSI',r.get('chassi',''))
        obs=st.text_area('OBSERVAÇÕES',r.get('observacoes',''))
        ativo=st.checkbox('VEÍCULO ATIVO',value=bool(r.get('ativo',1)))
        salvar=st.form_submit_button('SALVAR VEÍCULO',type='primary',width='stretch')
    if salvar:
        op(lambda:db.salvar_moto(AUTOR,dict(placa=placa,tipo_veiculo=tipo,marca=marca,modelo=modelo,ano=ano,cor=cor,km=km,renavam=renavam,chassi=chassi,observacoes=obs,ativo=ativo),r.get('id')))


def frota_page():
    header('FROTA DE VEÍCULOS','CADASTRO, CONSULTA E DISPONIBILIDADE DE CARROS E MOTOS.')
    rows=db.frota()
    t1,t2,t3=st.tabs(['CONSULTAR FROTA','CADASTRAR VEÍCULO','EDITAR VEÍCULO'])
    with t1:
        a,b,c=st.columns(3); termo=a.text_input('PESQUISAR POR PLACA, MARCA OU MODELO',key='busca_moto'); sit=b.selectbox('SITUAÇÃO',['TODAS','DISPONÍVEL','ALUGADA','EM MANUTENÇÃO','INATIVA'])
        tipo=c.selectbox('TIPO DE VEÍCULO',['TODOS',*TIPOS_VEICULO])
        filtrados=[r for r in busca(rows,termo,['placa','marca','modelo']) if (sit=='TODAS' or r['situacao']==sit) and (tipo=='TODOS' or r['tipo_veiculo']==tipo)]
        tabela(motos_tab(filtrados))
    with t2: form_moto()
    with t3:
        r=select_reg('SELECIONE O VEÍCULO',rows,lambda r:f"{r['placa']} — {r['marca']} {r['modelo']} / {r['situacao']}",'edit_moto')
        if r: form_moto(r)
        else: st.info('CADASTRE UM VEÍCULO PARA COMEÇAR.')


def chave_getbyte():
    return str(config('GETBYTE_API_KEY') or '').strip()


def _limpar_nome_cpf(prefix):
    ss=st.session_state
    ss.pop(prefix+'_cpf_status',None)
    ss[prefix+'_cpf_confirmacao']=False
    antigo=ss.get(prefix+'_cpf_result',{})
    try: cpf=validar_cpf(ss.get(prefix+'_cpf'))
    except ValueError: cpf=None
    if antigo and cpf!=antigo.get('cpf') and ss.get(prefix+'_nome')==antigo.get('nome'):
        ss[prefix+'_nome']=''


def _consultar_nome_cliente(prefix):
    ss=st.session_state
    try:
        cpf=validar_cpf(ss.get(prefix+'_cpf'))
        if not ss.get(prefix+'_cpf_confirmacao'):
            raise ValueError('CONFIRME A AUTORIZAÇÃO E O CUSTO DA CONSULTA CADASTRAL.')
        anterior=ss.get(prefix+'_cpf_result',{})
        if anterior.get('cpf')==cpf:
            nome=anterior['nome']
            msg='NOME PREENCHIDO COM O RESULTADO DESTE CADASTRO. SEM NOVA CONSULTA.'
        else:
            tent=ss.get(prefix+'_cpf_tentativa',{})
            if tent.get('cpf')==cpf and time.time()-tent.get('hora',0)<3600:
                raise ValueError('JÁ HOUVE UMA TENTATIVA NESTE CADASTRO. CONFIRA O PAINEL GETBYTE ANTES DE TENTAR NOVAMENTE OU PREENCHA MANUALMENTE.')
            if not chave_getbyte(): raise ValueError('CHAVE GETBYTE NÃO CONFIGURADA.')
            ss[prefix+'_cpf_tentativa']={'cpf':cpf,'hora':time.time()}
            with st.spinner('CONSULTANDO CPF...'):
                nome=consultar_nome(cpf,chave_getbyte())
            ss[prefix+'_cpf_result']={'cpf':cpf,'nome':nome}
            msg='NOME LOCALIZADO. CONFIRA OS DADOS ANTES DE SALVAR.'
        ss[prefix+'_nome']=nome
        ss[prefix+'_cpf_status']=('success',msg)
    except ValueError as e:
        ss[prefix+'_cpf_status']=('warning',str(e))
    finally:
        ss[prefix+'_cpf_confirmacao']=False


def _consultar_cep_cliente(prefix):
    ss=st.session_state
    raw=ss.get(prefix+'_cep','')
    antigo=ss.get(prefix+'_cep_result',{})
    try:
        cep=validar_cep(raw)
        # Remove dados preenchidos automaticamente de CEP anterior, preserva edições manuais.
        if antigo.get('cep')!=cep:
            for k,v in antigo.get('campos',{}).items():
                if ss.get(prefix+'_'+k)==v: ss[prefix+'_'+k]=''
        if not cep:
            ss.pop(prefix+'_cep_status',None); return
        ss[prefix+'_cep']=cep[:5]+'-'+cep[5:]
        if antigo.get('cep')==cep:
            result=antigo['campos']
        else:
            with st.spinner('CONSULTANDO CEP...'):
                result=buscar_cep(cep)
        for k,v in result.items():
            if v: ss[prefix+'_'+k]=v
        ss[prefix+'_cep_result']={'cep':cep,'campos':result}
        ss[prefix+'_cep_status']=('success','CEP LOCALIZADO. COMPLETE O NÚMERO E O COMPLEMENTO.')
    except ValueError as e:
        ss[prefix+'_cep_status']=('warning',str(e))


def _abrir_scpc(cliente_id):
    st.session_state.scpc_prefill=cliente_id
    st.session_state.pagina='CONSULTA SCPC'


def form_cliente(r=None):
    r=r or {}
    ss=st.session_state; base='cliente_'+str(r.get('id','novo'))
    prefix=base+'_'+str(ss.get(base+'_revision',0))
    campos=('nome','cpf','telefone','email','endereco','rg','nacionalidade','estado_civil','profissao','cnh','observacoes',*CAMPOS_ENDERECO)
    for k in campos: ss.setdefault(prefix+'_'+k,str(r.get(k) or ''))
    ss.setdefault(prefix+'_modo','ENDEREÇO COMPLETO (MANUAL)' if r.get('endereco') and not any(r.get(k) for k in CAMPOS_ENDERECO) else 'CEP / CAMPOS DE ENDEREÇO')
    with st.container(border=True):
        st.subheader('DADOS DO LOCATÁRIO')
        a,b=st.columns([2,1],vertical_alignment='bottom')
        cpf=a.text_input('CPF/CNPJ *',key=prefix+'_cpf',on_change=_limpar_nome_cpf,args=(prefix,))
        b.button('CONSULTAR CPF',key=prefix+'_cpf_btn',on_click=_consultar_nome_cliente,args=(prefix,),disabled=not bool(chave_getbyte()),width='stretch')
        if chave_getbyte():
            st.checkbox('CONFIRMO QUE POSSO REALIZAR A CONSULTA CADASTRAL E ACEITO A COBRANÇA DA GETBYTE.',key=prefix+'_cpf_confirmacao')
            st.caption('A CONSULTA DE NOME É SOMENTE PARA CPF. NÃO É REALIZADA AO DIGITAR; CLIQUE EM CONSULTAR CPF.')
        else: st.caption('CONSULTA CPF NÃO CONFIGURADA. PREENCHA O NOME MANUALMENTE.')
        if notice:=ss.get(prefix+'_cpf_status'): getattr(st,notice[0])(notice[1])
        nome=st.text_input('NOME COMPLETO / RAZÃO SOCIAL *',key=prefix+'_nome')
        a,b=st.columns(2); tel=a.text_input('TELEFONE *',key=prefix+'_telefone'); email=b.text_input('E-MAIL',key=prefix+'_email')
        st.subheader('ENDEREÇO')
        modo=st.radio('FORMA DE PREENCHIMENTO',['CEP / CAMPOS DE ENDEREÇO','ENDEREÇO COMPLETO (MANUAL)'],horizontal=True,key=prefix+'_modo')
        campos_end={k:'' for k in CAMPOS_ENDERECO}
        end=''
        if modo=='CEP / CAMPOS DE ENDEREÇO':
            a,b=st.columns([2,1],vertical_alignment='bottom')
            campos_end['cep']=a.text_input('CEP',key=prefix+'_cep',placeholder='00000-000',on_change=_consultar_cep_cliente,args=(prefix,))
            b.button('BUSCAR CEP',key=prefix+'_cep_btn',on_click=_consultar_cep_cliente,args=(prefix,),width='stretch')
            if notice:=ss.get(prefix+'_cep_status'): getattr(st,notice[0])(notice[1])
            a,b=st.columns([3,1])
            campos_end['logradouro']=a.text_input('LOGRADOURO',key=prefix+'_logradouro')
            campos_end['numero_endereco']=b.text_input('NÚMERO',key=prefix+'_numero_endereco')
            a,b=st.columns(2)
            campos_end['complemento']=a.text_input('COMPLEMENTO',key=prefix+'_complemento')
            campos_end['bairro']=b.text_input('BAIRRO',key=prefix+'_bairro')
            a,b=st.columns([3,1])
            campos_end['cidade']=a.text_input('CIDADE',key=prefix+'_cidade')
            campos_end['uf']=b.selectbox('UF',['',*UF_BR],key=prefix+'_uf')
            if r.get('endereco') and not any(r.get(k) for k in CAMPOS_ENDERECO):
                st.caption('ENDEREÇO ANTERIOR: '+r['endereco'])
        else:
            end=st.text_input('ENDEREÇO COMPLETO',key=prefix+'_endereco',placeholder='RUA, NÚMERO, BAIRRO, CIDADE/UF E CEP')
        st.subheader('DOCUMENTAÇÃO')
        a,b,c,d=st.columns(4); rg=a.text_input('RG',key=prefix+'_rg'); nacionalidade=b.text_input('NACIONALIDADE',key=prefix+'_nacionalidade'); estado_civil=c.text_input('ESTADO CIVIL',key=prefix+'_estado_civil'); profissao=d.text_input('PROFISSÃO',key=prefix+'_profissao')
        a,b=st.columns(2); cnh=a.text_input('NÚMERO DA CNH',key=prefix+'_cnh'); validade=b.date_input('VALIDADE DA CNH',key=prefix+'_validade',value=datas(r.get('validade_cnh')),min_value=dt.date(1900,1,1),max_value=dt.date(2100,12,31),format='DD/MM/YYYY')
        obs=st.text_area('OBSERVAÇÕES',key=prefix+'_observacoes')
        ativo=st.checkbox('LOCATÁRIO ATIVO',key=prefix+'_ativo',value=bool(r.get('ativo',1)))
        a,b=st.columns(2)
        salvar=a.button('SALVAR LOCATÁRIO',key=prefix+'_salvar',type='primary',width='stretch')
        salvar_scpc=b.button('SALVAR E CONSULTAR SCPC',key=prefix+'_salvar_scpc',width='stretch') if ADMIN else False
        if ADMIN and r.get('id'):
            if st.button('CONSULTA SCPC DO LOCATÁRIO CADASTRADO',key=prefix+'_scpc'):
                _abrir_scpc(r['id']); st.rerun()
        if salvar or salvar_scpc:
            def gravar():
                if salvar_scpc:
                    try: validar_cpf(cpf)
                    except ValueError as e: raise ErroValidacao(str(e)) from e
                if modo=='CEP / CAMPOS DE ENDEREÇO' and r.get('endereco') and not any(campos_end.values()):
                    raise ErroValidacao('PREENCHA OS CAMPOS DE ENDEREÇO OU MANTENHA O ENDEREÇO MANUAL ANTERIOR.')
                id_=db.salvar_cliente(AUTOR,dict(nome=nome,cpf=cpf,telefone=tel,email=email,endereco=end,cnh=cnh,validade_cnh=validade,observacoes=obs,ativo=ativo,rg=rg,nacionalidade=nacionalidade,estado_civil=estado_civil,profissao=profissao,**campos_end),r.get('id'))
                for k in list(ss.keys()):
                    if k.startswith(prefix+'_'): ss.pop(k,None)
                ss[base+'_revision']=ss.get(base+'_revision',0)+1
                if salvar_scpc: _abrir_scpc(id_)
            op(gravar,'LOCATÁRIO SALVO COM SUCESSO.')


def clientes_page():
    header('LOCATÁRIOS','CADASTRO E CONSULTA DE CLIENTES.')
    rows=db.read('SELECT * FROM clientes ORDER BY nome')
    t1,t2,t3=st.tabs(['CONSULTAR LOCATÁRIOS','CADASTRAR LOCATÁRIO','EDITAR LOCATÁRIO'])
    with t1:
        termo=st.text_input('PESQUISAR POR NOME, CPF/CNPJ OU TELEFONE',key='busca_cliente'); tabela(clientes_tab(busca(rows,termo,['nome','cpf','telefone'])))
    with t2: form_cliente()
    with t3:
        r=select_reg('SELECIONE O LOCATÁRIO',rows,lambda r:f"{r['nome']} — {r['cpf']}",'edit_cliente')
        if r: form_cliente(r)
        else: st.info('CADASTRE UM LOCATÁRIO PARA COMEÇAR.')


def _scpc_data(timestamp):
    from zoneinfo import ZoneInfo
    return dt.datetime.fromtimestamp(int(timestamp),ZoneInfo('America/Sao_Paulo')).strftime('%d/%m/%Y %H:%M')


def _scpc_valor(v):
    if v is None: return 'NÃO INFORMADO'
    try: return moeda(centavos(v))
    except (ValueError,TypeError,ArithmeticError): return 'NÃO INFORMADO'


def _scpc_resultado(r,cli):
    res=json.loads(r['resultado'])
    label={'consta':'COM RESTRIÇÕES NO SCPC','nada_consta':'NADA CONSTA NO SCPC','nao_informado':'SCPC NÃO INFORMADO'}.get(res.get('situacao'),'SCPC NÃO INFORMADO')
    if res.get('situacao')=='nada_consta': st.success(label)
    else: st.warning(label if res.get('situacao')=='consta' else 'SCPC NÃO INFORMADO — NÃO INTERPRETE COMO AUSÊNCIA DE RESTRIÇÕES.')
    qtd=res.get('ocorrencias_total')
    a,b=st.columns(2)
    a.metric('OCORRÊNCIAS INFORMADAS',str(qtd) if qtd is not None else 'NÃO INFORMADO')
    b.metric('VALOR INFORMADO',_scpc_valor(res.get('valor_total')))
    detalhes=[]
    for x in res.get('ocorrencias',[]):
        detalhes.append({'CREDOR':x.get('credor') or 'NÃO INFORMADO','CONTRATO':x.get('contrato') or 'NÃO INFORMADO','TIPO':x.get('tipo') or 'NÃO INFORMADO','VALOR':_scpc_valor(x.get('valor')),'OCORRÊNCIA':x.get('data_ocorrencia') or x.get('data') or 'NÃO INFORMADO','VENCIMENTO':x.get('data_vencimento') or 'NÃO INFORMADO','INCLUSÃO':x.get('data_inclusao') or x.get('data_disponibilizacao') or 'NÃO INFORMADO','LOCAL':' / '.join(y for y in (x.get('cidade'),x.get('uf')) if y) or 'NÃO INFORMADO'})
    if detalhes: tabela(detalhes)
    else: st.caption('A API NÃO FORNECEU DETALHES INDIVIDUAIS NESTA RESPOSTA.')
    st.caption('RESULTADO HISTÓRICO DO BOA VISTA NA DATA DA CONSULTA. NÃO INCLUI SERASA, SCORE OU OUTRAS BASES.')
    resumo=[f"LOCATÁRIO: {cli['nome']} | CPF: {r['cpf']}",f"CONSULTA: {_scpc_data(r['criado_em'])} | GETBYTE / BOA VISTA",label,f"OCORRÊNCIAS: {qtd if qtd is not None else 'NÃO INFORMADO'} | VALOR: {_scpc_valor(res.get('valor_total'))}"]
    rows=detalhes or [{'SITUAÇÃO':label}]
    pdf=pdf_tabela(EMPRESA,'CONSULTA SCPC — CONFIDENCIAL',list(rows[0]),rows,resumo=resumo,nota='USO RESTRITO À FINALIDADE AUTORIZADA. RESULTADO HISTÓRICO, NÃO É CERTIDÃO ATUAL. NÃO ABRANGE OUTROS BIRÔS.')
    st.download_button('BAIXAR PDF SCPC',pdf,file_name=f"scpc_{r['id']:06d}.pdf",mime='application/pdf',key='scpc_pdf_'+str(r['id']),on_click='ignore',width='stretch')


def scpc_page():
    if not ADMIN: st.error('ACESSO RESTRITO A ADMINISTRADORES.'); return
    header('CONSULTA SCPC','GETBYTE / BOA VISTA — CONSULTAS E HISTÓRICO CONFIDENCIAL.')
    try:
        dias=prazo_retencao(config('SCPC_RETENTION_DAYS','90'))
        db.limpar_scpc_expirado(AUTOR,dias)
    except (ValueError,ErroValidacao) as e: st.error(str(e)); return
    except Exception: st.error('NÃO FOI POSSÍVEL PREPARAR O HISTÓRICO DE CONSULTAS.'); return
    st.caption(f'RETENÇÃO: {dias} DIAS. CONSULTE SOMENTE QUANDO AUTORIZADO PARA A FINALIDADE DA LOCAÇÃO.')
    rows=db.read('SELECT id,nome,cpf,ativo FROM clientes ORDER BY nome')
    prefill=st.session_state.pop('scpc_prefill',None)
    if prefill is not None:
        st.session_state.scpc_busca=''
        st.session_state.scpc_cliente=prefill
    termo=st.text_input('LOCALIZAR LOCATÁRIO POR NOME OU CPF',key='scpc_busca')
    clientes=busca(rows,termo,['nome','cpf']); mapa={r['id']:r for r in clientes}
    if not clientes: st.info('NENHUM LOCATÁRIO LOCALIZADO.'); return
    if st.session_state.get('scpc_cliente') not in mapa: st.session_state.scpc_cliente=None
    cid=st.selectbox('SELECIONE O LOCATÁRIO',list(mapa),index=None,format_func=lambda x:f"{mapa[x]['nome']} — {mapa[x]['cpf']}",key='scpc_cliente')
    if cid not in mapa: return
    cli=mapa[cid]
    try: cpf=validar_cpf(cli['cpf'])
    except ValueError: st.info('A CONSULTA SCPC ESTÁ DISPONÍVEL APENAS PARA CPF VÁLIDO. CONFIRA O CADASTRO.'); return
    st.subheader('NOVA CONSULTA SCPC')
    st.caption('A CONSULTA PODE SER COBRADA MESMO QUANDO NADA CONSTA. CONFIRA A TARIFA E A PERMISSÃO DA SUA CONTA GETBYTE.')
    configured=bool(chave_getbyte())
    if not configured: st.warning('GETBYTE_API_KEY NÃO CONFIGURADA. O HISTÓRICO CONTINUA DISPONÍVEL.')
    if not cli['ativo']: st.info('LOCATÁRIO INATIVO: APENAS HISTÓRICO DISPONÍVEL.')
    try: historico=db.historico_scpc(AUTOR,cid,cpf,dias)
    except (ValueError,ErroValidacao) as e: st.error(str(e)); return
    except Exception: st.error('NÃO FOI POSSÍVEL CARREGAR O HISTÓRICO.'); return
    recente=bool(historico and historico[0]['criado_em']>int(time.time())-3600)
    if recente: st.info('JÁ EXISTE CONSULTA OU TENTATIVA NOS ÚLTIMOS 60 MINUTOS. USE O HISTÓRICO.')
    with st.form(f'scpc_request_{cid}_{cpf}_{st.session_state.get("scpc_rev",0)}',clear_on_submit=True):
        confirmado=st.checkbox('CONFIRMO A FINALIDADE AUTORIZADA, A PERMISSÃO DE ARMAZENAMENTO E A COBRANÇA DESTA CONSULTA.')
        ok=st.form_submit_button('CONSULTAR SCPC / BOA VISTA',type='primary',disabled=not configured or not cli['ativo'] or recente,width='stretch')
    if ok:
        if not confirmado: st.warning('CONFIRME AS CONDIÇÕES PARA CONSULTAR.')
        else:
            try:
                with st.spinner('CONSULTANDO BOA VISTA / SCPC...'):
                    id_=executar_scpc(db,AUTOR,cid,cpf,chave_getbyte(),dias)
                st.session_state.scpc_ultima=id_
                st.session_state.flash='CONSULTA SCPC REALIZADA E REGISTRADA NO HISTÓRICO.'
            except (ValueError,ErroValidacao) as e: st.session_state.scpc_notice=str(e)
            except Exception: st.session_state.scpc_notice='NÃO FOI POSSÍVEL CONFIRMAR A CONSULTA. CONFIRA O HISTÓRICO E O PAINEL GETBYTE ANTES DE REPETIR.'
            st.session_state.scpc_rev=st.session_state.get('scpc_rev',0)+1
            st.rerun()
    if notice:=st.session_state.pop('scpc_notice',None): st.warning(notice)
    st.divider(); st.subheader('HISTÓRICO DE CONSULTAS')
    if not historico: st.info('NENHUMA CONSULTA REGISTRADA PARA ESTE CPF.'); return
    def situacao(r):
        if r['estado']=='CONCLUIDA':
            v=json.loads(r['resultado']).get('situacao')
            return {'consta':'COM RESTRIÇÕES','nada_consta':'NADA CONSTA','nao_informado':'NÃO INFORMADO'}.get(v,'NÃO INFORMADO')
        return r['estado']
    tabela([{'CONSULTA':r['id'],'DATA':_scpc_data(r['criado_em']),'SITUAÇÃO':situacao(r),'REGISTRADA POR':r['usuario']} for r in historico])
    idmap={r['id']:r for r in historico}
    latest=st.session_state.pop('scpc_ultima',None)
    chave=f'scpc_hist_{cid}_{cpf}_{st.session_state.get("scpc_rev",0)}'
    if latest in idmap: st.session_state[chave]=latest
    sel=st.selectbox('CONSULTA PARA VISUALIZAR',list(idmap),format_func=lambda i:f"{_scpc_data(idmap[i]['criado_em'])} — {situacao(idmap[i])}",key=chave)
    r=idmap[sel]
    st.caption('REGISTRO EXPIRA EM: '+_scpc_data(r['expira_em']))
    if r['estado']=='CONCLUIDA': _scpc_resultado(r,cli)
    else: st.warning(r.get('mensagem') or 'RESULTADO NÃO GRAVADO. CONFIRA O PAINEL GETBYTE ANTES DE REPETIR.')
    if r['criado_em']<=int(time.time())-3600:
        with st.expander('EXCLUIR REGISTRO DO HISTÓRICO'):
            confirma=st.checkbox('CONFIRMO A EXCLUSÃO DESTE REGISTRO.',key='scpc_del_conf_'+str(sel))
            if st.button('EXCLUIR CONSULTA',key='scpc_del_'+str(sel),disabled=not confirma):
                op(lambda:db.excluir_scpc(AUTOR,sel,cid,cpf),'CONSULTA EXCLUÍDA DO HISTÓRICO.')


def locacao_desc(r): return f"#{r['numero_contrato']:06d} — {r['cliente']} — {r['placa']} ({r['status']})"


def locacoes_page():
    header('CONTRATOS DE LOCAÇÃO','LOCAÇÕES SEMANAIS, PRORROGAÇÕES E DEVOLUÇÕES.')
    rows=db.locacoes()
    t1,t2,t3=st.tabs(['CONSULTAR CONTRATOS','NOVA LOCAÇÃO','GERENCIAR CONTRATO'])
    with t1:
        a,b=st.columns(2); termo=a.text_input('PESQUISAR POR NÚMERO DO CONTRATO, NOME, PLACA OU CPF/CNPJ',key='loc_busca'); sit=b.selectbox('SITUAÇÃO',['TODAS','ATIVA','ENCERRADA','CANCELADA'],key='loc_sit')
        tabela(locacoes_tab([r for r in busca(rows,termo,['cliente','cpf','placa','numero_contrato']) if sit=='TODAS' or r['status']==sit]))
    with t2:
        clientes=db.read('SELECT * FROM clientes WHERE ativo=1 ORDER BY nome'); motos=[m for m in db.frota() if m['situacao']=='DISPONÍVEL']
        if not clientes or not motos:
            st.info('É NECESSÁRIO TER PELO MENOS UM LOCATÁRIO ATIVO E UM VEÍCULO DISPONÍVEL.')
        else:
            a,b=st.columns(2)
            with a: cli=select_reg('LOCATÁRIO *',clientes,lambda r:f"{r['nome']} — {r['cpf']}",'loc_cliente')
            with b: moto=select_reg('VEÍCULO DISPONÍVEL *',motos,lambda r:f"{r['placa']} — {r['tipo_veiculo']} — {r['marca']} {r['modelo']}",'loc_moto')
            if cli['validade_cnh'] and cli['validade_cnh']<str(hoje()): st.warning('ATENÇÃO: A VALIDADE DA CNH INFORMADA ESTÁ VENCIDA.')
            if moto['tipo_veiculo']=='CARRO':
                st.info('LOCAÇÃO DE CARRO: REGISTRO OPERACIONAL E COBRANÇAS SEMANAIS. UTILIZE UM CONTRATO PRÓPRIO ASSINADO FORA DO SISTEMA; O MODELO ATUAL É EXCLUSIVO PARA MOTOS.')
                with st.form('nova_loc_carro_'+str(moto['id'])):
                    a,b,c=st.columns(3)
                    inicio=a.date_input('DATA DE RETIRADA *',value=hoje(),max_value=hoje(),format='DD/MM/YYYY')
                    venc=b.date_input('1º VENCIMENTO *',value=hoje()+dt.timedelta(days=7),format='DD/MM/YYYY')
                    qtd=c.number_input('QUANTIDADE DE SEMANAS',min_value=1,max_value=400,value=12,step=1)
                    a,b,c=st.columns(3)
                    valor=a.number_input('VALOR SEMANAL (R$) *',min_value=0.0,value=0.0,step=10.0,format='%.2f')
                    caucao=b.number_input('CAUÇÃO (R$)',min_value=0.0,value=0.0,step=10.0,format='%.2f')
                    km=c.number_input('KM NA RETIRADA *',min_value=moto['km'],max_value=MAX_KM,value=moto['km'],step=1)
                    obs=st.text_area('OBSERVAÇÕES INTERNAS / REFERÊNCIA DO CONTRATO EXTERNO')
                    salvar=st.form_submit_button('REGISTRAR LOCAÇÃO DO CARRO',type='primary',width='stretch')
                if salvar:
                    op(lambda:db.criar_locacao(AUTOR,cli['id'],moto['id'],inicio,None,'SEMANAL',centavos(valor),centavos(caucao),venc,qtd,km,obs),'LOCAÇÃO DO CARRO REGISTRADA E PARCELAS GERADAS.')
            else:
                tipo=st.radio('TIPO DE CONTRATO *',TIPOS,horizontal=True,key='loc_tipo_v2')
                promessa=tipo==PROMESSA
                a,b,c=st.columns(3)
                inicio=a.date_input('DATA DE RETIRADA *',value=hoje(),max_value=hoje(),format='DD/MM/YYYY',key='inicio_v2')
                prazo=b.number_input('PRAZO MÍNIMO (MESES)' if promessa else 'PRAZO MÍNIMO (SEMANAS)',min_value=36 if promessa else 12,max_value=84 if promessa else 400,value=36 if promessa else 12,step=1,key='prazo_'+('meses' if promessa else 'semanas'))
                venc=c.date_input('1º VENCIMENTO *',value=inicio+dt.timedelta(days=7),min_value=inicio,max_value=inicio+dt.timedelta(days=7),format='DD/MM/YYYY',key='venc_'+str(inicio))
                fim_minimo=prazo_final(inicio,tipo,prazo)
                vencs=vencimentos_periodo(inicio,venc,fim_minimo)
                a,b,c=st.columns(3)
                a.metric('FIM DO PRAZO MÍNIMO',br(fim_minimo)); b.metric('PARCELAS SEMANAIS A GERAR',len(vencs)); c.metric('ÚLTIMO VENCIMENTO',br(vencs[-1]))
                if promessa and vencs[-1]<fim_minimo:
                    st.caption('PRAZO EM MESES CALENDÁRIO; GERAMOS OS VENCIMENTOS SEMANAIS DENTRO DO PERÍODO. EVENTUAL FRAÇÃO FINAL NÃO É COBRADA AUTOMATICAMENTE.')
                if not cli.get('endereco'):
                    st.warning('PREENCHA O ENDEREÇO COMPLETO DESTE LOCATÁRIO EM LOCATÁRIOS → EDITAR LOCATÁRIO ANTES DE EMITIR.')
                if not moto.get('chassi') or not moto.get('cor'):
                    st.warning('PREENCHA CHASSI E COR DESTA MOTO EM FROTA → EDITAR VEÍCULO ANTES DE EMITIR.')
                tem_fiador=st.checkbox('INCLUIR FIADOR (OPCIONAL)',value=False,key='tem_fiador_v2')
                with st.form('nova_loc_v2_'+str(moto['id'])+('_promessa' if promessa else '_convencional'),clear_on_submit=False):
                    st.subheader('VALORES DA LOCAÇÃO')
                    a,b,c=st.columns(3)
                    valor=a.number_input('VALOR SEMANAL (R$) *',min_value=0.0,value=0.0,step=10.0,format='%.2f')
                    caucao=b.number_input('CAUÇÃO (R$)',min_value=0.0,value=0.0,step=10.0,format='%.2f')
                    km=c.number_input('KM NA RETIRADA *',min_value=moto['km'],value=moto['km'],step=1)
                    residual=st.number_input('VALOR RESIDUAL PARA COMPRA DA MOTO (R$)',min_value=0.0,value=0.0,step=10.0,format='%.2f') if promessa else 0.0
                    st.subheader('DADOS DO CONTRATO')
                    st.write('**LOCADOR:** '+RAZAO_SOCIAL+' | CNPJ '+CNPJ)
                    st.caption(ENDERECO_PADRAO+' • CIDADE E FORO: '+CIDADE_PADRAO)
                    a,b=st.columns(2)
                    representante=a.text_input('REPRESENTANTE DA LOCADORA (OPCIONAL)'); pix=b.text_input('CHAVE PIX PARA PAGAMENTO (OPCIONAL)')
                    a,b=st.columns(2); area=a.text_input('ÁREA AUTORIZADA PARA CIRCULAÇÃO',value=CIDADE_PADRAO); data_contrato=b.date_input('DATA DO CONTRATO',value=hoje(),max_value=hoje(),format='DD/MM/YYYY')
                    fiador=None
                    if tem_fiador:
                        st.subheader('DADOS DO FIADOR')
                        a,b=st.columns([2,1]); f_nome=a.text_input('NOME COMPLETO DO FIADOR *'); f_cpf=b.text_input('CPF DO FIADOR *')
                        a,b,c,d=st.columns(4); f_rg=a.text_input('RG DO FIADOR'); f_nac=b.text_input('NACIONALIDADE DO FIADOR'); f_civil=c.text_input('ESTADO CIVIL DO FIADOR'); f_prof=d.text_input('PROFISSÃO DO FIADOR')
                        f_end=st.text_input('ENDEREÇO COMPLETO DO FIADOR *'); a,b=st.columns(2); f_tel=a.text_input('TELEFONE DO FIADOR'); f_email=b.text_input('E-MAIL DO FIADOR')
                        fiador=dict(nome=f_nome,cpf=f_cpf,rg=f_rg,nacionalidade=f_nac,estado_civil=f_civil,profissao=f_prof,endereco=f_end,telefone=f_tel,email=f_email)
                    encargos={}
                    with st.expander('MULTAS, JUROS E DEMAIS VALORES DO CONTRATO — EDITÁVEIS',expanded=False):
                        st.caption('OS VALORES ABAIXO SÃO SUGESTÕES DO MODELO ENVIADO; PODEM SER ALTERADOS A CADA CONTRATAÇÃO. NÃO SÃO LANÇADOS AUTOMATICAMENTE NO FINANCEIRO.')
                        cols=st.columns(2)
                        for i,(k,(label,default)) in enumerate(ENCARGOS.items()):
                            if k=='rescisao_pct':
                                encargos[k]=cols[i%2].number_input(label,min_value=0,max_value=100,value=int(default),step=1,key='enc_'+k)
                            else:
                                encargos[k]=centavos(cols[i%2].number_input(label,min_value=0.0,value=default/100,step=1.0,format='%.2f',key='enc_'+k))
                    obs=st.text_area('OBSERVAÇÕES INTERNAS')
                    st.caption('O PDF SERÁ GERADO COM OS DADOS DESTA CONTRATAÇÃO. A ASSINATURA DIGITAL VIA AUTENTIQUE SERÁ INTEGRADA POSTERIORMENTE.')
                    salvar=st.form_submit_button('REGISTRAR LOCAÇÃO E GERAR CONTRATO',type='primary',width='stretch')
                if salvar:
                    dados_contrato=dict(tipo=tipo,prazo=prazo,valor_residual=centavos(residual),endereco_locador=ENDERECO_PADRAO,cidade=CIDADE_PADRAO,area_autorizada=area,representante=representante,pix=pix,data_contrato=str(data_contrato),fiador=fiador,encargos=encargos)
                    op(lambda:db.criar_locacao(AUTOR,cli['id'],moto['id'],inicio,None,'SEMANAL',centavos(valor),centavos(caucao),venc,len(vencs),km,obs,contrato=dados_contrato),'LOCAÇÃO REGISTRADA, PARCELAS GERADAS E CONTRATO DISPONÍVEL EM GERENCIAR CONTRATO.')
    with t3:
        r=select_reg('SELECIONE O CONTRATO',rows,locacao_desc,'gerenciar_loc')
        if not r: st.info('NENHUM CONTRATO CADASTRADO.')
        else:
            ps=[p for p in db.parcelas() if p['locacao_id']==r['id']]
            st.subheader(locacao_desc(r)); a,b,c=st.columns(3); a.metric('VALOR SEMANAL',moeda(r['valor'])); b.metric('CAUÇÃO PREVISTA',moeda(r['caucao'])); c.metric('RETIRADA',br(r['inicio']))
            if r.get('contrato_json'):
                snap=json.loads(r['contrato_json'])
                st.write('**TIPO DE CONTRATO:** '+snap['tipo']+'  |  **PRAZO MÍNIMO ATÉ:** '+br(snap['fim_minimo']))
                if snap['tipo']==PROMESSA: st.write('**VALOR RESIDUAL:** '+moeda(snap['valor_residual']))
                st.download_button('GERAR CONTRATO COMPLETO (PDF)',gerar_contrato_pdf(snap,r['numero_contrato']),file_name=f'contrato_supera_{r["numero_contrato"]:06d}.pdf',mime='application/pdf',key='contrato_v2_pdf',type='primary',width='stretch')
                st.caption('DOCUMENTO PRESERVADO CONFORME OS DADOS DA EMISSÃO. PENDENTE DE ASSINATURA DIGITAL.')
            else:
                st.info('LOCAÇÃO SEM MODELO DE CONTRATO PDF VINCULADO. A FICHA OPERACIONAL CONTINUA DISPONÍVEL; UTILIZE O CONTRATO PRÓPRIO ASSINADO.')
            st.write(f"VEÍCULO: **{r['marca']} {r['modelo']}**  |  KM DE SAÍDA: **{r['km_saida']:,}**".replace(',','.'))
            if r['observacoes']: st.write('OBSERVAÇÕES: '+r['observacoes'])
            if ADMIN:
                tabela(parcelas_tab(ps))
            else:
                tabela([{'PARCELA':p['numero'],'VENCIMENTO':br(p['vencimento']),'VALOR PREVISTO':moeda(p['valor']),'CANCELADA':'SIM' if p['cancelada'] else 'NÃO'} for p in ps])
            dados=[{'CAMPO':k,'INFORMAÇÃO':v} for k,v in [('CONTRATO',f"#{r['numero_contrato']:06d}"),('LOCATÁRIO',r['cliente']),('CPF/CNPJ',r['cpf']),('TELEFONE',r['telefone']),('VEÍCULO',f"{r['marca']} {r['modelo']} — {r['placa']}"),('DATA DE RETIRADA',br(r['inicio'])),('PREVISÃO DE DEVOLUÇÃO',br(r['previsao_fim'])),('VALOR SEMANAL',moeda(r['valor'])),('1º VENCIMENTO',br(r['vencimento_inicial'])),('CAUÇÃO PREVISTA',moeda(r['caucao'])),('KM DE SAÍDA',r['km_saida']),('SITUAÇÃO',r['status']),('OBSERVAÇÕES',r['observacoes'])]]
            st.download_button('GERAR FICHA DE LOCAÇÃO (PDF)',pdf_tabela(EMPRESA,'FICHA DE LOCAÇÃO — CONTROLE OPERACIONAL',['CAMPO','INFORMAÇÃO'],dados,nota='DOCUMENTO DE CONTROLE INTERNO. NÃO SUBSTITUI UM CONTRATO JURÍDICO ASSINADO.'),file_name=f'locacao_{r["numero_contrato"]:06d}.pdf',mime='application/pdf',key='ficha_loc')
            if r['status']=='ATIVA':
                st.divider(); a,b=st.columns(2)
                with a:
                    with st.form('prorroga_'+str(r['id'])):
                        st.subheader('PRORROGAR LOCAÇÃO')
                        qtd=st.number_input('SEMANAS ADICIONAIS',1,400,4,1); pr=st.form_submit_button('GERAR NOVAS PARCELAS',type='primary',width='stretch')
                    if pr: op(lambda:db.estender(AUTOR,r['id'],qtd),'LOCAÇÃO PRORROGADA COM SUCESSO.')
                with b:
                    m=next(m for m in db.frota() if m['id']==r['moto_id'])
                    with st.form('encerra_'+str(r['id'])):
                        st.subheader('REGISTRAR DEVOLUÇÃO')
                        fim=st.date_input('DATA DA DEVOLUÇÃO',value=hoje(),format='DD/MM/YYYY'); km=st.number_input('KM DE DEVOLUÇÃO',min_value=m['km'],value=m['km'],step=1); cancel=st.checkbox('CANCELAR PARCELAS FUTURAS SEM PAGAMENTO',value=True)
                        confirmar=st.checkbox('CONFIRMO A DEVOLUÇÃO ANTECIPADA, CASO OCORRA ANTES DO PRAZO MÍNIMO',value=False) if r.get('prazo_minimo_fim') else False
                        enc=st.form_submit_button('ENCERRAR LOCAÇÃO',type='primary',width='stretch')
                    if enc: op(lambda:db.encerrar(AUTOR,r['id'],fim,km,cancel,confirmar),'LOCAÇÃO ENCERRADA. FROTA ATUALIZADA.')
                if ADMIN:
                    with st.expander('CANCELAR LOCAÇÃO'):
                        confirma=st.checkbox('CONFIRMO O CANCELAMENTO DESTE CONTRATO.',key='cancel_conf_'+str(r['id']))
                        if st.button('CANCELAR CONTRATO',disabled=not confirma): op(lambda:db.cancelar_locacao(AUTOR,r['id']),'CONTRATO CANCELADO E PARCELAS CANCELADAS.')


def financeiro_page():
    header('FINANCEIRO','LOCAÇÕES E DESPESAS REPASSADAS: COBRANÇAS, RECEBIMENTOS E INADIMPLÊNCIA.')
    p=db.parcelas(); g=db.pagamentos(); m=db.manutencoes(); gm=db.pagamentos_manutencao()
    a,b,c=st.columns(3); a.metric('TOTAL A RECEBER',moeda(sum(r['saldo'] for r in p)+sum(r['saldo'] for r in m))); b.metric('EM ATRASO',moeda(sum(r['saldo'] for r in p if r['situacao']=='VENCIDA')+sum(r['saldo'] for r in m if r['situacao_cobranca']=='VENCIDA'))); c.metric('TOTAL RECEBIDO',moeda(sum(r['valor'] for r in g+gm if not r['estornado'])))
    t1,t2,t3,t4=st.tabs(['PARCELAS E DÉBITOS','REGISTRAR RECEBIMENTO','RECEBIMENTOS E ESTORNOS','COBRANÇAS DE MANUTENÇÃO'])
    with t1:
        a,b=st.columns(2); termo=a.text_input('PESQUISAR POR CONTRATO, CPF/CNPJ, LOCATÁRIO OU PLACA',key='busca_fin'); sit=b.selectbox('SITUAÇÃO',['TODAS','A VENCER','VENCIDA','PARCIAL','PAGA','CANCELADA'])
        a,b=st.columns(2); ini=a.date_input('VENCIMENTO INICIAL',value=None,format='DD/MM/YYYY'); fim=b.date_input('VENCIMENTO FINAL',value=None,format='DD/MM/YYYY')
        arr=[r for r in busca(p,termo,['cpf','cliente','placa','numero_contrato']) if (sit=='TODAS' or r['situacao']==sit) and (not ini or r['vencimento']>=str(ini)) and (not fim or r['vencimento']<=str(fim))]; tabela(parcelas_tab(arr))
    with t2:
        termo=st.text_input('LOCALIZAR DÉBITO POR CONTRATO, CPF/CNPJ OU PLACA',key='busca_baixa'); aberto=[r for r in busca(p,termo,['cpf','cliente','placa','numero_contrato']) if r['saldo']>0]
        r=select_reg('PARCELA EM ABERTO',aberto,lambda r:f"#{r['numero_contrato']:06d} | {r['cliente']} | {r['placa']} | PARC. {r['numero']} | {br(r['vencimento'])} | SALDO {moeda(r['saldo'])}",'baixa_parcela')
        if r:
            a,b,c=st.columns(3); a.metric('VALOR DA PARCELA',moeda(r['valor'])); b.metric('JÁ RECEBIDO',moeda(r['recebido'])); c.metric('SALDO',moeda(r['saldo']))
            with st.form('recebe_'+str(r['id']),clear_on_submit=True):
                a,b,c=st.columns(3); val=a.number_input('VALOR RECEBIDO (R$)',min_value=0.01,max_value=r['saldo']/100,value=r['saldo']/100,step=0.01,format='%.2f'); data=b.date_input('DATA DO RECEBIMENTO',value=hoje(),max_value=hoje(),format='DD/MM/YYYY'); forma=c.selectbox('FORMA DE PAGAMENTO',['PIX','DINHEIRO','TRANSFERÊNCIA','CARTÃO','BOLETO','OUTROS']); obs=st.text_area('OBSERVAÇÕES'); salvar=st.form_submit_button('REGISTRAR BAIXA',type='primary',width='stretch')
            if salvar: op(lambda:db.receber(AUTOR,r['id'],data,centavos(val),forma,obs),'RECEBIMENTO REGISTRADO COM SUCESSO.')
        else: st.info('NENHUM SALDO EM ABERTO ENCONTRADO.')
    with t3:
        termo=st.text_input('PESQUISAR RECEBIMENTOS',key='busca_pg'); arr=busca(g,termo,['cliente','cpf','placa','numero_contrato']); tabela(pag_tab(arr))
        r=select_reg('SELECIONE UM RECEBIMENTO',[r for r in arr if not r['estornado']],lambda r:f"{r['id']} — CONTRATO #{r['numero_contrato']:06d} — {r['cliente']} — {br(r['data'])} — {moeda(r['valor'])}",'pg_sel')
        if r:
            rec=[{'CAMPO':k,'INFORMAÇÃO':v} for k,v in [('COMPROVANTE',r['id']),('LOCATÁRIO',r['cliente']),('PLACA',r['placa']),('CONTRATO',f"{r['numero_contrato']:06d}"),('PARCELA',r['numero']),('DATA',br(r['data'])),('VALOR RECEBIDO',moeda(r['valor'])),('FORMA',r['forma'])]]
            st.download_button('GERAR RECIBO DE PAGAMENTO (PDF)',pdf_tabela(EMPRESA,'RECIBO DE PAGAMENTO',['CAMPO','INFORMAÇÃO'],rec),file_name=f'recibo_{r["id"]}.pdf',mime='application/pdf',key='recibo_pg')
            with st.expander('ESTORNAR RECEBIMENTO'):
                confirma=st.checkbox('CONFIRMO O ESTORNO. O SALDO DA PARCELA SERÁ RESTABELECIDO.',key='est_conf_'+str(r['id']))
                if st.button('ESTORNAR',disabled=not confirma): op(lambda:db.estornar(AUTOR,r['id']),'RECEBIMENTO ESTORNADO COM SUCESSO.')


    with t4:
        financeiro_manutencao(m,gm)


def financeiro_manutencao(rows,pagamentos):
    st.subheader('COBRANÇAS DE MANUTENÇÃO')
    st.caption('PAGAMENTOS DAS DESPESAS REPASSADAS AO LOCATÁRIO, INDEPENDENTES DAS PARCELAS DO ALUGUEL.')
    a,b=st.columns(2)
    termo=a.text_input('PESQUISAR POR PLACA, CPF/CNPJ, LOCATÁRIO OU CONTRATO',key='busca_fin_manut')
    sit=b.selectbox('SITUAÇÃO DA COBRANÇA',['TODAS','A VENCER','VENCIDA','PARCIAL','PAGA'],key='sit_fin_manut')
    arr=busca([r for r in rows if r['status']=='CONCLUÍDA' and r['locacao_id']],termo,['placa','cliente','cpf','numero_contrato','descricao'])
    tabela(manut_tab([r for r in arr if sit=='TODAS' or r['situacao_cobranca']==sit]),COLUNAS_COBRANCAS)
    st.subheader('REGISTRAR RECEBIMENTO DE MANUTENÇÃO')
    r=select_reg('DESPESA EM ABERTO',[r for r in arr if r['saldo']>0],lambda r:f"ORDEM #{r['id']} | {r['placa']} | {r['cliente']} | {r['descricao']} | SALDO {moeda(r['saldo'])}",'baixa_manut')
    if r:
        a,b,c=st.columns(3)
        a.metric('VALOR DA COBRANÇA',moeda(r['valor_venda'])); b.metric('JÁ RECEBIDO',moeda(r['recebido'])); c.metric('SALDO DA COBRANÇA',moeda(r['saldo']))
        with st.form('recebe_manut_'+str(r['id']),clear_on_submit=True):
            a,b,c=st.columns(3)
            val=a.number_input('VALOR RECEBIDO DA MANUTENÇÃO (R$)',min_value=0.01,max_value=r['saldo']/100,value=r['saldo']/100,step=0.01,format='%.2f')
            data=b.date_input('DATA DO RECEBIMENTO DA MANUTENÇÃO',value=hoje(),min_value=datas(r['fechamento']),max_value=hoje(),format='DD/MM/YYYY')
            forma=c.selectbox('FORMA DE PAGAMENTO DA MANUTENÇÃO',['PIX','DINHEIRO','TRANSFERÊNCIA','CARTÃO','BOLETO','OUTROS'])
            obs=st.text_area('OBSERVAÇÕES DO RECEBIMENTO')
            salvar=st.form_submit_button('REGISTRAR BAIXA DA MANUTENÇÃO',type='primary',width='stretch')
        if salvar: op(lambda:db.receber_manutencao(AUTOR,r['id'],data,centavos(val),forma,obs),'RECEBIMENTO DE MANUTENÇÃO REGISTRADO COM SUCESSO.')
    else: st.info('NENHUMA COBRANÇA DE MANUTENÇÃO EM ABERTO ENCONTRADA.')
    st.divider()
    st.subheader('HISTÓRICO DE RECEBIMENTOS DE MANUTENÇÃO')
    hist=busca(pagamentos,termo,['placa','cliente','cpf','numero_contrato','descricao'])
    tabela(pag_manut_tab(hist),COLUNAS_PAG_MANUT)
    pg=select_reg('RECEBIMENTO DE MANUTENÇÃO',[r for r in hist if not r['estornado']],lambda r:f"M-{r['id']} | #{r['numero_contrato']:06d} | {r['cliente']} | {br(r['data'])} | {moeda(r['valor'])}",'pg_manut_sel')
    if pg:
        rec=[{'CAMPO':k,'INFORMAÇÃO':v} for k,v in [('COMPROVANTE',f"M-{pg['id']}"),('LOCATÁRIO',pg['cliente']),('PLACA',pg['placa']),('CONTRATO',f"{pg['numero_contrato']:06d}"),('ORDEM DE MANUTENÇÃO',pg['manutencao_id']),('DATA',br(pg['data'])),('VALOR RECEBIDO',moeda(pg['valor'])),('FORMA',pg['forma'])]]
        st.download_button('GERAR RECIBO DE MANUTENÇÃO (PDF)',pdf_tabela(EMPRESA,'RECIBO DE PAGAMENTO DE MANUTENÇÃO',['CAMPO','INFORMAÇÃO'],rec),file_name=f"recibo_manutencao_{pg['id']}.pdf",mime='application/pdf',key='recibo_manut')
        with st.expander('ESTORNAR RECEBIMENTO DE MANUTENÇÃO'):
            confirma=st.checkbox('CONFIRMO O ESTORNO DA MANUTENÇÃO. O SALDO DA COBRANÇA SERÁ RESTABELECIDO.',key='est_manut_conf_'+str(pg['id']))
            if st.button('ESTORNAR RECEBIMENTO DE MANUTENÇÃO',disabled=not confirma,key='estornar_manut'): op(lambda:db.estornar_manutencao(AUTOR,pg['id']),'RECEBIMENTO DE MANUTENÇÃO ESTORNADO.')


def campos_repasse(moto_id,abertura,locs,custo,prefixo,r=None):
    r=r or {}
    responsavel=st.radio('RESPONSÁVEL PELA DESPESA',['LOCADORA','LOCATÁRIO'],index=1 if r.get('locacao_id') else 0,horizontal=True,key=prefixo+'responsavel')
    if responsavel=='LOCADORA':
        return None,0,None,True
    elegiveis={l['id']:l for l in locs if l['moto_id']==moto_id and l['status']!='CANCELADA' and l['inicio']<=str(abertura)}
    if not elegiveis:
        st.warning('NÃO HÁ CONTRATO VÁLIDO DESTE VEÍCULO PARA VINCULAR A DESPESA. ESCOLHA LOCADORA OU CADASTRE O CONTRATO.')
        return None,0,None,False
    opcoes=[None,*elegiveis]
    inicial=r.get('locacao_id') if r.get('locacao_id') in elegiveis else None
    li=st.selectbox('LOCATÁRIO / CONTRATO RESPONSÁVEL *',opcoes,index=opcoes.index(inicial),format_func=lambda x:'SELECIONE O LOCATÁRIO' if x is None else f"{locacao_desc(elegiveis[x])} | INÍCIO {br(elegiveis[x]['inicio'])} | DEVOLUÇÃO {br(elegiveis[x]['fim']) or '—'}",key=prefixo+'locatario')
    a,b=st.columns(2)
    venda=a.number_input('VALOR DE VENDA AO LOCATÁRIO (R$)',min_value=0.0,max_value=20000000.0,value=r.get('valor_venda',0)/100,step=0.01,format='%.2f',key=prefixo+'venda')
    venc=b.date_input('VENCIMENTO DA COBRANÇA',value=max(abertura,datas(r.get('vencimento_repasse')) or hoje()),min_value=abertura,format='DD/MM/YYYY',key=prefixo+'venc')
    a,b=st.columns(2)
    a.metric('MARGEM BRUTA PREVISTA',moeda(centavos(venda)-centavos(custo)))
    b.metric('VALOR A COBRAR',moeda(centavos(venda)))
    st.caption('O REPASSE SERÁ COBRADO SEPARADAMENTE DO ALUGUEL APÓS A CONCLUSÃO DA MANUTENÇÃO. CONFIRA O CONTRATO RESPONSÁVEL, INCLUSIVE EM DESPESAS APÓS A DEVOLUÇÃO.')
    return li,centavos(venda),venc,li is not None and venda>0


def filtros_manutencao(rows,prefixo):
    a,b,c=st.columns(3)
    termo=a.text_input('PESQUISAR PLACA, LOCATÁRIO OU DESCRIÇÃO',key=prefixo+'busca')
    sit=b.selectbox('SITUAÇÃO DA MANUTENÇÃO',['TODAS','ABERTA','CONCLUÍDA'],key=prefixo+'sit')
    resp=c.selectbox('RESPONSÁVEL',['TODOS','LOCADORA','LOCATÁRIO'],key=prefixo+'resp')
    a,b=st.columns(2)
    cat=a.selectbox('CATEGORIA',['TODAS',*CATEGORIAS_MANUTENCAO],key=prefixo+'cat')
    cob=b.selectbox('SITUAÇÃO DA COBRANÇA',['TODAS','NÃO SE APLICA','AGUARDANDO CONCLUSÃO','A VENCER','VENCIDA','PARCIAL','PAGA'],key=prefixo+'cob')
    return [r for r in busca(rows,termo,['placa','cliente','cpf','descricao','fornecedor','numero_contrato']) if (sit=='TODAS' or r['status']==sit) and (resp=='TODOS' or r['responsavel']==resp) and (cat=='TODAS' or r['categoria']==cat) and (cob=='TODAS' or r['situacao_cobranca']==cob)]


def manutencao_page():
    header('MANUTENÇÃO','DESPESAS, ORDENS DE SERVIÇO, REPASSES E MARGENS DA FROTA.')
    rows=db.manutencoes(); motos=db.frota(); locs=db.locacoes()
    t1,t2,t3,t4=st.tabs(['CONSULTAR DESPESAS','CADASTRAR DESPESA / ORDEM','CONCLUIR MANUTENÇÃO','EDITAR DESPESA / REPASSE'])
    with t1:
        a,b=st.columns(2)
        ini=a.date_input('DATA INICIAL DA DESPESA',value=None,format='DD/MM/YYYY',key='manut_ini')
        fim=b.date_input('DATA FINAL DA DESPESA',value=None,format='DD/MM/YYYY',key='manut_fim')
        if ini and fim and ini>fim:
            st.error('A DATA INICIAL NÃO PODE SER POSTERIOR À DATA FINAL.')
        else:
            arr=filtros_manutencao([r for r in rows if (not ini or r['abertura']>=str(ini)) and (not fim or r['abertura']<=str(fim))],'manut_filtro_')
            metricas_manutencao(arr)
            tabela(manut_tab(arr),COLUNAS_DESPESAS)
            st.download_button('EXPORTAR DESPESAS (CSV)',pd.DataFrame(manut_tab(arr),columns=COLUNAS_DESPESAS).to_csv(index=False,sep=';').encode('utf-8-sig'),file_name='despesas_manutencao.csv',mime='text/csv',key='csv_despesas')
    with t2:
        m=select_reg('VEÍCULO',motos,lambda r:f"{r['placa']} — {r['tipo_veiculo']} — {r['modelo']} / {r['situacao']}",'manut_moto')
        if m:
            prefixo=f'nova_despesa_{m["id"]}_'
            concluida=st.radio('TIPO DE LANÇAMENTO',['DESPESA REALIZADA','ORDEM DE SERVIÇO EM ABERTO'],horizontal=True,key=prefixo+'tipo')=='DESPESA REALIZADA'
            a,b,c=st.columns(3)
            data=a.date_input('DATA DA DESPESA / ABERTURA',value=hoje(),max_value=hoje(),format='DD/MM/YYYY',key=prefixo+'data')
            km=b.number_input('KM DO VEÍCULO',min_value=0 if concluida else m['km'],value=m['km'],step=1,key=prefixo+'km')
            cat=c.selectbox('CATEGORIA DA DESPESA',CATEGORIAS_MANUTENCAO,index=len(CATEGORIAS_MANUTENCAO)-1,key=prefixo+'cat')
            desc=st.text_area('SERVIÇO / DESCRIÇÃO *',key=prefixo+'desc',max_chars=600)
            a,b=st.columns(2)
            forn=a.text_input('OFICINA / PRESTADOR',key=prefixo+'forn')
            custo=b.number_input('VALOR DE CUSTO (R$)' if concluida else 'CUSTO ESTIMADO (R$)',min_value=0.0,max_value=20000000.0,step=0.01,format='%.2f',key=prefixo+'custo')
            li,venda,venc,valido=campos_repasse(m['id'],data,locs,custo,prefixo)
            bloqueia=st.checkbox('BLOQUEAR VEÍCULO PARA NOVAS LOCAÇÕES',value=m['situacao']!='ALUGADA',key=prefixo+'bloq') if not concluida else False
            if st.button('SALVAR DESPESA' if concluida else 'ABRIR ORDEM DE SERVIÇO',disabled=not valido,type='primary',width='stretch',key=prefixo+'salvar'):
                def criar():
                    db.abrir_manutencao(AUTOR,m['id'],data,km,desc,forn,centavos(custo),bloqueia,categoria=cat,locacao_id=li,valor_venda=venda,vencimento=venc,concluir=concluida)
                    for key in list(st.session_state):
                        if key.startswith(prefixo): st.session_state.pop(key,None)
                op(criar,'DESPESA SALVA COM SUCESSO.' if concluida else 'ORDEM DE SERVIÇO ABERTA COM SUCESSO.')
        else: st.info('CADASTRE UM VEÍCULO PRIMEIRO.')
    with t3:
        r=select_reg('ORDEM ABERTA',[r for r in rows if r['status']=='ABERTA'],lambda r:f"#{r['id']} — {r['placa']} — {r['descricao']}",'fecha_manut')
        if r:
            if r['locacao_id']: st.info(f"REPASSE AO LOCATÁRIO {r['cliente']}: {moeda(r['valor_venda'])}. A COBRANÇA FICARÁ DISPONÍVEL NO FINANCEIRO AO CONCLUIR.")
            with st.form('fecha_form_'+str(r['id'])):
                a,b=st.columns(2); data=a.date_input('DATA DA CONCLUSÃO',value=hoje(),min_value=datas(r['abertura']),max_value=hoje(),format='DD/MM/YYYY'); custo=b.number_input('CUSTO FINAL (R$)',min_value=0.0,value=r['custo']/100,step=0.01,format='%.2f'); salvar=st.form_submit_button('CONCLUIR ORDEM DE SERVIÇO',type='primary',width='stretch')
            if salvar: op(lambda:db.fechar_manutencao(AUTOR,r['id'],data,centavos(custo)),'MANUTENÇÃO CONCLUÍDA. FROTA ATUALIZADA.')
        else: st.info('NENHUMA ORDEM DE SERVIÇO ABERTA.')
    with t4:
        termo=st.text_input('LOCALIZAR DESPESA PARA EDIÇÃO',key='edit_manut_busca')
        r=select_reg('DESPESA / ORDEM',busca(rows,termo,['placa','cliente','descricao','numero_contrato']),lambda x:f"#{x['id']} | {x['placa']} | {x['descricao']} | {br(x['abertura'])}",'editar_manut_sel')
        if r:
            prefixo=f'edit_despesa_{r["id"]}_'
            if r['recebido']: st.info('HÁ RECEBIMENTOS ATIVOS. PARA ALTERAR O LOCATÁRIO OU O VALOR DE VENDA, ESTORNE-OS PRIMEIRO NO FINANCEIRO.')
            a,b=st.columns(2)
            cat=a.selectbox('CATEGORIA PARA EDIÇÃO',CATEGORIAS_MANUTENCAO,index=CATEGORIAS_MANUTENCAO.index(r['categoria']),key=prefixo+'cat')
            custo=b.number_input('CUSTO ATUALIZADO (R$)',min_value=0.0,max_value=max(20000000.0,r['custo']/100),value=r['custo']/100,step=0.01,format='%.2f',key=prefixo+'custo')
            desc=st.text_area('DESCRIÇÃO DA DESPESA',value=r['descricao'],key=prefixo+'desc')
            forn=st.text_input('FORNECEDOR DA DESPESA',value=r['fornecedor'] or '',key=prefixo+'forn')
            li,venda,venc,valido=campos_repasse(r['moto_id'],datas(r['abertura']),locs,custo,prefixo,r)
            if st.button('SALVAR ALTERAÇÕES DA DESPESA',disabled=not valido,type='primary',width='stretch',key=prefixo+'salvar'):
                op(lambda:db.editar_despesa_manutencao(AUTOR,r['id'],centavos(custo),cat,desc,forn,li,venda,venc),'DESPESA ATUALIZADA COM SUCESSO.')
        else: st.info('NENHUMA DESPESA ENCONTRADA.')


def multas_page():
    header('MULTAS','INFRAÇÕES, RESPONSÁVEIS, PAGAMENTOS E REEMBOLSOS.')
    rows=db.multas(); motos=db.frota(); locs=db.locacoes()
    t1,t2,t3=st.tabs(['CONSULTAR MULTAS','CADASTRAR MULTA','ATUALIZAR PAGAMENTO'])
    with t1:
        termo=st.text_input('PESQUISAR POR PLACA, PROTOCOLO, LOCATÁRIO OU CONTRATO',key='busca_multas'); tabela(multa_tab(busca(rows,termo,['placa','protocolo','cliente','numero_contrato'])))
    with t2:
        m=select_reg('VEÍCULO',motos,lambda r:f"{r['placa']} — {r['modelo']}",'multa_moto')
        if m:
            locmap={l['id']:l for l in locs if l['moto_id']==m['id'] and l['status']!='CANCELADA'}
            li=st.selectbox('VINCULAR CONTRATO RESPONSÁVEL (OPCIONAL)',[None,*locmap],format_func=lambda x:'NÃO VINCULAR' if x is None else locacao_desc(locmap[x]),key='multa_loc')
            with st.form('multa_'+str(m['id']),clear_on_submit=True):
                a,b,c=st.columns(3); data=a.date_input('DATA DA INFRAÇÃO',value=hoje(),max_value=hoje(),format='DD/MM/YYYY'); venc=b.date_input('VENCIMENTO',value=None,format='DD/MM/YYYY'); valor=c.number_input('VALOR (R$)',min_value=0.0,step=10.0,format='%.2f'); prot=st.text_input('AUTO DE INFRAÇÃO / PROTOCOLO'); desc=st.text_area('DESCRIÇÃO *'); obs=st.text_area('OBSERVAÇÕES'); salvar=st.form_submit_button('SALVAR MULTA',type='primary',width='stretch')
            if salvar: op(lambda:db.criar_multa(AUTOR,m['id'],li,data,venc,prot,desc,centavos(valor),obs))
        else: st.info('CADASTRE UM VEÍCULO PRIMEIRO.')
    with t3:
        r=select_reg('SELECIONE A MULTA',rows,lambda r:f"#{r['id']} — {r['placa']} — {br(r['data_infracao'])} — {moeda(r['valor'])}",'multa_pg')
        if r:
            st.caption('INFORME O TOTAL ACUMULADO PAGO E O TOTAL REEMBOLSADO; A DATA REFERE-SE AO TOTAL REGISTRADO.')
            with st.form('multa_pg_'+str(r['id'])):
                a,b=st.columns(2); pago=a.number_input('TOTAL PAGO PELA LOCADORA (R$)',min_value=0.0,value=r['valor_pago']/100,step=10.0,format='%.2f'); dp=b.date_input('DATA DO PAGAMENTO',value=datas(r['data_pagamento']),format='DD/MM/YYYY'); reemb=a.number_input('TOTAL REEMBOLSADO PELO LOCATÁRIO (R$)',min_value=0.0,value=r['reembolso']/100,step=10.0,format='%.2f'); dr=b.date_input('DATA DO REEMBOLSO',value=datas(r['data_reembolso']),format='DD/MM/YYYY'); salvar=st.form_submit_button('SALVAR ATUALIZAÇÃO',type='primary',width='stretch')
            if salvar: op(lambda:db.atualizar_multa(AUTOR,r['id'],centavos(pago),dp,centavos(reemb),dr))
        else: st.info('NENHUMA MULTA CADASTRADA.')


def vistorias_tab(rows):
    return [{'VISTORIA':f"#{r['id']:06d}",'PLACA':r['placa_registro'],'TIPO':r['tipo'],'CONTRATO':f"#{r['numero_contrato']:06d}" if r['numero_contrato'] is not None else '—','DATA':br(r['data']),'HORA':r['hora'],'VEÍCULO':r['moto_registro'],'KM':r['km'],'RESULTADO':r['resultado'],'ANEXOS':r['quantidade_anexos'],'RESPONSÁVEL':r['responsavel']} for r in rows]


def _campos_anexos(prefixo):
    st.caption(f'FOTOS: ATÉ {MAX_FOTO//MB} MB CADA. VÍDEOS: ATÉ {MAX_VIDEO//MB} MB CADA. LIMITE DE {MAX_ARQUIVOS} ARQUIVOS E {MAX_TOTAL//MB} MB POR VISTORIA, INCLUINDO ANEXOS ADICIONADOS DEPOIS.')
    a,b=st.columns(2)
    fotos=a.file_uploader('ANEXAR FOTOS',type=list(FOTO_EXT),accept_multiple_files=True,max_upload_size=MAX_FOTO//MB,key=prefixo+'_fotos')
    videos=b.file_uploader('ANEXAR VÍDEOS',type=list(VIDEO_EXT),accept_multiple_files=True,max_upload_size=MAX_VIDEO//MB,key=prefixo+'_videos')
    return fotos,videos


def _uploads(fotos,videos):
    try: return uploads_para_anexos(fotos,videos)
    except (ValueError,TypeError) as e: raise ErroValidacao(str(e)) from e


def _mostrar_vistoria(r):
    st.subheader(f"VISTORIA Nº {r['id']:06d} — {r['placa_registro']}")
    a,b,c,d=st.columns(4)
    a.metric('TIPO',r['tipo']); b.metric('DATA',br(r['data'])); c.metric('KM',f"{r['km']:,}".replace(',','.')); d.metric('ANEXOS',r['quantidade_anexos'])
    if r['resultado']=='COM AVARIAS': st.warning('RESULTADO: COM AVARIAS')
    elif r['resultado']=='CONFORME': st.success('RESULTADO: CONFORME')
    else: st.info('RESULTADO: PENDENTE DE VERIFICAÇÃO')
    st.write('**VEÍCULO:** '+r['moto_registro']+'  |  **HORÁRIO:** '+r['hora']+'  |  **COMBUSTÍVEL:** '+r['combustivel'])
    st.write('**REGISTRADO POR:** '+r['responsavel']+'  |  **CONTRATO:** '+(f"#{r['numero_contrato']:06d} - {r['locatario_registro']}" if r['locacao_id'] else 'SEM VÍNCULO'))
    if r['placa_atual']!=r['placa_registro']: st.caption('PLACA ATUAL DO VEÍCULO: '+r['placa_atual'])
    check=json.loads(r['checklist']); tabela([{'ITEM':k,'CONDIÇÃO':v} for k,v in check.items()])
    a,b=st.columns(2)
    with a:
        st.markdown('**AVARIAS IDENTIFICADAS**'); st.write(r['avarias'] or 'NENHUMA AVARIA DESCRITA.')
    with b:
        st.markdown('**OBSERVAÇÕES**'); st.write(r['observacoes'] or 'SEM OBSERVAÇÕES.')
    anexos=db.anexos_vistoria(r['id'])
    campos=[('VISTORIA',f"#{r['id']:06d}"),('PLACA',r['placa_registro']),('VEÍCULO',r['moto_registro']),('TIPO',r['tipo']),('DATA / HORA',br(r['data'])+' '+r['hora']),('KM',r['km']),('COMBUSTÍVEL',r['combustivel']),('RESULTADO',r['resultado']),('CONTRATO',f"#{r['numero_contrato']:06d}" if r['locacao_id'] else 'SEM VÍNCULO'),('LOCATÁRIO',r['locatario_registro'] or '-'),('RESPONSÁVEL',r['responsavel']),('AVARIAS',r['avarias'] or '-'),('OBSERVAÇÕES',r['observacoes'] or '-')]
    campos+=list(check.items())
    campos += [(f"ANEXO {i+1} ({a['tipo']})", f"{a['nome']} - {tamanho_mb(a['tamanho'])}") for i,a in enumerate(anexos)]
    pdf=pdf_tabela(EMPRESA,'RELATÓRIO DE VISTORIA Nº '+str(r['id']).zfill(6),['CAMPO / ITEM','INFORMAÇÃO'],[{'CAMPO / ITEM':k,'INFORMAÇÃO':v} for k,v in campos],nota='OS ARQUIVOS DE FOTO E VÍDEO ESTÃO REGISTRADOS NA VISTORIA ONLINE; ESTE PDF LISTA OS ANEXOS, SEM INCORPORÁ-LOS.')
    st.download_button('GERAR RELATÓRIO DA VISTORIA (PDF)',pdf,file_name=f"vistoria_{r['placa_registro']}_{r['id']:06d}.pdf",mime='application/pdf',key='vpdf_'+str(r['id']),on_click='ignore',width='stretch')
    st.divider(); st.subheader('FOTOS E VÍDEOS ANEXADOS')
    if anexos:
        tabela([{'ARQUIVO':a['nome'],'TIPO':a['tipo'],'TAMANHO':tamanho_mb(a['tamanho']),'ANEXADO POR':a['responsavel']} for a in anexos])
        a=select_reg('SELECIONE O ARQUIVO PARA CONSULTAR',anexos,lambda a:f"{a['nome']} — {a['tipo']} — {tamanho_mb(a['tamanho'])}",'v_anexo_sel_'+str(r['id']))
        if a:
            chave=(r['id'],a['id'])
            if st.button('ABRIR ARQUIVO',key='v_abrir_'+str(r['id']),type='primary'):
                st.session_state.vistoria_preview=chave
            if st.session_state.get('vistoria_preview')==chave:
                try:
                    with st.spinner('CARREGANDO ANEXO...'): arquivo=db.obter_anexo_vistoria(r['id'],a['id'])
                    if arquivo['mime'] in ('image/jpeg','image/png','image/webp'):
                        st.image(arquivo['conteudo'],caption=arquivo['nome'],width='stretch')
                    elif arquivo['mime'] in ('video/mp4','video/webm','video/quicktime'):
                        st.video(arquivo['conteudo'],format=arquivo['mime'])
                        st.caption('SE O VÍDEO NÃO REPRODUZIR NESTE NAVEGADOR, BAIXE O ARQUIVO ORIGINAL.')
                    else: st.info('ESTE FORMATO DE FOTO PODE NÃO TER PRÉVIA NO NAVEGADOR. BAIXE O ORIGINAL.')
                    st.download_button('BAIXAR ARQUIVO ORIGINAL',arquivo['conteudo'],file_name=arquivo['nome'],mime=arquivo['mime'],key='v_baixar_'+str(a['id']),on_click='ignore',width='stretch')
                except ErroValidacao as e: st.error(str(e))
                except Exception:
                    traceback.print_exc(); st.error('NÃO FOI POSSÍVEL CARREGAR O ANEXO. TENTE NOVAMENTE.')
    else: st.info('NENHUM ANEXO REGISTRADO NESTA VISTORIA.')
    if len(anexos)<MAX_ARQUIVOS and r['tamanho_anexos']<MAX_TOTAL:
        with st.expander('ADICIONAR MAIS FOTOS OU VÍDEOS',expanded=False):
            st.caption(f"ESPAÇO UTILIZADO NESTA VISTORIA: {tamanho_mb(r['tamanho_anexos'])} DE {MAX_TOTAL//MB} MB; {len(anexos)} DE {MAX_ARQUIVOS} ARQUIVOS.")
            seq=st.session_state.get('v_anexo_seq',0)
            prefixo=f"v_extra_{r['id']}_{seq}"
            with st.form(prefixo,clear_on_submit=False):
                fotos,videos=_campos_anexos(prefixo)
                salvar=st.form_submit_button('SALVAR NOVOS ANEXOS',type='primary',width='stretch')
            if salvar:
                def acrescentar():
                    db.adicionar_anexos_vistoria(AUTOR,r['id'],_uploads(fotos,videos))
                    st.session_state.v_anexo_seq=seq+1
                    st.session_state.vistoria_preview=None
                op(acrescentar,'NOVOS ANEXOS SALVOS COM SUCESSO.')
    else: st.caption('LIMITE DE ARQUIVOS OU DE ESPAÇO DESTA VISTORIA ATINGIDO.')


def vistorias_page():
    header('VISTORIAS','REGISTRO DAS CONDIÇÕES DO VEÍCULO E HISTÓRICO DE FOTOS E VÍDEOS POR PLACA.')
    if ADMIN:
        uso=db.armazenamento_vistorias(); st.caption(f"ANEXOS ARMAZENADOS NO BANCO: {uso['quantidade']} ARQUIVO(S) — {tamanho_mb(uso['tamanho'])}.")
    t1,t2=st.tabs(['NOVA VISTORIA','HISTÓRICO POR PLACA'])
    with t1:
        placa=placa_normalizada(st.text_input('INFORME A PLACA DO VEÍCULO *',max_chars=8,placeholder='ABC1D23',key='vistoria_nova_placa'))
        if placa:
            moto=next((m for m in db.frota() if m['placa']==placa),None)
            if not moto:
                st.warning('PLACA NÃO ENCONTRADA NA FROTA. VERIFIQUE A PLACA OU CADASTRE O VEÍCULO.')
            else:
                st.success(f"VEÍCULO LOCALIZADO: {moto['marca']} {moto['modelo']} — {moto['placa']} | {moto['situacao']}")
                if not moto['ativo']: st.info('VEÍCULO INATIVO: A VISTORIA AINDA PODE SER REGISTRADA PARA FINS DE HISTÓRICO.')
                contratos=db.contratos_para_vistoria(moto['id']); mapa={r['id']:r for r in contratos}; ids=[None,*mapa]
                seq=st.session_state.get('v_form_seq',0); prefixo=f"v_nova_{moto['id']}_{seq}"
                with st.form(prefixo,clear_on_submit=False):
                    a,b,c=st.columns(3)
                    tipo=a.selectbox('TIPO DE VISTORIA *',list(TIPOS_VISTORIA)); data=b.date_input('DATA DA VISTORIA *',value=hoje(),max_value=hoje(),format='DD/MM/YYYY'); hora=c.time_input('HORA DA VISTORIA *',value=agora_local().time().replace(second=0,microsecond=0),step=60)
                    loc=st.selectbox('VINCULAR CONTRATO (OPCIONAL)',ids,index=1 if contratos and contratos[0]['status']=='ATIVA' else 0,format_func=lambda x:'SEM VÍNCULO' if x is None else f"#{mapa[x]['numero_contrato']:06d} — {mapa[x]['cliente']} — {mapa[x]['status']} ({br(mapa[x]['inicio'])})")
                    a,b=st.columns(2); km=a.number_input('QUILOMETRAGEM NA VISTORIA (KM) *',min_value=0,max_value=9999999,value=min(moto['km'],9999999),step=1); combustivel=b.selectbox('NÍVEL DE COMBUSTÍVEL',list(COMBUSTIVEL))
                    st.subheader('CHECKLIST DO VEÍCULO — '+moto['tipo_veiculo'])
                    st.caption('MARQUE O ESTADO DE CADA ITEM. ITENS NÃO AVALIADOS DEVEM PERMANECER COMO NÃO VERIFICADO.')
                    check={}; cols=st.columns(2)
                    for i,item in enumerate(checklist_veiculo(moto['tipo_veiculo'])): check[item]=cols[i%2].selectbox(item,list(CONDICOES),key=prefixo+'_item_'+str(i))
                    avarias=st.text_area('DESCRIÇÃO DAS AVARIAS',max_chars=2500,placeholder='DESCREVA RISCOS, AMASSADOS, PEÇAS QUEBRADAS OU OUTRAS AVARIAS IDENTIFICADAS.'); obs=st.text_area('OBSERVAÇÕES',max_chars=2500)
                    st.caption('SE O KM FOR SUPERIOR AO CADASTRO, ELE ATUALIZARÁ AUTOMATICAMENTE O CONTROLE DE ÓLEO. VISTORIAS ANTIGAS NÃO REDUZEM O KM ATUAL.')
                    st.subheader('FOTOS E VÍDEOS'); fotos,videos=_campos_anexos(prefixo)
                    salvar=st.form_submit_button('REGISTRAR VISTORIA',type='primary',width='stretch')
                if salvar:
                    def registrar():
                        id_=db.criar_vistoria(AUTOR,placa,loc,tipo,data,hora,km,combustivel,check,avarias,obs,_uploads(fotos,videos))
                        st.session_state.v_form_seq=seq+1
                        st.session_state.ultima_vistoria=id_
                    op(registrar,'VISTORIA REGISTRADA COM SUCESSO. CONSULTE O HISTÓRICO PELA PLACA.')
        else: st.info('DIGITE A PLACA DO VEÍCULO CADASTRADO PARA INICIAR.')
    with t2:
        a,b=st.columns([1,1]); placa_h=placa_normalizada(a.text_input('PESQUISAR PLACA *',max_chars=8,placeholder='ABC1D23',key='vistoria_hist_placa')); filtro=b.selectbox('TIPO DE VISTORIA',['TODAS',*TIPOS_VISTORIA],key='vistoria_hist_tipo')
        a,b=st.columns(2); ini=a.date_input('DATA INICIAL',value=None,format='DD/MM/YYYY',key='vistoria_ini'); fim=b.date_input('DATA FINAL',value=None,format='DD/MM/YYYY',key='vistoria_fim')
        if ini and fim and ini>fim: st.error('A DATA INICIAL NÃO PODE SER POSTERIOR À DATA FINAL.')
        elif placa_h:
            rows=db.vistorias(placa_h,None if filtro=='TODAS' else filtro,ini,fim)
            tabela(vistorias_tab(rows))
            if rows:
                r=select_reg('SELECIONE A VISTORIA PARA CONSULTAR',rows,lambda r:f"#{r['id']:06d} — {br(r['data'])} {r['hora']} — {r['tipo']} — {r['resultado']}",'vistoria_sel')
                if r: _mostrar_vistoria(r)
        else: st.info('INFORME A PLACA PARA CONSULTAR O HISTÓRICO DE VISTORIAS E ANEXOS.')



COLUNAS_OLEO=['PLACA','TIPO','VEÍCULO','LOCATÁRIO ATUAL','KM ATUAL','ÚLTIMA TROCA','KM ÚLTIMA TROCA','PRÓXIMA TROCA (KM)','KM RESTANTES','SITUAÇÃO']
COLUNAS_HIST_OLEO=['PLACA','TIPO','DATA','KM DA TROCA','REALIZADA POR','REGISTRADA POR','OBSERVAÇÕES']

def oleo_tab(rows):
    return [{'PLACA':r['placa'],'TIPO':r['tipo_veiculo'],'VEÍCULO':f"{r['marca']} {r['modelo']}",
             'LOCATÁRIO ATUAL':r['cliente'] or '—','KM ATUAL':r['km'],
             'ÚLTIMA TROCA':br(r['ultima_data']) or '—',
             'KM ÚLTIMA TROCA':str(r['ultima_km']) if r['ultima_km'] is not None else '—',
             'PRÓXIMA TROCA (KM)':str(r['proxima_km']) if r['proxima_km'] is not None else '—',
             'KM RESTANTES':str(r['restante']) if r['restante'] is not None else '—',
             'SITUAÇÃO':r['status_oleo']} for r in rows]

def tabela_oleo(rows):
    if not rows:
        st.info('NENHUM VEÍCULO NO FILTRO.'); return
    cores={'VENCIDO':(' #FCE5E8','#9B1C31'),'PRÓXIMO DA TROCA':('#FFF2CE','#855900'),'SEM REGISTRO':('#E8EDF2','#435568'),'EM DIA':('#DFF4E8','#16663C')}
    def cor_status(v):
        bg,fg=cores[v]; return f'background-color:{bg.strip()};color:{fg};font-weight:bold'
    df=pd.DataFrame(oleo_tab(rows),columns=COLUNAS_OLEO)
    st.dataframe(df.style.map(cor_status,subset=['SITUAÇÃO']),width='stretch',hide_index=True)

def painel_oleo():
    st.subheader('ALERTAS DE TROCA DE ÓLEO')
    rows=db.controle_oleo()
    a,b,c=st.columns(3)
    a.metric('TROCA VENCIDA',sum(r['status_oleo']=='VENCIDO' for r in rows))
    b.metric('PRÓXIMO DA TROCA',sum(r['status_oleo']=='PRÓXIMO DA TROCA' for r in rows))
    c.metric('SEM REGISTRO DE TROCA',sum(r['status_oleo']=='SEM REGISTRO' for r in rows))
    alertas=[r for r in rows if r['status_oleo']!='EM DIA']
    if alertas: tabela_oleo(alertas)
    elif rows: st.success('TODOS OS VEÍCULOS ATIVOS COM A TROCA DE ÓLEO EM DIA.')
    else: st.info('CADASTRE UM VEÍCULO PARA ACOMPANHAR AS TROCAS.')
    if st.button('ABRIR CONTROLE DE ÓLEO',key='dashboard_oleo'):
        st.session_state.pagina='CONTROLE DE ÓLEO'; st.rerun()

def filtrar_oleo(prefixo):
    a,b,c=st.columns(3)
    termo=a.text_input('PESQUISAR POR PLACA, MODELO OU LOCATÁRIO',key=prefixo+'_busca')
    tipo=b.selectbox('TIPO DE VEÍCULO',['TODOS',*TIPOS_VEICULO],key=prefixo+'_tipo')
    status=c.selectbox('SITUAÇÃO DA TROCA',['TODAS',*STATUS_OLEO],key=prefixo+'_status')
    inativos=st.checkbox('INCLUIR VEÍCULOS INATIVOS',key=prefixo+'_inativos')
    return [r for r in busca(db.controle_oleo(inativos),termo,['placa','marca','modelo','cliente'])
            if (tipo=='TODOS' or r['tipo_veiculo']==tipo) and (status=='TODAS' or r['status_oleo']==status)]

def _veiculo_oleo(prefixo):
    placa=placa_normalizada(st.text_input('INFORME A PLACA *',max_chars=8,placeholder='ABC1D23',key=prefixo+'_placa'))
    if not placa: st.info('INFORME A PLACA DO VEÍCULO.'); return None
    r=next((r for r in db.controle_oleo(True) if r['placa']==placa),None)
    if not r: st.warning('PLACA NÃO ENCONTRADA NA FROTA.'); return None
    st.subheader(f"{r['placa']} — {r['tipo_veiculo']} | {r['marca']} {r['modelo']}")
    a,b,c=st.columns(3)
    a.metric('KM ATUAL',f"{r['km']:,}".replace(',','.'))
    b.metric('KM DA ÚLTIMA TROCA','—' if r['ultima_km'] is None else f"{r['ultima_km']:,}".replace(',','.'))
    c.metric('PRÓXIMA TROCA (KM)','—' if r['proxima_km'] is None else f"{r['proxima_km']:,}".replace(',','.'))
    if r['status_oleo']=='SEM REGISTRO': st.info('INFORME A ÚLTIMA TROCA REALIZADA PARA INICIAR O CONTROLE.')
    elif r['status_oleo']=='VENCIDO': st.error(f"TROCA VENCIDA — {abs(r['restante']):,} KM ACIMA DO LIMITE.".replace(',','.'))
    elif r['status_oleo']=='PRÓXIMO DA TROCA': st.warning(f"PRÓXIMO DA TROCA — FALTAM {r['restante']} KM.")
    else: st.success(f"EM DIA — FALTAM {r['restante']} KM.")
    return r

def oleo_page():
    header('CONTROLE DE ÓLEO','MOTOS: TROCA A CADA 1.000 KM, ALERTA A 100 KM. CARROS: TROCA A CADA 10.000 KM, ALERTA A 1.000 KM.')
    t1,t2,t3,t4=st.tabs(['ALERTAS E CONTROLE','REGISTRAR TROCA','ATUALIZAR KM','HISTÓRICO DE TROCAS'])
    with t1:
        rows=filtrar_oleo('oleo')
        tabela_oleo(rows)
        exportar('CONTROLE DE TROCA DE ÓLEO',oleo_tab(rows),COLUNAS_OLEO,'controle_oleo',nota='KM RESTANTES NEGATIVOS INDICAM ATRASO. SEM REGISTRO: INFORME A ÚLTIMA TROCA REALIZADA.')
    with t2:
        r=_veiculo_oleo('troca_oleo')
        if r:
            seq=st.session_state.get('oleo_seq',0)
            with st.form(f"troca_{r['id']}_{seq}"):
                a,b=st.columns(2)
                data=a.date_input('DATA DA TROCA *',value=hoje(),max_value=hoje(),format='DD/MM/YYYY')
                km=b.number_input('QUILOMETRAGEM NA TROCA (KM) *',min_value=0,max_value=MAX_KM,value=r['km'],step=1)
                resp=st.selectbox('TROCA REALIZADA POR *',RESPONSAVEIS)
                obs=st.text_area('OBSERVAÇÕES / OFICINA / COMPROVANTE',max_chars=1000)
                st.caption(f"A PRÓXIMA TROCA SERÁ CALCULADA SOMANDO {r['intervalo']:,} KM AO KM DA TROCA MAIS RECENTE. REGISTRE A TROCA REALIZADA, MESMO QUE SEJA ANTERIOR AO KM ATUAL.".replace(',','.'))
                ok=st.form_submit_button('SALVAR TROCA DE ÓLEO',type='primary',width='stretch')
            if ok:
                def salvar_troca():
                    db.registrar_troca_oleo(AUTOR,r['placa'],data,km,resp,obs)
                    st.session_state.oleo_seq=seq+1
                op(salvar_troca,'TROCA DE ÓLEO REGISTRADA COM SUCESSO. CONTROLE ATUALIZADO.')
    with t3:
        st.caption('A QUILOMETRAGEM TAMBÉM É ALIMENTADA AUTOMATICAMENTE PELAS VISTORIAS.')
        r=_veiculo_oleo('km_oleo')
        if r:
            with st.form('km_oleo_'+str(r['id'])+'_'+str(r['km'])):
                km=st.number_input('NOVA QUILOMETRAGEM (KM) *',min_value=r['km'],max_value=MAX_KM,value=r['km'],step=1)
                obs=st.text_area('OBSERVAÇÕES / ORIGEM DO KM',max_chars=1000)
                ok=st.form_submit_button('ATUALIZAR QUILOMETRAGEM',type='primary',width='stretch')
            if ok: op(lambda:db.atualizar_km(AUTOR,r['placa'],km,obs),'QUILOMETRAGEM ATUALIZADA. ALERTAS RECALCULADOS.')
    with t4:
        placa=placa_normalizada(st.text_input('PESQUISAR PLACA (OPCIONAL)',max_chars=8,placeholder='ABC1D23',key='hist_oleo_placa'))
        a,b=st.columns(2)
        ini=a.date_input('DATA INICIAL',value=None,format='DD/MM/YYYY',key='hist_oleo_ini')
        fim=b.date_input('DATA FINAL',value=None,format='DD/MM/YYYY',key='hist_oleo_fim')
        if ini and fim and ini>fim: st.error('A DATA INICIAL NÃO PODE SER POSTERIOR À DATA FINAL.')
        else:
            rows=db.historico_trocas(placa or None)
            registros=[{'PLACA':r['placa_registro'],'TIPO':r['tipo_registro'],'DATA':br(r['data']),'KM DA TROCA':r['km'],'REALIZADA POR':r['realizado_por'],'REGISTRADA POR':r['usuario'],'OBSERVAÇÕES':r['observacoes']} for r in rows if (not ini or r['data']>=str(ini)) and (not fim or r['data']<=str(fim))]
            tabela(registros,COLUNAS_HIST_OLEO)
            exportar('HISTÓRICO DE TROCAS DE ÓLEO',registros,COLUNAS_HIST_OLEO,'historico_oleo')


NOTA_RENTABILIDADE = (
    'RESULTADO OPERACIONAL DOS LANÇAMENTOS REGISTRADOS, NÃO LUCRO CONTÁBIL NEM RETORNO SOBRE O INVESTIMENTO. '
    'ALUGUÉIS E REPASSES: DATA DO RECEBIMENTO, SEM ESTORNOS. MANUTENÇÕES: CUSTO NA CONCLUSÃO, '
    'INDEPENDENTEMENTE DA DATA DO PAGAMENTO. MULTAS: DATAS DE PAGAMENTO E REEMBOLSO DOS TOTAIS ATUALMENTE REGISTRADOS. '
    'NÃO INCLUI CAUÇÃO, COBRANÇAS A RECEBER, ORDENS ABERTAS, VALOR DE AQUISIÇÃO, FINANCIAMENTOS, SEGUROS, TRIBUTOS, '
    'DEPRECIAÇÃO OU OUTRAS DESPESAS NÃO LANÇADAS NESTES MÓDULOS. ESTORNOS E ALTERAÇÕES POSTERIORES PODEM MODIFICAR RESULTADOS HISTÓRICOS.'
)

COLUNAS_RENTABILIDADE=['PLACA','DATA','MOVIMENTO','REFERÊNCIA','CONTRATO','DESCRIÇÃO','ENTRADA','SAÍDA','RESULTADO']

def _movimento_rentabilidade(placa,r):
    tipo=r['tipo']
    if tipo=='ALUGUEL RECEBIDO':
        referencia=f"RECIBO #{r['referencia']} / PARC. {r['parcela']}"
    elif tipo=='REPASSE DE MANUTENÇÃO RECEBIDO':
        referencia=f"RECIBO M-{r['referencia']}"
    elif tipo=='CUSTO DE MANUTENÇÃO CONCLUÍDA':
        referencia=f"ORDEM #{r['referencia']}"
    else:
        referencia=f"MULTA #{r['referencia']}"
    entrada=r['valor'] if r['natureza']=='ENTRADA' else 0
    saida=r['valor'] if r['natureza']=='SAÍDA' else 0
    return {'PLACA':placa,'DATA':br(r['data']),'MOVIMENTO':tipo,'REFERÊNCIA':referencia,
            'CONTRATO':f"#{r['numero_contrato']:06d}" if r['numero_contrato'] is not None else '—',
            'DESCRIÇÃO':r['descricao'] or '—','ENTRADA':moeda(entrada),'SAÍDA':moeda(saida),
            'RESULTADO':moeda(entrada-saida)}


def rentabilidade_page():
    a,b,c=st.columns([1.1,1,1])
    placa=a.text_input('PESQUISAR POR PLACA *',max_chars=12,placeholder='ABC1D23',key='rent_placa')
    ini=b.date_input('DATA INICIAL',value=hoje().replace(day=1),max_value=hoje(),format='DD/MM/YYYY',key='rent_ini')
    fim=c.date_input('DATA FINAL',value=hoje(),max_value=hoje(),format='DD/MM/YYYY',key='rent_fim')
    if ini>fim:
        st.error('A DATA INICIAL NÃO PODE SER POSTERIOR À DATA FINAL.'); return
    if not placa.strip():
        st.info('INFORME A PLACA COMPLETA PARA CONSULTAR A RENTABILIDADE DO VEÍCULO.'); return
    try:
        r=db.rentabilidade_veiculo(placa,ini,fim)
    except ErroValidacao as e:
        st.warning(str(e)); return
    except Exception:
        traceback.print_exc()
        st.error('NÃO FOI POSSÍVEL CONSULTAR A RENTABILIDADE. TENTE NOVAMENTE.'); return
    v=r['veiculo']
    placa=v['placa']
    st.subheader(f"{placa} — {v['marca']} {v['modelo']} • {v['ano']}")
    identificacao=f"{v['tipo_veiculo']} | {'CADASTRO ATIVO' if v['ativo'] else 'CADASTRO INATIVO'}"
    periodo=f'PERÍODO: {br(ini)} A {br(fim)}'
    st.caption(identificacao+'  |  '+periodo)
    margem=f"{100*r['resultado']/r['entradas']:.2f}%".replace('.',',') if r['entradas'] else '—'
    a,b,c,d=st.columns(4)
    a.metric('RECEITAS RECEBIDAS',moeda(r['entradas']))
    b.metric('DESPESAS REGISTRADAS',moeda(r['saidas']))
    c.metric('RESULTADO OPERACIONAL',moeda(r['resultado']))
    d.metric('MARGEM OPERACIONAL',margem)
    if not r['movimentos']:
        st.info('NÃO HÁ MOVIMENTOS FINANCEIROS PARA O VEÍCULO NO PERÍODO SELECIONADO.')
    st.subheader('COMPOSIÇÃO DO RESULTADO')
    composicao=[{'MOVIMENTO':tipo,'NATUREZA':natureza,'VALOR':moeda(r['totais'][tipo])}
                for tipo,natureza in MOVIMENTOS_RENTABILIDADE]
    tabela(composicao,['MOVIMENTO','NATUREZA','VALOR'])
    if r['mensais']:
        st.subheader('EVOLUÇÃO MENSAL')
        tabela([{'MÊS':f"{m['mes'][5:7]}/{m['mes'][:4]}",'RECEITAS':moeda(m['entradas']),
                 'DESPESAS':moeda(m['saidas']),'RESULTADO':moeda(m['entradas']-m['saidas'])} for m in r['mensais']])
    st.subheader('MOVIMENTOS DO PERÍODO')
    movimentos=[_movimento_rentabilidade(placa,m) for m in r['movimentos']]
    tabela(movimentos,[c for c in COLUNAS_RENTABILIDADE if c!='PLACA'])
    st.caption(NOTA_RENTABILIDADE)
    resumo=[f"VEÍCULO: {placa} — {v['marca']} {v['modelo']} • {v['ano']} | {identificacao}",periodo,
            f"RECEITAS RECEBIDAS: {moeda(r['entradas'])} | DESPESAS REGISTRADAS: {moeda(r['saidas'])}",
            f"RESULTADO OPERACIONAL: {moeda(r['resultado'])} | MARGEM OPERACIONAL: {margem}"]
    resumo.extend(f"{a['MOVIMENTO']}: {a['VALOR']}" for a in composicao)
    resumo.append(f"QUANTIDADE DE MOVIMENTOS: {len(movimentos)}")
    arquivo=f"rentabilidade_{placa}_{ini.isoformat()}_{fim.isoformat()}"
    total={'PLACA':placa,'DATA':'','MOVIMENTO':'TOTAL DO PERÍODO','REFERÊNCIA':'','CONTRATO':'','DESCRIÇÃO':periodo,
           'ENTRADA':moeda(r['entradas']),'SAÍDA':moeda(r['saidas']),'RESULTADO':moeda(r['resultado'])}
    exportar(f'RENTABILIDADE POR VEÍCULO — {placa}',movimentos+[total],
             [c for c in COLUNAS_RENTABILIDADE if c!='PLACA'],arquivo,resumo,NOTA_RENTABILIDADE,
             csv_colunas=COLUNAS_RENTABILIDADE)


def relatorios_page():
    header('RELATÓRIOS GERENCIAIS','CONSULTAS, FILTROS E EXPORTAÇÃO EM PDF OU CSV.')
    tipo=st.selectbox('SELECIONE O RELATÓRIO',['FROTA','LOCATÁRIOS','CONTRATOS','PARCELAS E INADIMPLÊNCIA','RECEBIMENTOS','MANUTENÇÃO','RECEBIMENTOS DE MANUTENÇÃO','MULTAS','VISTORIAS','TROCA DE ÓLEO','RESULTADO FINANCEIRO','RENTABILIDADE POR VEÍCULO'])
    if tipo=='RENTABILIDADE POR VEÍCULO':
        rentabilidade_page()
        return
    cols=[]; res=[]; resumo=[]; nota=None
    if tipo=='FROTA':
        s=st.selectbox('SITUAÇÃO',['TODAS','DISPONÍVEL','ALUGADA','EM MANUTENÇÃO','INATIVA']); arr=[r for r in db.frota() if s=='TODAS' or r['situacao']==s]; res=motos_tab(arr); cols=['PLACA','TIPO','MARCA','MODELO','ANO','COR','KM','SITUAÇÃO']
    elif tipo=='TROCA DE ÓLEO':
        arr=filtrar_oleo('rel_oleo'); res=oleo_tab(arr); cols=COLUNAS_OLEO; nota='KM RESTANTES NEGATIVOS INDICAM ATRASO. SEM REGISTRO: INFORME A ÚLTIMA TROCA REALIZADA.'
    elif tipo=='LOCATÁRIOS':
        res=clientes_tab(db.read('SELECT * FROM clientes ORDER BY nome')); cols=['CÓDIGO','NOME','CPF/CNPJ','TELEFONE','CNH','VALIDADE CNH','SITUAÇÃO']
    else:
        a,b=st.columns(2); ini=a.date_input('DATA INICIAL',value=hoje().replace(day=1),format='DD/MM/YYYY'); fim=b.date_input('DATA FINAL',value=hoje(),format='DD/MM/YYYY')
        if ini>fim: st.error('A DATA INICIAL NÃO PODE SER POSTERIOR À FINAL.'); return
        dentro=lambda v:bool(v) and str(ini)<=v<=str(fim)
        resumo.append(f'PERÍODO: {br(ini)} A {br(fim)}')
        if tipo=='CONTRATOS':
            s=st.selectbox('SITUAÇÃO',['TODAS','ATIVA','ENCERRADA','CANCELADA']); arr=[r for r in db.locacoes() if dentro(r['inicio']) and (s=='TODAS' or r['status']==s)]; res=locacoes_tab(arr); cols=['CONTRATO','TIPO','LOCATÁRIO','PLACA','INÍCIO','PRAZO MÍNIMO ATÉ','PREV. DEVOLUÇÃO','DEVOLUÇÃO','VALOR / SEMANA','SITUAÇÃO']
        elif tipo=='PARCELAS E INADIMPLÊNCIA':
            s=st.selectbox('SITUAÇÃO',['TODAS','VENCIDA','A VENCER','PARCIAL','PAGA','CANCELADA']); arr=[r for r in db.parcelas() if dentro(r['vencimento']) and (s=='TODAS' or r['situacao']==s)]; res=parcelas_tab(arr); cols=['CONTRATO','PARCELA','LOCATÁRIO','PLACA','VENCIMENTO','VALOR','RECEBIDO','SALDO','SITUAÇÃO']; resumo.append('SALDO A RECEBER: '+moeda(sum(r['saldo'] for r in arr)))
        elif tipo=='RECEBIMENTOS':
            arr=[r for r in db.pagamentos() if dentro(r['data']) and not r['estornado']]; res=pag_tab(arr); cols=['COMPROVANTE','CONTRATO','PARCELA','LOCATÁRIO','PLACA','DATA','VALOR','FORMA','SITUAÇÃO']; resumo.append('TOTAL RECEBIDO: '+moeda(sum(r['valor'] for r in arr)))
        elif tipo=='MANUTENÇÃO':
            arr=filtros_manutencao([r for r in db.manutencoes() if dentro(r['abertura'])],'rel_manut_')
            res=manut_rel_tab(arr); cols=COLUNAS_REL_DESPESAS
            t=resumo_manutencao(arr)
            resumo.extend([f'{k}: {moeda(t[v])}' for k,v in [('CUSTO FINAL TOTAL','custo'),('CUSTO SEM REPASSE','custo_locadora'),('CUSTO DAS DESPESAS REPASSADAS','custo_repassado'),('VENDA TOTAL','venda'),('MARGEM BRUTA PREVISTA','margem'),('RECEBIDO','recebido'),('SALDO A RECEBER','saldo'),('RECEBIDO MENOS CUSTO DOS REPASSES','resultado_recebido'),('ESTIMATIVAS DE ORDENS ABERTAS','estimado')]])
            nota='FILTRO PELA DATA DE ABERTURA. TOTAIS DE RECEBIMENTO E SALDO DAS DESPESAS FILTRADAS NA DATA DA CONSULTA. TOTAIS DE CUSTO FINAL, VENDA E MARGEM CONSIDERAM APENAS ORDENS CONCLUÍDAS.'
        elif tipo=='RECEBIMENTOS DE MANUTENÇÃO':
            termo=st.text_input('PESQUISAR LOCATÁRIO, PLACA OU CONTRATO',key='rel_pg_manut_busca')
            arr=busca([r for r in db.pagamentos_manutencao() if dentro(r['data']) and not r['estornado']],termo,['cliente','cpf','placa','numero_contrato'])
            res=pag_manut_tab(arr); cols=COLUNAS_PAG_MANUT; resumo.append('TOTAL RECEBIDO DE MANUTENÇÃO: '+moeda(sum(r['valor'] for r in arr)))
        elif tipo=='MULTAS':
            arr=[r for r in db.multas() if dentro(r['data_infracao'])]; res=multa_tab(arr); cols=['MULTA','PLACA','LOCATÁRIO','CONTRATO','INFRAÇÃO','VENCIMENTO','DESCRIÇÃO','VALOR','PAGO','REEMBOLSO','SITUAÇÃO']
        elif tipo=='VISTORIAS':
            a,b=st.columns(2); placa=placa_normalizada(a.text_input('PLACA (OPCIONAL)',max_chars=8,key='rel_v_placa')); t=b.selectbox('TIPO DE VISTORIA',['TODAS',*TIPOS_VISTORIA],key='rel_v_tipo')
            arr=db.vistorias(placa or None,None if t=='TODAS' else t,ini,fim); res=vistorias_tab(arr); cols=['VISTORIA','PLACA','TIPO','CONTRATO','DATA','HORA','VEÍCULO','KM','RESULTADO','ANEXOS','RESPONSÁVEL']
            nota='ESTE RELATÓRIO LISTA AS VISTORIAS E A QUANTIDADE DE ANEXOS. CONSULTE OS ARQUIVOS ORIGINAIS NO MÓDULO VISTORIAS.'
        elif tipo=='RESULTADO FINANCEIRO':
            receb=sum(r['valor'] for r in db.pagamentos() if not r['estornado'] and dentro(r['data'])); manut=sum(r['custo'] for r in db.manutencoes() if r['status']=='CONCLUÍDA' and dentro(r['fechamento'])); multas=db.multas(); multa=sum(r['valor_pago'] for r in multas if dentro(r['data_pagamento'])); reemb=sum(r['reembolso'] for r in multas if dentro(r['data_reembolso'])); receb_manut=sum(r['valor'] for r in db.pagamentos_manutencao() if not r['estornado'] and dentro(r['data'])); total=receb+receb_manut+reemb-manut-multa
            a,b,c=st.columns(3); a.metric('ENTRADAS REGISTRADAS',moeda(receb+receb_manut+reemb)); b.metric('SAÍDAS REGISTRADAS',moeda(manut+multa)); c.metric('RESULTADO OPERACIONAL',moeda(total))
            res=[{'MOVIMENTO':k,'VALOR':moeda(v)} for k,v in [('LOCAÇÕES RECEBIDAS',receb),('RECEBIMENTOS DE MANUTENÇÃO',receb_manut),('REEMBOLSOS DE MULTAS',reemb),('MANUTENÇÕES CONCLUÍDAS',-manut),('MULTAS PAGAS',-multa),('RESULTADO OPERACIONAL',total)]]; cols=['MOVIMENTO','VALOR']; nota='RESULTADO OPERACIONAL DOS LANÇAMENTOS REGISTRADOS: NÃO É LUCRO CONTÁBIL. NÃO INCLUI CAUÇÕES, TRIBUTOS, DEPRECIAÇÃO OU OUTRAS DESPESAS NÃO CADASTRADAS. MANUTENÇÕES SÃO CONSIDERADAS NA CONCLUSÃO, NÃO NECESSARIAMENTE NO PAGAMENTO.'
    resumo.append(f'REGISTROS: {len(res)}')
    for s in resumo: st.caption(s)
    tabela(res,cols)
    if nota: st.info(nota)
    exportar(tipo,res,cols,'relatorio_'+str(['FROTA','LOCATÁRIOS','CONTRATOS','PARCELAS E INADIMPLÊNCIA','RECEBIMENTOS','MANUTENÇÃO','RECEBIMENTOS DE MANUTENÇÃO','MULTAS','VISTORIAS','TROCA DE ÓLEO','RESULTADO FINANCEIRO','RENTABILIDADE POR VEÍCULO'].index(tipo)),resumo,nota,csv_colunas=COLUNAS_DESPESAS if tipo=='MANUTENÇÃO' else None)


def usuarios_page():
    header('GESTÃO DE USUÁRIOS','CONTROLE DE ACESSO E HISTÓRICO DE ALTERAÇÕES.')
    rows=db.read('SELECT id,usuario,nome,perfil,ativo FROM usuarios ORDER BY usuario')
    t1,t2,t3,t4=st.tabs(['USUÁRIOS','NOVO USUÁRIO','EDITAR USUÁRIO / SENHA','AUDITORIA'])
    with t1: tabela([{'USUÁRIO':r['usuario'],'NOME':r['nome'],'PERFIL':r['perfil'],'SITUAÇÃO':'ATIVO' if r['ativo'] else 'INATIVO'} for r in rows])
    def form_user(r=None):
        r=r or {}
        with st.form('user_'+str(r.get('id','novo')),clear_on_submit=not r):
            a,b=st.columns(2); login=a.text_input('USUÁRIO',r.get('usuario','')); nome=b.text_input('NOME COMPLETO',r.get('nome','')); a,b=st.columns(2); perfil=a.selectbox('PERFIL',['OPERADOR','ADMINISTRADOR'],index=1 if r.get('perfil')=='ADMINISTRADOR' else 0); senha=b.text_input('NOVA SENHA (MÍN. 10 CARACTERES)',type='password'); ativo=st.checkbox('USUÁRIO ATIVO',value=bool(r.get('ativo',1))); salvar=st.form_submit_button('SALVAR USUÁRIO',type='primary',width='stretch')
        if salvar: op(lambda:db.salvar_usuario(AUTOR,login,nome,perfil,senha or None,r.get('id'),ativo))
    with t2: form_user()
    with t3:
        r=select_reg('SELECIONE O USUÁRIO',rows,lambda r:f"{r['usuario']} — {r['nome']}",'user_edit')
        if r: form_user(r)
    with t4:
        termo=st.text_input('PESQUISAR POR USUÁRIO OU AÇÃO',key='audit_search'); logs=busca(db.read('SELECT * FROM auditoria ORDER BY id DESC LIMIT 1000'),termo,['usuario','acao','detalhe']); tabela([{'DATA E HORA':dt.datetime.fromisoformat(r['criado_em']).astimezone(__import__('zoneinfo').ZoneInfo('America/Sao_Paulo')).strftime('%d/%m/%Y %H:%M:%S'),'USUÁRIO':r['usuario'],'AÇÃO':r['acao'],'DETALHE':r['detalhe']} for r in logs])

paginas={'VISÃO GERAL':dashboard,'FROTA DE VEÍCULOS':frota_page,'LOCATÁRIOS':clientes_page,'CONTRATOS DE LOCAÇÃO':locacoes_page,'VISTORIAS':vistorias_page,'CONTROLE DE ÓLEO':oleo_page}
if ADMIN:
    paginas.update({'FINANCEIRO':financeiro_page,'MANUTENÇÃO':manutencao_page,'MULTAS':multas_page,'RELATÓRIOS GERENCIAIS':relatorios_page,'CONSULTA SCPC':scpc_page,'GESTÃO DE USUÁRIOS':usuarios_page})

if st.session_state.get('pagina') not in paginas: st.session_state.pagina='VISÃO GERAL'
with st.sidebar:
    mostrar_logo('sidebar')
    st.caption('GESTÃO OPERACIONAL')
    for nome in paginas:
        if st.button(nome,key='nav_'+nome,type='primary' if st.session_state.pagina==nome else 'secondary',width='stretch'):
            st.session_state.pagina=nome; st.rerun()
    st.divider()
    st.markdown(f'**{usuario["nome"]}**')
    st.caption(usuario['perfil'])
    if st.button('SAIR',width='stretch'): st.session_state.clear(); st.rerun()
    st.caption('SUPERA RENT • V4.5')

if msg:=st.session_state.pop('flash',None): st.success(msg)
paginas[st.session_state.pagina]()
