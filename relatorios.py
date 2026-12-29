"""Exportações PDF e CSV; valores e datas já formatados para o leitor."""
from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from db import hoje, br
from marca import desenhar_logo_pdf


def pdf_tabela(empresa, titulo, colunas, registros, resumo=None, nota=None):
    buffer = BytesIO()
    largura, altura = landscape(A4)
    doc = SimpleDocTemplate(buffer, pagesize=(largura, altura), leftMargin=32, rightMargin=32, topMargin=78, bottomMargin=40, title=titulo, author=empresa)
    styles = getSampleStyleSheet()
    cell = ParagraphStyle('celula', fontName='Helvetica', fontSize=8, leading=10, wordWrap='CJK')
    header = ParagraphStyle('cabecalho', parent=cell, fontName='Helvetica-Bold', textColor=colors.white)
    story = [Paragraph(escape(titulo), styles['Heading1']), Paragraph('EMISSÃO: ' + br(hoje()), styles['Normal']), Spacer(1, 12)]
    for s in resumo or []:
        story.append(Paragraph(escape(str(s)), styles['Normal']))
    if resumo: story.append(Spacer(1, 10))
    data = [[Paragraph(escape(str(c)), header) for c in colunas]]
    for r in registros:
        data.append([Paragraph(escape(str(r.get(c,''))),cell) for c in colunas])
    if len(data)==1:
        data.append([Paragraph('SEM REGISTROS NO FILTRO.',cell)] + [''] * (len(colunas)-1))
    table = Table(data, repeatRows=1, colWidths=[doc.width / len(colunas)]*len(colunas), hAlign='LEFT')
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#163A4D')),('VALIGN',(0,0),(-1,-1),'TOP'),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white, colors.HexColor('#EFF4F6')]),('BOTTOMPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),7),('LINEBELOW',(0,0),(-1,0),1,colors.HexColor('#087F8C'))]))
    story.append(table)
    if nota:
        story.extend([Spacer(1,10), Paragraph(escape(nota), styles['Normal'])])
    def footer(canvas, document):
        if not desenhar_logo_pdf(canvas,32,altura-36,235,47):
            canvas.setFont('Helvetica-Bold',11)
            canvas.setFillColor(colors.HexColor('#0B3266'))
            canvas.drawString(32,altura-40,empresa)
        canvas.setStrokeColor(colors.HexColor('#CBD5DB'))
        canvas.line(32,altura-63,largura-32,altura-63)
        canvas.setFont('Helvetica',8)
        canvas.setFillColor(colors.HexColor('#557180'))
        canvas.drawString(32,24,empresa + '  |  USO INTERNO')
        canvas.drawRightString(largura-32,24,'PÁGINA ' + str(document.page))
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
