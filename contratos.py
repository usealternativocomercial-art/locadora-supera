"""Modelo da Locadora Supera (V2). O texto resolvido fica gravado na locação."""
from __future__ import annotations
from datetime import date, timedelta
from calendar import monthrange
from pathlib import Path
import copy
import json
import re
from io import BytesIO
from xml.sax.saxutils import escape

CONVENCIONAL='CONVENCIONAL'
PROMESSA='COM PROMESSA DE COMPRA E VENDA'
TIPOS=(CONVENCIONAL,PROMESSA)
RAZAO_SOCIAL='SUPERA RENT LOCAÇÃO DE VEICULOS'
CNPJ='54.871.493/0001-64'
MODELO_VERSAO='SUPERA-2.0'
ENDERECO_PADRAO='AVENIDA DOUTOR ABRAHAO BRICKMANN, 950, PARQUE VICENTE LEPORACE I, FRANCA/SP, 14407-310'
CIDADE_PADRAO='FRANCA/SP'
# Valores de referência do modelo enviado, em centavos (exceto percentual).
ENCARGOS={
 'devolucao': ('MULTA POR ATRASO NA DEVOLUÇÃO (R$/DIA)',10000),
 'vistoria_mensal': ('MULTA POR ATRASO NA VISTORIA PRESENCIAL (R$/DIA)',5000),
 'vistoria_semanal': ('MULTA POR ATRASO NO VÍDEO DE VISTORIA (R$/DIA)',2000),
 'protecao_terceiros': ('LIMITE DE PROTEÇÃO A TERCEIROS (R$)',1000000),
 'transferencia_pontos': ('MULTA POR PERDA DO PRAZO DE TRANSFERÊNCIA DE PONTOS (R$)',30000),
 'deposito': ('MULTA POR PERMANÊNCIA DA MOTO EM DEPÓSITO (R$/DIA)',3000),
 'acionamento_protecao': ('MULTA POR ACIONAMENTO NÃO AUTORIZADO (R$)',20000),
 'fora_area': ('MULTA POR SAÍDA DA ÁREA AUTORIZADA (R$)',15000),
 'multa_atraso': ('MULTA POR ATRASO DO ALUGUEL (R$)',1000),
 'juros_dia': ('JUROS DE ATRASO DO ALUGUEL (R$/DIA)',700),
 'lavagem': ('LAVAGEM NA DEVOLUÇÃO (R$)',2000),
 'rescisao_pct': ('MULTA DE DEVOLUÇÃO ANTECIPADA (%)',30),
 'limite_divida': ('VALOR DE DÉBITO PARA SOLICITAÇÃO DE DEVOLUÇÃO (R$)',10000),
 'multa_divida': ('MULTA POR ATRASO NA DEVOLUÇÃO POR DÉBITO (R$/DIA)',15000),
 'terceiro': ('MULTA POR CESSÃO/CONDUÇÃO NÃO AUTORIZADA POR TERCEIRO (R$)',50000),
}

def caixa(v): return str(v or '').strip().upper()
def apenas_digitos(v): return re.sub(r'\D','',str(v or ''))
def data_br(v): return date.fromisoformat(str(v)[:10]).strftime('%d/%m/%Y') if v else ''
def moeda(v): return 'R$ '+f'{int(v or 0)/100:,.2f}'.replace(',','X').replace('.',',').replace('X','.')
def documento(v):
    s=apenas_digitos(v)
    if len(s)==11: return f'{s[:3]}.{s[3:6]}.{s[6:9]}-{s[9:]}'
    if len(s)==14: return f'{s[:2]}.{s[2:5]}.{s[5:8]}/{s[8:12]}-{s[12:]}'
    return str(v or '')

def prazo_final(inicio,tipo,prazo):
    if tipo==CONVENCIONAL:
        if not 12<=prazo<=400: raise ValueError('O PRAZO CONVENCIONAL DEVE SER DE PELO MENOS 12 SEMANAS (MÁXIMO: 400).')
        return inicio+timedelta(weeks=prazo)
    if tipo==PROMESSA:
        if not 36<=prazo<=84: raise ValueError('O PRAZO COM PROMESSA DE COMPRA E VENDA DEVE SER DE PELO MENOS 36 MESES (MÁXIMO: 84).')
        ano,mes0=divmod(inicio.year*12+inicio.month-1+prazo,12)
        return date(ano,mes0+1,min(inicio.day,monthrange(ano,mes0+1)[1]))
    raise ValueError('SELECIONE UM TIPO DE CONTRATO VÁLIDO.')

def vencimentos_periodo(inicio,vencimento,fim):
    """Vencimentos semanais até o fim do prazo. Se o 1º vence na retirada,
    a data final do prazo é limite exclusivo; senão, é limite inclusivo."""
    if not inicio<=vencimento<=inicio+timedelta(days=7):
        raise ValueError('O PRIMEIRO VENCIMENTO DEVE ESTAR ENTRE A DATA DE RETIRADA E OS SETE DIAS SEGUINTES.')
    result=[]; d=vencimento
    while d<fim or (d==fim and vencimento>inicio):
        result.append(d); d+=timedelta(days=7)
    if not result or len(result)>400: raise ValueError('QUANTIDADE DE PARCELAS FORA DO LIMITE PERMITIDO.')
    return result


def _nome_pessoa(p):
    partes=[caixa(p.get('nome'))]
    for k in ('nacionalidade','estado_civil','profissao'):
        if p.get(k): partes.append(caixa(p[k]))
    doc=apenas_digitos(p.get('cpf'))
    if p.get('rg'): partes.append('RG Nº '+caixa(p['rg']))
    if doc: partes.append(('CNPJ' if len(doc)==14 else 'CPF')+' Nº '+documento(doc))
    if p.get('endereco'): partes.append('ENDEREÇO: '+caixa(p['endereco']))
    if p.get('cnh'): partes.append('CNH Nº '+caixa(p['cnh']))
    if p.get('telefone'): partes.append('TELEFONE: '+caixa(p['telefone']))
    if p.get('email'): partes.append('E-MAIL: '+caixa(p['email']))
    return ', '.join(x for x in partes if x)


def _item(num,texto,bullets=None): return {'num':num,'texto':texto,'bullets':bullets or []}
def _sec(num,titulo,itens): return {'titulo':f'CLÁUSULA {num}ª - {titulo}','itens':itens}


def montar_clausulas(d):
    """Adaptação textual do modelo fornecido. O conteúdo comum é preservado,
    com substituições de valores/localidades, datas e modalidade."""
    base=json.loads(Path(__file__).with_name('modelo_clausulas.json').read_text(encoding='utf-8'))
    tipo=d['tipo']; promessa=tipo==PROMESSA; prazo=d['prazo']; inicio=data_br(d['inicio']); fim=data_br(d['fim_minimo']); cidade=d['cidade']; locador=d['locador']; cliente=d['cliente']; moto=d['moto']; encargos=d['encargos']; fiador=d.get('fiador')
    e=lambda k:moeda(encargos[k]); v=moeda(d['valor_semanal']); caucao=moeda(d['caucao']); residual=moeda(d['valor_residual']);
    sections=[]
    p1=[_item('1.0','Pelo presente instrumento particular, as partes identificadas a seguir celebram o contrato de '+('locação de motocicleta com promessa de compra e venda.' if promessa else 'locação de motocicleta convencional.')),
        _item('1.1','LOCADOR: '+locador['razao_social']+', pessoa jurídica inscrita no CNPJ sob o nº '+locador['cnpj']+', com sede em '+locador['endereco']+'.'+(' Representante: '+locador['representante']+'.' if locador.get('representante') else '')),
        _item('1.2','LOCATÁRIO: '+_nome_pessoa(cliente)+'.'),
        _item('1.3','As partes acima identificadas têm entre si justo e acertado o presente contrato, que se regerá pelas cláusulas seguintes e pelas condições aqui descritas.')]
    if fiador:
        p1.append(_item('1.4','FIADOR: '+_nome_pessoa(fiador)+'.'))
        p1.extend(copy.deepcopy([i for i in base['1']['itens'] if i['num'] in ('1.5','1.6','1.7','1.8')]))
        for item in p1:
            item['bullets']=[b.replace('aluguéis vencidos e vencedores','aluguéis vencidos e vincendos') for b in item['bullets']]
    sections.append(_sec(1,'IDENTIFICAÇÃO DAS PARTES CONTRATANTES',p1))
    p2=[_item('2.1','O LOCADOR concede ao LOCATÁRIO o direito de uso da motocicleta abaixo identificada mediante pagamento de aluguel semanal'+(', com promessa de compra e venda ao final do prazo contratual, observadas as condições previstas neste instrumento.' if promessa else '.')),
        _item('2.2','Descrição da motocicleta:',[f"Marca: {moto['marca']}",f"Modelo: {moto['modelo']}",f"Ano/Modelo: {moto['ano']}",f"Cor: {moto['cor'] or 'NÃO INFORMADA'}",f"Placa: {moto['placa']}",f"Chassi: {moto['chassi'] or 'NÃO INFORMADO'}",f"RENAVAM: {moto['renavam'] or 'NÃO INFORMADO'}",f"Quilometragem na retirada: {d['km_saida']} KM"]),
        _item('2.3',f'O prazo mínimo de locação será de {prazo} '+('meses' if promessa else 'semanas')+f', com início em {inicio} e término do período mínimo em {fim}. '+('A possibilidade de aquisição ao término observará a cláusula 3ª.' if promessa else 'Após o prazo mínimo, a vigência poderá continuar por prazo indeterminado até a devolução ou rescisão, na forma deste contrato.')),
        copy.deepcopy(base['2']['itens'][3])]
    sections.append(_sec(2,'DO OBJETO DO CONTRATO E PRAZO DE LOCAÇÃO',p2))
    if promessa:
        p3=[_item('3.1',f'Ao final do prazo de {prazo} meses, desde que o LOCATÁRIO tenha cumprido integralmente as obrigações contratuais, incluindo o pagamento dos aluguéis previstos, ele terá o direito de adquirir a motocicleta objeto deste contrato.'),
            _item('3.2',f'O valor residual previamente acordado para a aquisição é de {residual}. O LOCATÁRIO deverá quitar esse valor, quando houver, para formalizar a transferência de propriedade.'),
            _item('3.3','A transferência de propriedade será realizada mediante a quitação do valor residual, se houver, e de eventuais encargos relacionados à motocicleta previstos neste contrato, incluindo os referentes a IPVA, licenciamento e seguro obrigatório, conforme as responsabilidades estabelecidas neste instrumento.'),
            _item('3.4','A promessa de compra e venda está condicionada ao cumprimento integral das obrigações deste contrato. A transferência será formalizada mediante a documentação necessária.')]
        sections.append(_sec(3,'DA PROMESSA DE COMPRA E VENDA',p3))
    else:
        sections.append(_sec(3,'DA NATUREZA DA LOCAÇÃO',[_item('3.1','A presente modalidade é de locação convencional, sem promessa de compra e venda da motocicleta. O pagamento dos aluguéis não implica aquisição ou transferência de propriedade do veículo.')]))
    replacements={
      '4.1': [('R$100,00 (cem reais)',e('devolucao'))],
      '5.1': [('Fortaleza-CE',cidade)],
      '5.2': [('R$50,00 (cinquenta reais)',e('vistoria_mensal'))],
      '5.4': [('R$20,00 (vinte reais)',e('vistoria_semanal'))],
      '6.8': [('R$10.000,00 (dez mil reais)',e('protecao_terceiros'))],
      '7.11': [('R$ 300,00 (trezentos reais)',e('transferencia_pontos'))],
      '7.12': [('R$30,00 (trinta reais)',e('deposito'))],
      '7.14': [('R$200,00 (duzentos reais)',e('acionamento_protecao'))],
      '7.16': [('do perímetro urbano denominado Grande Fortaleza','da área autorizada ('+d['area_autorizada']+')'),('R$150,00 (cento e cinquenta reais)',e('fora_area')),('retorno do veículo para Fortaleza','retorno do veículo para '+cidade)],
      '10.6': [('R$20,00 (vinte reais)',e('lavagem'))],
      '11.2': [('30% das diárias canceladas',str(encargos['rescisao_pct'])+'% do valor da locação correspondente ao período cancelado')],
      '11.5': [('R$100,00 (cem reais)',e('limite_divida')),('R$150,00 (cento e cinquenta reais por dia)',e('multa_divida')+' por dia')],
      '12.1': [('R$100,00 (cem reais)',e('devolucao'))],
      '13.6': [('Fortaleza - CE',cidade)],
      '13.8': [('R$ 500,00 (quinhentos reais)',e('terceiro'))],
    }
    # Pontos que necessariamente variam conforme os dados do contrato.
    dia=['segunda-feira','terça-feira','quarta-feira','quinta-feira','sexta-feira','sábado','domingo'][date.fromisoformat(d['vencimento_inicial']).weekday()]
    substitutos={
      '9.1': f'O LOCATÁRIO pagará ao LOCADOR o valor de {v}, semanalmente, com primeiro vencimento em {data_br(d["vencimento_inicial"])} e os seguintes a cada sete dias ({dia}), até as 23h59.',
      '9.2': 'O pagamento do aluguel semanal será efetuado por PIX, na chave '+d['pix']+'.' if d['pix'] else 'O pagamento do aluguel semanal será efetuado por PIX, na chave informada pelo LOCADOR ao LOCATÁRIO.',
      '9.3': f'Caso o pagamento seja feito após a data acordada, o valor sofrerá acréscimo de {e("multa_atraso")} a título de multa e de {e("juros_dia")} por dia a título de juros de atraso, conforme os valores acordados neste contrato.',
      '10.1': f'Estabelecem as partes a QUANTIA CAUÇÃO no valor total de {caucao}, a ser integralizada até o ato de retirada do veículo.' if d['caucao'] else 'Não foi estabelecida cobrança de caução neste contrato (R$ 0,00).',
      '11.1': f'O presente contrato inicia-se em {inicio}, com prazo mínimo de {prazo} '+('meses' if promessa else 'semanas')+f', observado o término do período mínimo em {fim} e as condições de vigência e rescisão previstas neste instrumento.',
    }
    for n in range(4,14):
        sec=copy.deepcopy(base[str(n)])
        for it in sec['itens']:
            num=it['num']
            if num in substitutos: it['texto']=substitutos[num]
            for a,b in replacements.get(num,[]):
                if a not in it['texto']: raise ValueError(f'TRECHO DO MODELO NÃO LOCALIZADO: {num}.')
                it['texto']=it['texto'].replace(a,b)
            # Alinhamento terminológico do modelo de motocicleta.
            it['texto']=it['texto'].replace('automóvel','motocicleta').replace('kilometragem','quilometragem')
            it['texto']=it['texto'].replace('da contratação','da locação')
            if promessa and num in ('4.1','12.1'):
                it['texto']=it['texto'].replace('Ao término do contrato, o veículo deve ser devolvido','Ao término do contrato, caso não se concretize a aquisição prevista na cláusula 3ª, o veículo deve ser devolvido')
            if num=='10.2' and not d['caucao']:
                it['texto']=it['texto'].replace('Ao término da vigência do presente contrato caberá','Se houver quantia caução constituída, ao término da vigência do presente contrato caberá')
        sections.append(sec)
    return sections


def preparar_snapshot(contrato,cliente,moto,inicio,vencimento,valor,caucao,km):
    tipo=contrato.get('tipo'); prazo=int(contrato.get('prazo',0)); fim=prazo_final(inicio,tipo,prazo)
    vencs=vencimentos_periodo(inicio,vencimento,fim)
    endereco=caixa(contrato.get('endereco_locador')); cidade=caixa(contrato.get('cidade')); area=caixa(contrato.get('area_autorizada')) or cidade
    if not endereco or not cidade: raise ValueError('INFORME ENDEREÇO DA LOCADORA E CIDADE/UF DO CONTRATO.')
    if not cliente.get('endereco'): raise ValueError('PREENCHA O ENDEREÇO COMPLETO DO LOCATÁRIO EM LOCATÁRIOS → EDITAR LOCATÁRIO.')
    if not moto.get('chassi') or not moto.get('cor'): raise ValueError('PREENCHA CHASSI E COR DA MOTO NO CADASTRO DA FROTA ANTES DE EMITIR O CONTRATO.')
    fiador=contrato.get('fiador')
    if fiador:
        fiador={k:caixa(fiador.get(k)) for k in ('nome','cpf','rg','endereco','nacionalidade','estado_civil','profissao','telefone','email')}
        fiador['cpf']=apenas_digitos(fiador['cpf'])
        if not fiador['nome'] or len(fiador['cpf'])!=11 or not fiador['endereco']: raise ValueError('INFORME NOME, CPF (11 DÍGITOS) E ENDEREÇO COMPLETO DO FIADOR.')
    encargos={k:int(contrato.get('encargos',{}).get(k,val)) for k,(_,val) in ENCARGOS.items()}
    if any(v<0 for v in encargos.values()) or encargos['rescisao_pct']>100: raise ValueError('VERIFIQUE OS VALORES DE MULTAS E ENCARGOS.')
    residual=int(contrato.get('valor_residual',0)) if tipo==PROMESSA else 0
    if valor<=0 or caucao<0 or residual<0: raise ValueError('VERIFIQUE OS VALORES DO CONTRATO.')
    data_contrato=str(contrato.get('data_contrato') or inicio)
    date.fromisoformat(data_contrato)
    d={'versao':MODELO_VERSAO,'tipo':tipo,'prazo':prazo,'inicio':str(inicio),'fim_minimo':str(fim),'vencimento_inicial':str(vencimento),'quantidade_parcelas':len(vencs),'valor_semanal':valor,'caucao':caucao,'valor_residual':residual,'km_saida':km,'data_contrato':data_contrato,'locador':{'razao_social':RAZAO_SOCIAL,'cnpj':CNPJ,'endereco':endereco,'representante':caixa(contrato.get('representante'))},'cidade':cidade,'area_autorizada':area,'pix':str(contrato.get('pix') or '').strip(),'cliente':{k:cliente.get(k,'') for k in ('nome','cpf','endereco','rg','nacionalidade','estado_civil','profissao','cnh','telefone','email')},'moto':{k:moto.get(k,'') for k in ('placa','marca','modelo','ano','cor','chassi','renavam')},'fiador':fiador,'encargos':encargos}
    d['clausulas']=montar_clausulas(d)
    return d,vencs


def gerar_contrato_pdf(d,numero,exemplo=False):
    """Renderiza a versão gravada do contrato, pronta para revisão/assinatura."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_JUSTIFY,TA_CENTER
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,KeepTogether,Table,TableStyle
    from marca import desenhar_logo_pdf
    b=BytesIO(); largura,altura=A4
    doc=SimpleDocTemplate(b,pagesize=A4,leftMargin=51,rightMargin=51,topMargin=78,bottomMargin=52,title=f'CONTRATO DE LOCAÇÃO Nº {numero:06d}',author=d['locador']['razao_social'])
    title=ParagraphStyle('tit',fontName='Helvetica-Bold',fontSize=15,leading=19,alignment=TA_CENTER,spaceAfter=13,textColor=colors.HexColor('#183B4A'))
    subtitle=ParagraphStyle('sub',fontName='Helvetica',fontSize=9.5,leading=13,alignment=TA_CENTER,spaceAfter=16,textColor=colors.HexColor('#45616D'))
    h=ParagraphStyle('heading',fontName='Helvetica-Bold',fontSize=10.5,leading=13.5,spaceBefore=13,spaceAfter=7,keepWithNext=True,textColor=colors.HexColor('#183B4A'))
    p=ParagraphStyle('body',fontName='Helvetica',fontSize=10.5,leading=15,spaceAfter=6,alignment=TA_JUSTIFY,splitLongWords=True,allowWidows=0,allowOrphans=0)
    bullet=ParagraphStyle('bullet',parent=p,leftIndent=15,firstLineIndent=-8,spaceAfter=4)
    sig=ParagraphStyle('sig',fontName='Helvetica',fontSize=10,leading=14,alignment=TA_CENTER)
    texto='CONTRATO DE LOCAÇÃO DE MOTOCICLETA'+(' COM PROMESSA DE COMPRA E VENDA' if d['tipo']==PROMESSA else '')
    story=[Paragraph(escape(texto),title),Paragraph(f'Nº {numero:06d} &nbsp; | &nbsp; '+escape(d['tipo'])+(' &nbsp; | &nbsp; EXEMPLO - DADOS FICTÍCIOS' if exemplo else ''),subtitle)]
    for sec in d['clausulas']:
        story.append(Paragraph(escape(sec['titulo']),h))
        for item in sec['itens']:
            story.append(Paragraph('<b>'+escape(item['num'])+'.</b> '+escape(item['texto']),p))
            for x in item.get('bullets',[]): story.append(Paragraph('• '+escape(x),bullet))
    # Assinaturas identificadas; o arquivo não contém ou simula assinaturas eletrônicas.
    pessoas=[('LOCADOR',d['locador']['razao_social']+' - CNPJ '+d['locador']['cnpj']),('LOCATÁRIO',d['cliente']['nome']+' - '+documento(d['cliente']['cpf']))]
    if d.get('fiador'): pessoas.append(('FIADOR',d['fiador']['nome']+' - '+documento(d['fiador']['cpf'])))
    pessoas += [('TESTEMUNHA 1',''),('TESTEMUNHA 2','')]
    assinatura=[Spacer(1,16),Paragraph(escape(d['cidade']+', '+data_br(d['data_contrato'])+'.'),p)]
    for cargo,nome in pessoas:
        assinatura.extend([Spacer(1,27),Paragraph('________________________________________',sig),Paragraph('<b>'+escape(cargo)+'</b>',sig),Paragraph(escape(nome),sig) if nome else Spacer(1,6)])
    # Agrupar o bloco completo para não dividir as assinaturas.
    story.append(KeepTogether(assinatura))
    def rodape(canvas,_):
        canvas.setStrokeColor(colors.HexColor('#CBD5DB')); canvas.line(51,altura-63,largura-51,altura-63)
        if not desenhar_logo_pdf(canvas,51,altura-36,225,45):
            canvas.setFont('Helvetica-Bold',11); canvas.setFillColor(colors.HexColor('#183B4A')); canvas.drawString(51,altura-40,'SUPERA RENT')
        canvas.setFont('Helvetica',8); canvas.setFillColor(colors.HexColor('#45616D')); canvas.drawRightString(largura-51,altura-40,f'CONTRATO Nº {numero:06d}')
        canvas.setStrokeColor(colors.HexColor('#CBD5DB')); canvas.line(51,39,largura-51,39); canvas.drawString(51,25,'EXEMPLO - DADOS FICTÍCIOS' if exemplo else 'SUPERA RENT LOCAÇÃO DE VEICULOS'); canvas.drawRightString(largura-51,25,f'PÁGINA {canvas.getPageNumber()}')
    doc.build(story,onFirstPage=rodape,onLaterPages=rodape)
    return b.getvalue()
