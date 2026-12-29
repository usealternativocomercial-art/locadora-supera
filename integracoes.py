"""Integrações autorizadas, reaproveitando os endpoints e formatos da ONTERA.

Não realiza nenhuma consulta ao importar. Chave somente via configuração do servidor.
"""
from decimal import Decimal, ROUND_HALF_UP
import re
import requests

GETBYTE_NOME = 'https://gateway.getbyte.co/api/v1/cpf/basico'
GETBYTE_SCPC = 'https://gateway.getbyte.co/api/v1/credito/boa-vista'
UF_BR = ('AC','AL','AP','AM','BA','CE','DF','ES','GO','MA','MT','MS','MG','PA','PB','PR','PE','PI','RJ','RN','RS','RO','RR','SC','SP','SE','TO')
CAMPOS_ENDERECO = ('cep','logradouro','numero_endereco','complemento','bairro','cidade','uf')

def validar_cpf(valor):
    raw=str(valor or '').strip()
    if not re.fullmatch(r'(?:[0-9]{11}|[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2})',raw):
        raise ValueError('INFORME UM CPF COM 11 DÍGITOS, COM OU SEM PONTUAÇÃO.')
    cpf=re.sub(r'[^0-9]','',raw)
    if len(set(cpf))==1: raise ValueError('CPF INVÁLIDO. CONFIRA OS DÍGITOS.')
    def dv(n):
        resto=sum(int(cpf[i])*(n+1-i) for i in range(n))*10%11
        return 0 if resto==10 else resto
    if dv(9)!=int(cpf[9]) or dv(10)!=int(cpf[10]): raise ValueError('CPF INVÁLIDO. CONFIRA OS DÍGITOS.')
    return cpf

def validar_cep(cep):
    raw=str(cep or '').strip()
    if not raw: return ''
    if not re.fullmatch(r'[0-9]{5}-?[0-9]{3}',raw): raise ValueError('INFORME UM CEP COM 8 DÍGITOS.')
    return raw.replace('-','')

def montar_endereco(dados):
    d={k:str(dados.get(k) or '').strip().upper() for k in CAMPOS_ENDERECO}
    d['cep']=validar_cep(d['cep'])
    if d['uf'] and d['uf'] not in UF_BR: raise ValueError('UF INVÁLIDA.')
    if d['cep']: d['cep']=d['cep'][:5]+'-'+d['cep'][5:]
    rua=', '.join(x for x in (d['logradouro'],d['numero_endereco'],d['complemento']) if x)
    cidade='/'.join(x for x in (d['cidade'],d['uf']) if x)
    partes=[rua,d['bairro'],cidade,('CEP '+d['cep']) if d['cep'] else '']
    d['endereco']=' - '.join(x for x in partes if x)
    return d

def buscar_cep(cep):
    cep=validar_cep(cep)
    if not cep: raise ValueError('INFORME O CEP.')
    try:
        response=requests.get(f'https://viacep.com.br/ws/{cep}/json/',headers={'Accept':'application/json','User-Agent':'SUPERA-RENT/4.3'},timeout=(5,8),allow_redirects=False)
        if response.status_code!=200: raise ValueError()
        data=response.json()
        if not isinstance(data,dict): raise ValueError()
    except (requests.RequestException,ValueError,TypeError):
        raise ValueError('NÃO FOI POSSÍVEL CONSULTAR O CEP. PREENCHA MANUALMENTE OU TENTE NOVAMENTE.') from None
    if data.get('erro') is True or str(data.get('erro','')).lower()=='true':
        raise ValueError('CEP NÃO ENCONTRADO. CONFIRA O NÚMERO OU PREENCHA MANUALMENTE.')
    returned=validar_cep(data.get('cep'))
    if returned!=cep: raise ValueError('O SERVIÇO NÃO CONFIRMOU O CEP INFORMADO.')
    result={k:str(data.get(v) or '').strip().upper()[:250] for k,v in [('logradouro','logradouro'),('bairro','bairro'),('cidade','localidade'),('uf','uf')]}
    if not result['cidade'] or result['uf'] not in UF_BR: raise ValueError('CIDADE/UF NÃO CONFIRMADAS. PREENCHA MANUALMENTE.')
    return result

class ConsultaErro(ValueError):
    def __init__(self,message,state='INCERTA'):
        super().__init__(message); self.state=state

def _post_getbyte(url, cpf, key, timeout):
    cpf=validar_cpf(cpf); key=str(key or '').strip()
    if not key: raise ConsultaErro('CHAVE GETBYTE NÃO CONFIGURADA.','RECUSADA')
    try:
        response=requests.post(url,headers={'Authorization':'Bearer '+key,'Accept':'application/json','Content-Type':'application/json','User-Agent':'SUPERA-RENT/4.3'},json={'cpf':cpf},timeout=(5,timeout),allow_redirects=False)
    except requests.RequestException:
        raise ConsultaErro('CONSULTA NÃO CONFIRMADA. VERIFIQUE O CONSUMO NO PAINEL GETBYTE ANTES DE REPETIR.') from None
    errors={400:'CPF OU SOLICITAÇÃO RECUSADA.',401:'CHAVE GETBYTE INVÁLIDA OU AUSENTE.',402:'SALDO GETBYTE INSUFICIENTE.',403:'SERVIÇO NÃO LIBERADO PARA SUA CONTA.',404:'DOCUMENTO NÃO ENCONTRADO.',429:'LIMITE DE CONSULTAS ATINGIDO.'}
    if response.status_code in errors: raise ConsultaErro(errors[response.status_code],'RECUSADA')
    if response.status_code!=200: raise ConsultaErro('CONSULTA NÃO CONFIRMADA. VERIFIQUE O CONSUMO NO PAINEL GETBYTE ANTES DE REPETIR.')
    try: return response.json()
    except (ValueError,TypeError): raise ConsultaErro('RESPOSTA INVÁLIDA. CONFIRA O CONSUMO ANTES DE REPETIR.') from None

def consultar_nome(cpf,key):
    cpf=validar_cpf(cpf)
    payload=_post_getbyte(GETBYTE_NOME,cpf,key,20)
    try:
        data=payload.get('data') if isinstance(payload,dict) else None
        if not isinstance(data,dict) or validar_cpf(data.get('cpf'))!=cpf or not isinstance(data.get('nome'),str) or not data['nome'].strip(): raise ValueError()
        return ' '.join(data['nome'].split()).upper()[:250]
    except (ValueError,TypeError): raise ConsultaErro('NOME NÃO CONFIRMADO PARA ESTE CPF. CONFIRA O CONSUMO E INFORME O NOME MANUALMENTE.') from None

def scpc_text(value,limit=250):
    if not isinstance(value,(str,int)) or isinstance(value,bool): return None
    value=' '.join(str(value).split())[:limit]
    return value or None

def scpc_amount(value):
    if value is None or isinstance(value,bool): return None
    try:
        n=Decimal(str(value))
        if not n.is_finite() or n<0 or n>Decimal('9999999999999999.99'): return None
        return str(n.quantize(Decimal('0.01'),rounding=ROUND_HALF_UP))
    except (ArithmeticError,ValueError,TypeError): return None

def scpc_count(value):
    if isinstance(value,int) and not isinstance(value,bool) and 0<=value<=10000000: return value
    return None

def normalizar_scpc(payload,cpf):
    """Só dados de restrição da base Boa Vista; não conserva resposta bruta."""
    if not isinstance(payload,dict) or not isinstance(payload.get('data'),dict): raise ValueError('RESPOSTA SCPC INVÁLIDA.')
    data=payload['data']
    for k in ('cpf','documento','document'):
        if data.get(k) is not None and validar_cpf(str(data[k]))!=cpf: raise ValueError('DOCUMENTO NÃO CONFERE.')
    bases=data.get('bases'); base=bases.get('boa_vista') if isinstance(bases,dict) else None
    if not isinstance(base,dict): raise ValueError('A GETBYTE NÃO RETORNOU A BASE BOA VISTA.')
    situation=base.get('situacao')
    if situation not in ('consta','nada_consta','nao_informado'): situation='nao_informado'
    count=scpc_count(base.get('ocorrencias')); total=scpc_amount(base.get('valor_total'))
    details=data.get('ocorrencias')
    if not isinstance(details,list): details=base.get('detalhes')
    if not isinstance(details,list): details=base.get('ocorrencias') if isinstance(base.get('ocorrencias'),list) else []
    items=[]
    # Reaproveita os campos normalizados da Ontera, ignorando outras bases.
    for item in details:
        if not isinstance(item,dict) or item.get('base') not in (None,'boa_vista'): continue
        fields={k:scpc_text(item.get(k)) for k in ('credor','contrato','tipo','data','data_ocorrencia','data_vencimento','data_inclusao','data_disponibilizacao','cidade','uf')}
        fields['valor']=scpc_amount(item.get('valor'))
        if any(v is not None for v in fields.values()): items.append(fields)
    if situation=='nada_consta' and (data.get('possui_restricao') is True or (count is not None and count>0) or (total is not None and Decimal(total)>0) or items):
        situation='nao_informado'
    return {'situacao':situation,'ocorrencias_total':count,'valor_total':total,'ocorrencias':items}

def consultar_scpc(cpf,key):
    cpf=validar_cpf(cpf)
    payload=_post_getbyte(GETBYTE_SCPC,cpf,key,30)
    try: return normalizar_scpc(payload,cpf)
    except (ValueError,TypeError): raise ConsultaErro('RESPOSTA SCPC NÃO CONFIRMADA. CONFIRA O CONSUMO NA GETBYTE ANTES DE REPETIR.') from None

def prazo_retencao(raw):
    try: days=int(str(raw or '90').strip())
    except ValueError: raise ValueError('CONFIGURE SCPC_RETENTION_DAYS ENTRE 1 E 365 DIAS.') from None
    if not 1<=days<=365: raise ValueError('CONFIGURE SCPC_RETENTION_DAYS ENTRE 1 E 365 DIAS.')
    return days

def executar_scpc(db,autor,cliente_id,cpf,key,dias=90):
    """A reserva é confirmada antes da chamada externa; falhas não são repetidas."""
    cpf=validar_cpf(cpf)
    if not str(key or '').strip(): raise ValueError('CHAVE GETBYTE NÃO CONFIGURADA.')
    cid=db.reservar_scpc(autor,cliente_id,cpf,dias)
    try:
        resultado=consultar_scpc(cpf,key)
    except ConsultaErro as exc:
        try: db.finalizar_scpc(autor,cid,exc.state,mensagem=str(exc))
        except Exception: raise ValueError('A CONSULTA PODE TER SIDO COBRADA; NÃO FOI POSSÍVEL GRAVAR O ESTADO. CONFIRA O PAINEL GETBYTE.') from None
        raise
    except Exception:
        try: db.finalizar_scpc(autor,cid,'INCERTA',mensagem='CONSULTA NÃO CONFIRMADA. VERIFIQUE O PAINEL GETBYTE.')
        except Exception: pass
        raise ValueError('CONSULTA NÃO CONFIRMADA. VERIFIQUE O PAINEL GETBYTE ANTES DE REPETIR.') from None
    try: db.finalizar_scpc(autor,cid,'CONCLUIDA',resultado=resultado)
    except Exception: raise ValueError('A API RESPONDEU, MAS O SALVAMENTO NÃO FOI CONFIRMADO. NÃO REPITA A CONSULTA; VERIFIQUE O HISTÓRICO E O PAINEL GETBYTE.') from None
    return cid
