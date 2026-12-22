import streamlit as st
import pandas as pd
import requests
import json
import base64
import os
import glob
import math
import random
import unicodedata
import smtplib
from io import BytesIO
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from datetime import datetime, timedelta, timezone, date
try:
    from zoneinfo import ZoneInfo
except Exception:
    ZoneInfo = None
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable, Image, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

# ==============================================================================
# CONFIGURAÇÃO DA PÁGINA (TEMA DARK + AMARELO OURO)
# ==============================================================================
st.set_page_config(
    page_title="Minassal - Controle de KM",
    page_icon="🚗",
    layout="centered",
    initial_sidebar_state="collapsed"
)

st.markdown("""
    <style>
    .stApp {
        background-color: #050505;
        color: #EDEDED;
    }
    h1, h2, h3, h4 {
        color: #FFFFFF !important;
        font-weight: 900 !important;
        letter-spacing: 0.5px;
    }
    .stButton>button {
        width: 100%;
        background-color: #FDD818 !important;
        color: #000000 !important;
        font-weight: 900 !important;
        font-size: 15px !important;
        text-transform: uppercase;
        letter-spacing: 1px;
        border: none !important;
        border-radius: 4px !important;
        padding: 10px 18px !important;
        transition: all 0.2s ease-in-out;
    }
    .stButton>button:hover {
        background-color: #FFE24A !important;
        color: #000000 !important;
        transform: translateY(-1px);
    }
    div[data-testid="stExpander"] {
        background-color: #121212 !important;
        border: 1px solid #242424 !important;
        border-radius: 6px !important;
        margin-bottom: 12px;
    }
    div[data-testid="stExpander"] summary {
        color: #FFFFFF !important;
        font-weight: 700 !important;
    }
    div[data-testid="stExpander"] summary:hover {
        color: #FDD818 !important;
    }
    .stTextInput input, .stSelectbox [data-baseweb="select"] {
        background-color: #1A1A1A !important;
        color: #FFFFFF !important;
        border: 1px solid #333333 !important;
        border-radius: 4px !important;
    }
    span[data-baseweb="tag"] {
        background-color: #FDD818 !important;
        color: #000000 !important;
        font-weight: bold !important;
    }
    div[data-testid="stMetricValue"] {
        color: #FDD818 !important;
        font-weight: 900 !important;
    }
    div[data-testid="stMetricLabel"] {
        color: #A0A0A0 !important;
        text-transform: uppercase;
        font-size: 12px !important;
    }
    </style>
""", unsafe_allow_html=True)

# ==============================================================================
# DADOS DOS PROMOTORES E E-MAILS
# ==============================================================================
DADOS_PROMOTORES = {
    "Pamela Camila de Almeida Alexandrino": {
        "endereco": "Rua Doutor Rowilson Flora, 753 - Poços de Caldas/MG",
        "email": "pamelaalmeida5@icloud.com"
    },
    "Fernanda Dias Ferreira": {
        "endereco": "Rua Jorge Raimundo, 409 - Juiz de Fora/MG",
        "email": "fernandaferreira_jf@yahoo.com.br"
    },
    "Saruete Valeska Stabile de Oliveira": {
        "endereco": "Rua José Gonçalves de Souza, 105 - São José do Rio Preto/SP",
        "email": "saruetesjrp79@gmail.com"
    },
    "Carolina Rodrigues Bruno": {
        "endereco": "Rua Doutor Bernardino de Campos - São Carlos/SP",
        "email": "Crbruno27123@gmail.com"
    },
    "Madalla Teixeira Reis": {
            "endereco": "Rua Odilon Machado, 105 - Tocantins/MG",
            "email": "madallareis66@gmail.com"
        },
}

PROMOTORES = list(DADOS_PROMOTORES.keys())
SITUACOES = ['Normal', 'Férias', 'Carro Quebrado', 'Feriado', 'Atestado Médico', 'Folga', 'Falta']
EMAIL_PRINCIPAL = "benedito.bandola@minassal.com.br"
EMAIL_ADRIANA = "adriana@minassal.com.br"
EMAIL_REMETENTE = "beneditobandola@gmail.com"
VALOR_KM_TAXA = 1.17
ARQUIVO_JSON_GERAL = "historico_km_geral.json"
ARQUIVO_JSON_STATUS_PROMOTORES = "promotores_status.json"
# Quem ja entra desabilitado na primeira vez (antes de existir o arquivo de status)
PROMOTORES_DESABILITADOS_PADRAO = {"Madalla Teixeira Reis"}
NOME_LOGOTIPO = "MINASSAL_LOGOS-04.png"

# ==============================================================================
# AUXILIARES DE FORMATAÇÃO E CÁLCULOS (CALENDÁRIO EXATO ISO)
# ==============================================================================
def str_br_para_float(val):
    if not val:
        return 0.0
    s = str(val).strip().replace("R$", "").strip()
    if not s:
        return 0.0
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except (ValueError, TypeError):
        return 0.0

def float_para_str_br(val):
    try:
        return f"{float(val):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (ValueError, TypeError):
        return "0,00"

def calcular_intervalo_semana(num_semana, ano=None):
    if ano is None:
        ano = datetime.now().year
    primeiro_dia_ano = datetime(ano, 1, 4)
    inicio_ano_iso = primeiro_dia_ano - timedelta(days=primeiro_dia_ano.weekday())
    segunda = inicio_ano_iso + timedelta(weeks=num_semana - 1)
    domingo = segunda + timedelta(days=6)
    return segunda, domingo

def obter_semana_padrao_inteligente():
    agora = datetime.now()
    semana_padrao = agora.isocalendar()[1]
    if agora.weekday() == 0 and agora.hour < 12:
        semana_padrao -= 1
        if semana_padrao < 1:
            semana_padrao = 52
    return semana_padrao

# ==============================================================================
# MODO ESPECIAL - ULTIMA SEMANA DO ANO (21 E 22/12/2026)
# ==============================================================================
CHAVE_MODO_ESPECIAL = "_modo_especial_ultima_semana"
OBS_ULTIMA_SEMANA = "Última semana do ano — pagamento antecipado da quilometragem da semana passada e desta, por motivo das férias coletivas a partir de 23/12."
DATA_SEGUNDA_ESPECIAL = date(2026, 12, 21)
DATA_TERCA_ESPECIAL = date(2026, 12, 22)

def hoje_brasilia():
    try:
        if ZoneInfo is not None:
            return datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    except Exception:
        pass
    return datetime.now(timezone(timedelta(hours=-3))).date()

def semana_especial_ativa(modo_ligado, segunda_semana):
    """True somente com o modo ligado E na semana que comeca em 21/12/2026."""
    if not modo_ligado:
        return False
    data_segunda = segunda_semana.date() if isinstance(segunda_semana, datetime) else segunda_semana
    return data_segunda == DATA_SEGUNDA_ESPECIAL

def envio_especial_liberado(modo_ligado, segunda_semana, hoje=None):
    """Fora da semana especial (ou modo desligado) libera; nela, so 21 e 22/12/2026."""
    if not semana_especial_ativa(modo_ligado, segunda_semana):
        return True
    if hoje is None:
        hoje = hoje_brasilia()
    return hoje in (DATA_SEGUNDA_ESPECIAL, DATA_TERCA_ESPECIAL)

# ==============================================================================
# CORRECAO DA QUILOMETRAGEM DA SEMANA PASSADA
# ==============================================================================
OBS_CORRECAO_SEMANA_PASSADA = "Correção de quilometragem da semana passada."

def segunda_da_data(data_ref):
    """Segunda-feira da semana ISO que contem a data informada."""
    if isinstance(data_ref, datetime):
        data_ref = data_ref.date()
    return data_ref - timedelta(days=data_ref.weekday())

def resolver_segunda_semana(num_semana, hoje=None):
    """Segunda-feira da semana selecionada, resolvendo a virada de ano.

    O numero da semana sozinho e ambiguo na virada (ex.: semana 53 do ano
    anterior x semana 1 do ano novo), entao escolhe, entre os anos ISO
    vizinhos, a segunda-feira mais proxima da semana atual.
    """
    if hoje is None:
        hoje = hoje_brasilia()
    segunda_atual = segunda_da_data(hoje)
    candidatos = []
    for ano_iso in (hoje.year - 1, hoje.year, hoje.year + 1):
        try:
            candidatos.append(date.fromisocalendar(ano_iso, int(num_semana), 1))
        except ValueError:
            continue
    if not candidatos:
        segunda, _ = calcular_intervalo_semana(num_semana)
        return segunda.date()
    return min(candidatos, key=lambda d: abs((d - segunda_atual).days))

def classificar_semana_promotor(segunda_selecionada, hoje=None):
    """Classifica a semana selecionada comparando segundas-feiras.

    Retorna "passada" (semana imediatamente anterior, corrigivel),
    "encerrada" (anterior a semana passada, bloqueada para o promotor)
    ou "normal" (semana atual ou futura, fluxo de sempre).
    """
    if hoje is None:
        hoje = hoje_brasilia()
    if isinstance(segunda_selecionada, datetime):
        segunda_selecionada = segunda_selecionada.date()
    segunda_atual = segunda_da_data(hoje)
    segunda_passada = segunda_atual - timedelta(days=7)
    if segunda_selecionada == segunda_passada:
        return "passada"
    if segunda_selecionada < segunda_passada:
        return "encerrada"
    return "normal"

# ==============================================================================
# RODAPÉ DE PROTEÇÃO E AUTORIA
# ==============================================================================
def adicionar_rodape(canvas, doc):
    canvas.saveState()
    canvas.setFont('Helvetica', 8)
    canvas.setFillColor(colors.HexColor('#666666'))
    texto_rodape = "Desenvolvido por Benedito Bandola"
    canvas.drawRightString(doc.pagesize[0] - 30, 15, texto_rodape)
    canvas.restoreState()

# ==============================================================================
# GERAÇÃO DO PDF EXECUTIVO (COM DECLARAÇÃO FORMAL DE RESPONSABILIDADE)
# ==============================================================================
def gerar_pdf_resumo_financeiro(promotor_nome, semana_num, payload_dados, caminho_pdf_saida):
    doc = SimpleDocTemplate(
        caminho_pdf_saida, 
        pagesize=A4, 
        rightMargin=30, 
        leftMargin=30, 
        topMargin=30, 
        bottomMargin=30
    )
    
    is_teste = payload_dados.get("is_teste", False)
    titulo_sufixo = " [TESTE / SIMULAÇÃO]" if is_teste else ""

    estilo_titulo = ParagraphStyle('T', fontName='Helvetica-Bold', fontSize=13, textColor=colors.HexColor('#0B2545'), alignment=0)
    estilo_sub = ParagraphStyle('S', fontName='Helvetica-Bold', fontSize=9.5, textColor=colors.HexColor('#333333'), alignment=0)
    estilo_th = ParagraphStyle('TH', fontName='Helvetica-Bold', fontSize=9, textColor=colors.white, alignment=1)
    estilo_td = ParagraphStyle('TD', fontName='Helvetica', fontSize=8.5, textColor=colors.HexColor('#222222'), alignment=1)
    estilo_td_l = ParagraphStyle('TDL', parent=estilo_td, alignment=0)
    estilo_th_tot = ParagraphStyle('THTOT', fontName='Helvetica-Bold', fontSize=8.5, textColor=colors.HexColor('#134074'), alignment=1)

    elementos = []

    col_dir_elementos = [
        Paragraph(f"<b>MINASSAL CONTROLE DE REEMBOLSO{titulo_sufixo}</b>", estilo_titulo),
        Spacer(1, 3),
        Paragraph(f"RESUMO FINANCEIRO — Semana {semana_num} de {datetime.now().year}", estilo_sub),
        Spacer(1, 3),
        Paragraph(f"<b>Promotor(a):</b> {promotor_nome}", ParagraphStyle('P', fontName='Helvetica', fontSize=8.5, textColor=colors.HexColor('#444444')))
    ]

    if os.path.exists(NOME_LOGOTIPO):
        try:
            logo = Image(NOME_LOGOTIPO, width=110, height=45, preserveAspectRatio=True)
            logo.hAlign = 'LEFT'
            t_cabecalho = Table([[logo, col_dir_elementos]], colWidths=[140, 642])
        except Exception:
            t_cabecalho = Table([["", col_dir_elementos]], colWidths=[140, 642])
    else:
        t_cabecalho = Table([["", col_dir_elementos]], colWidths=[140, 642])

    t_cabecalho.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('ALIGN', (0,0), (0,0), 'LEFT'),
        ('BOTTOMPADDING', (0,0), (-1,-1), 0),
        ('TOPPADDING', (0,0), (-1,-1), 0),
    ]))

    elementos.append(t_cabecalho)
    elementos.append(Spacer(1, 8))
    elementos.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#134074'), spaceAfter=10))

    tabela_dados = [[
        Paragraph("DATA", estilo_th),
        Paragraph("SITUAÇÃO", estilo_th),
        Paragraph("KM RODADO", estilo_th),
        Paragraph("REEMBOLSO", estilo_th),
    ]]

    soma_km_total = 0.0
    soma_reemb_total = 0.0

    for d in payload_dados.get("detalhes", []):
        km_d = d.get("km", 0.0)
        reemb_d = km_d * VALOR_KM_TAXA
        soma_km_total += km_d
        soma_reemb_total += reemb_d
        tabela_dados.append([
            Paragraph(d.get("data", ""), estilo_td),
            Paragraph(d.get("sit", "Normal"), estilo_td),
            Paragraph(f"{float_para_str_br(km_d)}", estilo_td),
            Paragraph(f"R$ {float_para_str_br(reemb_d)}", estilo_td),
        ])

    tabela_dados.append([
        Paragraph("<b>TOTAL GERAL</b>", estilo_th_tot),
        Paragraph("-", estilo_th_tot),
        Paragraph(f"<b>{float_para_str_br(soma_km_total)} km</b>", estilo_th_tot),
        Paragraph(f"<b>R$ {float_para_str_br(soma_reemb_total)}</b>", estilo_th_tot),
    ])

    t = Table(tabela_dados, colWidths=[100, 150, 110, 143])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#134074')),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CCCCCC')),
        ('BACKGROUND', (0, 1), (-1, -2), colors.HexColor('#FAFAFA')),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#EAEAEA')),
    ]))
    elementos.append(t)
    elementos.append(Spacer(1, 15))

    elementos.append(Paragraph("<b>DESPESAS EXTRAS REEMBOLSÁVEIS:</b>", ParagraphStyle('DE', fontName='Helvetica-Bold', fontSize=9.5, textColor=colors.HexColor('#134074'))))
    elementos.append(Spacer(1, 5))

    gastos = payload_dados.get("gastos_extras", [])
    if gastos:
        tabela_gastos = [[Paragraph("DATA", estilo_th), Paragraph("DESCRIÇÃO", estilo_th), Paragraph("VALOR", estilo_th)]]
        soma_gastos_total = 0.0
        for g in gastos:
            val_g = g.get('valor', 0.0)
            soma_gastos_total += val_g
            tabela_gastos.append([
                Paragraph(g.get("data", ""), estilo_td),
                Paragraph(g.get("desc", ""), estilo_td_l),
                Paragraph(f"R$ {float_para_str_br(val_g)}", estilo_td),
            ])
        
        tabela_gastos.append([
            Paragraph("<b>TOTAL DESPESAS</b>", estilo_th_tot),
            Paragraph("-", estilo_th_tot),
            Paragraph(f"<b>R$ {float_para_str_br(soma_gastos_total)}</b>", estilo_th_tot),
        ])

        tg = Table(tabela_gastos, colWidths=[100, 250, 153])
        tg.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#134074')),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CCCCCC')),
            ('BACKGROUND', (0, 1), (-1, -2), colors.HexColor('#FAFAFA')),
            ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#EAEAEA')),
        ]))
        elementos.append(tg)
    else:
        elementos.append(Paragraph("Nenhuma despesa extra registrada.", ParagraphStyle('NDE', fontName='Helvetica-Oblique', fontSize=8.5, textColor=colors.HexColor('#666666'))))

    obs_adriana = payload_dados.get("observacao_adriana", "")
    if obs_adriana.strip():
        elementos.append(Spacer(1, 15))
        elementos.append(Paragraph("<b>OBSERVAÇÃO / JUSTIFICATIVA (BENEDITO PARA ADRIANA):</b>", ParagraphStyle('OBL', fontName='Helvetica-Bold', fontSize=9, textColor=colors.HexColor('#134074'))))
        elementos.append(Spacer(1, 3))
        elementos.append(Paragraph(obs_adriana, ParagraphStyle('OBT', fontName='Helvetica-Oblique', fontSize=8.5, textColor=colors.HexColor('#333333'))))

    obs_ultima_semana = payload_dados.get("observacao_ultima_semana", "")
    if obs_ultima_semana.strip():
        elementos.append(Spacer(1, 15))
        elementos.append(Paragraph("<b>OBSERVAÇÃO — ÚLTIMA SEMANA DO ANO:</b>", ParagraphStyle('OBUS', fontName='Helvetica-Bold', fontSize=9, textColor=colors.HexColor('#134074'))))
        elementos.append(Spacer(1, 3))
        elementos.append(Paragraph(obs_ultima_semana, ParagraphStyle('OBUST', fontName='Helvetica-Oblique', fontSize=8.5, textColor=colors.HexColor('#333333'))))

    obs_correcao = payload_dados.get("observacao_correcao_semana_passada", "")
    if obs_correcao.strip():
        elementos.append(Spacer(1, 15))
        elementos.append(Paragraph("<b>OBSERVAÇÃO — CORREÇÃO:</b>", ParagraphStyle('OBCOR', fontName='Helvetica-Bold', fontSize=9, textColor=colors.HexColor('#134074'))))
        elementos.append(Spacer(1, 3))
        elementos.append(Paragraph(obs_correcao, ParagraphStyle('OBCORT', fontName='Helvetica-Oblique', fontSize=8.5, textColor=colors.HexColor('#333333'))))

    elementos.append(Spacer(1, 15))

    total_geral = payload_dados.get("valor_total", 0.0)
    estilo_total = ParagraphStyle('TOT', fontName='Helvetica-Bold', fontSize=12, textColor=colors.HexColor('#134074'), alignment=2)
    elementos.append(Paragraph(f"VALOR TOTAL A PAGAR: R$ {float_para_str_br(total_geral)}", estilo_total))

    elementos.append(Spacer(1, 15))
    estilo_resp = ParagraphStyle('RESP', fontName='Helvetica', fontSize=8, textColor=colors.HexColor('#444444'), alignment=0)
    texto_declaracao = (
        f"<b>DECLARAÇÃO DE RESPONSABILIDADE:</b> Documento submetido e validado eletronicamente "
        f"pelo(a) colaborador(a) <b>{promotor_nome}</b>, o(a) qual assume total e integral responsabilidade "
        f"pela veracidade, exatidão e conformidade das informações operacionais e financeiras aqui prestadas."
    )
    elementos.append(Paragraph(texto_declaracao, estilo_resp))

    doc.build(elementos, onFirstPage=adicionar_rodape, onLaterPages=adicionar_rodape)

# ==============================================================================
# FUNÇÃO DE ENVIO DE E-MAIL COM ANEXO PDF
# ==============================================================================
def enviar_email_com_pdf(promotor_nome, semana_num, intervalo, payload_dados):
    destinatario_promotor = DADOS_PROMOTORES.get(promotor_nome, {}).get("email", "")
    destinatarios = [EMAIL_PRINCIPAL, EMAIL_ADRIANA]
    if destinatario_promotor:
        destinatarios.append(destinatario_promotor)

    smtp_password = st.secrets.get("SMTP_PASSWORD", "")
    if not smtp_password:
        return False, "Senha SMTP não configurada nos Secrets."

    is_teste = payload_dados.get("is_teste", False)
    sufixo_assunto = " [TESTE]" if is_teste else ""

    nome_arq_pdf = f"Resumo_Financeiro_Semana_{semana_num}_{promotor_nome.replace(' ', '_')}.pdf"
    gerar_pdf_resumo_financeiro(promotor_nome, semana_num, payload_dados, nome_arq_pdf)

    assunto = f"[Minassal KM]{sufixo_assunto} Relatório de Reembolso - Semana {semana_num} - {promotor_nome}"
    
    obs_adriana = payload_dados.get("observacao_adriana", "")
    bloco_obs_email = ""
    if obs_adriana.strip():
        bloco_obs_email = (
            '<div style="background-color: #FFF9E6; border-left: 4px solid #FDD818; padding: 10px; margin: 15px 0;">'
            '<p style="margin: 0; font-size: 13px; color: #333;"><b>💬 Observação do Benedito para Adriana:</b></p>'
            f'<p style="margin: 5px 0 0 0; font-size: 13px; color: #444; font-style: italic;">{obs_adriana}</p>'
            '</div>'
        )

    obs_ultima_semana = payload_dados.get("observacao_ultima_semana", "")
    bloco_obs_ultima_semana = ""
    if obs_ultima_semana.strip():
        bloco_obs_ultima_semana = (
            '<div style="background-color: #EAF1FB; border-left: 4px solid #134074; padding: 10px; margin: 15px 0;">'
            '<p style="margin: 0; font-size: 13px; color: #333;"><b>📌 Última semana do ano:</b></p>'
            f'<p style="margin: 5px 0 0 0; font-size: 13px; color: #444; font-style: italic;">{obs_ultima_semana}</p>'
            '</div>'
        )

    obs_correcao = payload_dados.get("observacao_correcao_semana_passada", "")
    bloco_obs_correcao = ""
    if obs_correcao.strip():
        bloco_obs_correcao = (
            '<div style="background-color: #EAF1FB; border-left: 4px solid #134074; padding: 10px; margin: 15px 0;">'
            '<p style="margin: 0; font-size: 13px; color: #333;"><b>✏️ Correção:</b></p>'
            f'<p style="margin: 5px 0 0 0; font-size: 13px; color: #444; font-style: italic;">{obs_correcao}</p>'
            '</div>'
        )

    corpo_html = f"""
    <html>
      <body style="font-family: Arial, sans-serif; color: #333;">
        <h2 style="color: #134074;">Minassal - Fechamento de KM e Reembolso {sufixo_assunto}</h2>
        <p><b>Promotor(a):</b> {promotor_nome}</p>
        <p><b>Semana de Referência:</b> Semana {semana_num} ({intervalo})</p>
        <hr/>
        {bloco_obs_correcao}
        {bloco_obs_ultima_semana}
        {bloco_obs_email}
        <p>Segue em anexo o resumo financeiro executivo em PDF contendo o detalhamento de KM e despesas extras.</p>
        <p><b>Valor Total a Pagar: R$ {float_para_str_br(payload_dados['valor_total'])}</b></p>
        <p style="font-size: 11px; color: #777; margin-top: 20px;">E-mail automático enviado pelo sistema de Controle de KM da Minassal.</p>
        <p style="font-size: 10px; color: #888; border-top: 1px solid #eee; margin-top: 15px; padding-top: 5px;">Desenvolvido por Benedito Bandola</p>
      </body>
    </html>
    """

    msg = MIMEMultipart()
    msg["Subject"] = assunto
    msg["From"] = EMAIL_REMETENTE
    msg["To"] = ", ".join(destinatarios)
    msg.attach(MIMEText(corpo_html, "html"))

    try:
        with open(nome_arq_pdf, "rb") as f:
            part = MIMEBase("application", "octet-stream")
            part.set_payload(f.read())
        encoders.encode_base64(part)
        part.add_header("Content-Disposition", f"attachment; filename= {nome_arq_pdf}")
        msg.attach(part)
    except Exception as e:
        return False, f"Erro ao anexar PDF: {e}"

    try:
        server = smtplib.SMTP("smtp.gmail.com", 587)
        server.starttls()
        server.login(EMAIL_REMETENTE, smtp_password)
        server.sendmail(EMAIL_REMETENTE, destinatarios, msg.as_string())
        server.quit()
        if os.path.exists(nome_arq_pdf):
            os.remove(nome_arq_pdf)
        return True, "E-mail com PDF enviado com sucesso!"
    except Exception as e:
        return False, str(e)

# ==============================================================================
# FUNÇÃO DE NOTIFICAÇÃO DE AUDITORIA (EXCLUSÃO / RECLASSIFICAÇÃO PARA ADRIANA)
# ==============================================================================
def enviar_email_aviso_auditoria(assunto_acao, mensagem_detalhe):
    smtp_password = st.secrets.get("SMTP_PASSWORD", "")
    if not smtp_password:
        return

    destinatarios = [EMAIL_PRINCIPAL, EMAIL_ADRIANA]
    assunto = f"[Minassal KM - AUDITORIA] {assunto_acao}"
    
    corpo_html = f"""
    <html>
      <body style="font-family: Arial, sans-serif; color: #333;">
        <h2 style="color: #134074;">Aviso de Alteração / Auditoria no Sistema de KM</h2>
        <p><b>Ação Realizada por:</b> Benedito Bandola (Administrador)</p>
        <hr/>
        <p>{mensagem_detalhe}</p>
        <p style="font-size: 11px; color: #777; margin-top: 20px;">E-mail automático de segurança do sistema de Controle de KM.</p>
        <p style="font-size: 10px; color: #888; border-top: 1px solid #eee; margin-top: 15px; padding-top: 5px;">Desenvolvido por Benedito Bandola</p>
      </body>
    </html>
    """

    msg = MIMEMultipart()
    msg["Subject"] = assunto
    msg["From"] = EMAIL_REMETENTE
    msg["To"] = ", ".join(destinatarios)
    msg.attach(MIMEText(corpo_html, "html"))

    try:
        server = smtplib.SMTP("smtp.gmail.com", 587)
        server.starttls()
        server.login(EMAIL_REMETENTE, smtp_password)
        server.sendmail(EMAIL_REMETENTE, destinatarios, msg.as_string())
        server.quit()
    except Exception:
        pass


# ==============================================================================
# RELATÓRIO CONSOLIDADO PARA ADRIANA — SEMANAS 51 E 52 (FÉRIAS COLETIVAS)
# ==============================================================================
TEXTO_FERIAS_51_52 = (
    "Por motivo das férias coletivas a partir de 23/12/2026, o pagamento da "
    "quilometragem das semanas 51 e 52 foi antecipado e reunido neste único "
    "relatório. A semana 52 contempla somente segunda-feira (21/12/2026) e "
    "terça-feira (22/12/2026)."
)

def _totais_registro_km(dados):
    """Totais de um registro semanal, com fallback para a soma dos detalhes."""
    if not dados:
        return {"km": 0.0, "valor_km": 0.0, "extras": 0.0, "total": 0.0}
    km = dados.get("km_total")
    if km is None:
        km = sum(float(d.get("km", 0.0) or 0.0) for d in dados.get("detalhes", []))
    extras = dados.get("valor_extras")
    if extras is None:
        extras = sum(float(g.get("valor", 0.0) or 0.0) for g in dados.get("gastos_extras", []))
    valor_km = dados.get("valor_km")
    if valor_km is None:
        valor_km = float(km) * VALOR_KM_TAXA
    total = dados.get("valor_total")
    if total is None:
        total = float(valor_km) + float(extras)
    return {"km": float(km), "valor_km": float(valor_km), "extras": float(extras), "total": float(total)}

def consolidar_semanas_51_52(historico, promotores):
    """Junta, por promotor, os registros das semanas 51 e 52.

    Semana sem lançamento entra como None (pendente), sem inventar valores.
    """
    consolidado = []
    for nome in promotores:
        semanas = {}
        for num in ("51", "52"):
            dados = None
            for registro in (historico or {}).values():
                if registro.get("promotor") == nome and str(registro.get("semana_ref")) == num:
                    dados = registro
                    break
            semanas[num] = dados
        t51 = _totais_registro_km(semanas["51"])
        t52 = _totais_registro_km(semanas["52"])
        consolidado.append({
            "promotor": nome,
            "semanas": semanas,
            "totais": {"51": t51, "52": t52},
            "km_total": t51["km"] + t52["km"],
            "extras_total": t51["extras"] + t52["extras"],
            "valor_total": t51["total"] + t52["total"],
        })
    return consolidado


# Segundas-feiras das semanas 51 e 52 de 2026 (férias coletivas)
SEGUNDAS_SEMANAS_51_52 = {51: date(2026, 12, 14), 52: date(2026, 12, 21)}

def montar_registro_editado_admin(promotor_nome, semana_num, detalhes_dias, gastos_extras,
                                  registro_existente=None, modo_especial_ligado=False):
    """Monta o registro semanal editado pelo gestor, como se o promotor tivesse
    finalizado: status FINALIZADO e totais recalculados igual ao fluxo dele."""
    semana_num = int(semana_num)
    existente = registro_existente or {}
    segunda = SEGUNDAS_SEMANAS_51_52.get(semana_num) or resolver_segunda_semana(semana_num)
    domingo = segunda + timedelta(days=6)
    km_total = sum(float(d.get("km", 0.0) or 0.0) for d in detalhes_dias)
    valor_km = km_total * VALOR_KM_TAXA
    valor_extras = sum(float(g.get("valor", 0.0) or 0.0) for g in gastos_extras)
    obs_ultima = existente.get("observacao_ultima_semana", "")
    if semana_especial_ativa(modo_especial_ligado, segunda):
        obs_ultima = OBS_ULTIMA_SEMANA
    return {
        "id": existente.get("id", int(datetime.now().timestamp())),
        "semana_ref": str(semana_num),
        "intervalo_datas": f"{segunda.strftime('%d/%m/%Y')} a {domingo.strftime('%d/%m/%Y')}",
        "promotor": promotor_nome,
        "status": "FINALIZADO",
        "is_teste": False,
        "km_total": km_total,
        "valor_km": valor_km,
        "valor_extras": valor_extras,
        "valor_total": valor_km + valor_extras,
        "gastos_extras": [
            {"data": g.get("data", ""), "desc": g.get("desc", ""), "valor": float(g.get("valor", 0.0) or 0.0)}
            for g in gastos_extras
        ],
        "detalhes": detalhes_dias,
        "observacao_adriana": existente.get("observacao_adriana", ""),
        "observacao_ultima_semana": obs_ultima,
        "correcao_semana_passada": bool(existente.get("correcao_semana_passada")),
        "observacao_correcao_semana_passada": existente.get("observacao_correcao_semana_passada", ""),
    }

def aplicar_edicao_despesas_registro(registro_existente, gastos_extras):
    """Devolve copia do registro com as despesas extras substituidas.

    Recalcula somente valor_extras e valor_total (valor_km existente +
    novas despesas). KM, detalhes diarios, status (inclusive FINALIZADO)
    e demais campos ficam exatamente como estavam.
    """
    registro = dict(registro_existente or {})
    gastos_limpos = [
        {"data": str(g.get("data", "")).strip(),
         "desc": str(g.get("desc", "")).strip(),
         "valor": float(g.get("valor", 0.0) or 0.0)}
        for g in gastos_extras
    ]
    valor_extras = sum(g["valor"] for g in gastos_limpos)
    valor_km = registro.get("valor_km")
    if valor_km is None:
        valor_km = _totais_registro_km(registro)["valor_km"]
        registro["valor_km"] = float(valor_km)
    registro["gastos_extras"] = gastos_limpos
    registro["valor_extras"] = valor_extras
    registro["valor_total"] = float(valor_km) + valor_extras
    return registro

def gerar_pdf_relatorio_adriana_51_52(consolidado, destino, promotor_individual=None):
    """PDF semanas 51+52 para a Adriana, em A4 paisagem para caber tudo sem
    abreviar nem apertar. destino: caminho ou BytesIO."""
    doc = SimpleDocTemplate(destino, pagesize=landscape(A4), rightMargin=30, leftMargin=30, topMargin=32, bottomMargin=32)
    estilo_titulo = ParagraphStyle('TA', fontName='Helvetica-Bold', fontSize=16, leading=19, textColor=colors.HexColor('#0B2545'))
    estilo_sub = ParagraphStyle('SA', fontName='Helvetica-Bold', fontSize=11, leading=14, textColor=colors.HexColor('#333333'))
    estilo_txt = ParagraphStyle('TXA', fontName='Helvetica', fontSize=10, leading=15, textColor=colors.HexColor('#222222'))
    estilo_th = ParagraphStyle('THA', fontName='Helvetica-Bold', fontSize=9, leading=12, textColor=colors.white, alignment=1)
    estilo_td = ParagraphStyle('TDA', fontName='Helvetica', fontSize=9.5, leading=12.5, textColor=colors.HexColor('#222222'), alignment=1)
    estilo_td_l = ParagraphStyle('TDLA', parent=estilo_td, alignment=0)
    estilo_tot = ParagraphStyle('TOTA', fontName='Helvetica-Bold', fontSize=9.5, leading=12.5, textColor=colors.HexColor('#134074'), alignment=1)
    estilo_tot_l = ParagraphStyle('TOTLA', parent=estilo_tot, alignment=0)
    estilo_secao = ParagraphStyle('SECA', fontName='Helvetica-Bold', fontSize=12.5, leading=15, textColor=colors.HexColor('#134074'))
    elementos = []

    titulo_relatorio = ("RELATÓRIO INDIVIDUAL — SEMANAS 51 E 52 DE 2026" if promotor_individual
                        else "RELATÓRIO CONSOLIDADO — SEMANAS 51 E 52 DE 2026")
    subtitulo_relatorio = (f"Para: Adriana — {promotor_individual} — pagamento antecipado por motivo das férias coletivas"
                           if promotor_individual
                           else "Para: Adriana — pagamento antecipado por motivo das férias coletivas")
    col_dir = [
        Paragraph("<b>MINASSAL CONTROLE DE REEMBOLSO</b>", estilo_titulo),
        Spacer(1, 3),
        Paragraph(titulo_relatorio, estilo_sub),
        Spacer(1, 3),
        Paragraph(subtitulo_relatorio, ParagraphStyle('PA', fontName='Helvetica', fontSize=9.5, leading=12.5, textColor=colors.HexColor('#444444'))),
    ]
    if os.path.exists(NOME_LOGOTIPO):
        try:
            logo = Image(NOME_LOGOTIPO, width=110, height=45, preserveAspectRatio=True)
            logo.hAlign = 'LEFT'
            t_cab = Table([[logo, col_dir]], colWidths=[140, 642])
        except Exception:
            t_cab = Table([["", col_dir]], colWidths=[140, 642])
    else:
        t_cab = Table([["", col_dir]], colWidths=[140, 642])
    t_cab.setStyle(TableStyle([('VALIGN', (0,0), (-1,-1), 'MIDDLE'), ('BOTTOMPADDING', (0,0), (-1,-1), 0), ('TOPPADDING', (0,0), (-1,-1), 0)]))
    elementos.append(t_cab)
    elementos.append(Spacer(1, 8))
    elementos.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#134074'), spaceAfter=10))
    texto_ferias_pdf = (TEXTO_FERIAS_51_52.replace("neste único relatório", "neste relatório")
                        if promotor_individual else TEXTO_FERIAS_51_52)
    elementos.append(Paragraph(texto_ferias_pdf, estilo_txt))
    elementos.append(Spacer(1, 12))
    elementos.append(Paragraph("RESUMO DO PROMOTOR" if promotor_individual else "RESUMO GERAL POR PROMOTOR", estilo_secao))
    elementos.append(Spacer(1, 5))

    def status_semana(dados):
        if not dados:
            return "Não lançado"
        return str(dados.get("status", "RASCUNHO")).title()

    linhas = [[Paragraph(c, estilo_th) for c in ["PROMOTOR", "KM SEMANA 51", "KM SEMANA 52", "TOTAL DE KM", "DESPESAS EXTRAS", "TOTAL A PAGAR", "SITUAÇÃO"]]]
    soma_km = soma_extras = soma_total = 0.0
    for item in consolidado:
        soma_km += item["km_total"]; soma_extras += item["extras_total"]; soma_total += item["valor_total"]
        linhas.append([
            Paragraph(item["promotor"], estilo_td_l),
            Paragraph(float_para_str_br(item["totais"]["51"]["km"]) if item["semanas"]["51"] else "—", estilo_td),
            Paragraph(float_para_str_br(item["totais"]["52"]["km"]) if item["semanas"]["52"] else "—", estilo_td),
            Paragraph(float_para_str_br(item["km_total"]), estilo_td),
            Paragraph(f"R$ {float_para_str_br(item['extras_total'])}", estilo_td),
            Paragraph(f"R$ {float_para_str_br(item['valor_total'])}", estilo_td),
            Paragraph(f"Semana 51: {status_semana(item['semanas']['51'])}<br/>Semana 52: {status_semana(item['semanas']['52'])}", estilo_td_l),
        ])
    linhas.append([
        Paragraph("<b>TOTAL</b>" if promotor_individual else "<b>TOTAL GERAL</b>", estilo_tot_l), Paragraph("-", estilo_tot), Paragraph("-", estilo_tot),
        Paragraph(f"<b>{float_para_str_br(soma_km)} km</b>", estilo_tot),
        Paragraph(f"<b>R$ {float_para_str_br(soma_extras)}</b>", estilo_tot),
        Paragraph(f"<b>R$ {float_para_str_br(soma_total)}</b>", estilo_tot), Paragraph("-", estilo_tot),
    ])
    t_resumo = Table(linhas, colWidths=[185, 88, 88, 85, 112, 94, 130], repeatRows=1)
    t_resumo.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#134074')),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#CCCCCC')),
        ('BACKGROUND', (0,1), (-1,-2), colors.HexColor('#FAFAFA')),
        ('BACKGROUND', (0,-1), (-1,-1), colors.HexColor('#EAEAEA')),
        ('TOPPADDING', (0,0), (-1,-1), 6), ('BOTTOMPADDING', (0,0), (-1,-1), 6),
        ('LEFTPADDING', (0,0), (-1,-1), 8), ('RIGHTPADDING', (0,0), (-1,-1), 8),
    ]))
    elementos.append(t_resumo)
    elementos.append(Spacer(1, 10))
    rotulo_total_pdf = (f"VALOR TOTAL A PAGAR — {promotor_individual.upper()} (SEMANAS 51 + 52)"
                        if promotor_individual else "VALOR TOTAL GERAL A PAGAR (SEMANAS 51 + 52)")
    elementos.append(Paragraph(f"{rotulo_total_pdf}: R$ {float_para_str_br(soma_total)}",
                               ParagraphStyle('VTGA', fontName='Helvetica-Bold', fontSize=12.5, textColor=colors.HexColor('#134074'), alignment=2)))

    for item in consolidado:
        elementos.append(PageBreak())
        elementos.append(Paragraph(item["promotor"].upper(), estilo_secao))
        elementos.append(Spacer(1, 4))
        for num in ("51", "52"):
            dados = item["semanas"][num]
            tot = item["totais"][num]
            intervalo = (dados or {}).get("intervalo_datas", "")
            titulo_sem = f"Semana {num}" + (f" ({intervalo})" if intervalo else "") + f" — {status_semana(dados)}"
            elementos.append(Paragraph(titulo_sem, estilo_sub))
            elementos.append(Spacer(1, 4))
            if not dados:
                elementos.append(Paragraph("Sem lançamento registrado nesta semana (pendente).", ParagraphStyle('PEND', fontName='Helvetica-Oblique', fontSize=9.5, textColor=colors.HexColor('#AA3333'))))
                elementos.append(Spacer(1, 10))
                continue
            tabela = [[Paragraph(c, estilo_th) for c in ["DATA", "SITUAÇÃO", "QUILOMETRAGEM RODADA", "VALOR DO REEMBOLSO"]]]
            for d in dados.get("detalhes", []):
                km_d = float(d.get("km", 0.0) or 0.0)
                tabela.append([
                    Paragraph(str(d.get("data", "")), estilo_td),
                    Paragraph(str(d.get("sit", "Normal")), estilo_td),
                    Paragraph(float_para_str_br(km_d), estilo_td),
                    Paragraph(f"R$ {float_para_str_br(km_d * VALOR_KM_TAXA)}", estilo_td),
                ])
            tabela.append([
                Paragraph("<b>SUBTOTAL DA SEMANA</b>", estilo_tot), Paragraph("-", estilo_tot),
                Paragraph(f"<b>{float_para_str_br(tot['km'])} km</b>", estilo_tot),
                Paragraph(f"<b>R$ {float_para_str_br(tot['valor_km'])}</b>", estilo_tot),
            ])
            tt = Table(tabela, colWidths=[140, 220, 200, 222], repeatRows=1)
            tt.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#134074')),
                ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
                ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#CCCCCC')),
                ('BACKGROUND', (0,1), (-1,-2), colors.HexColor('#FAFAFA')),
                ('BACKGROUND', (0,-1), (-1,-1), colors.HexColor('#EAEAEA')),
                ('TOPPADDING', (0,0), (-1,-1), 6), ('BOTTOMPADDING', (0,0), (-1,-1), 6),
        ('LEFTPADDING', (0,0), (-1,-1), 8), ('RIGHTPADDING', (0,0), (-1,-1), 8),
            ]))
            elementos.append(tt)
            gastos = dados.get("gastos_extras", [])
            elementos.append(Spacer(1, 6))
            if gastos:
                tg_linhas = [[Paragraph(c, estilo_th) for c in ["DATA", "DESCRIÇÃO DA DESPESA EXTRA", "VALOR"]]]
                for g in gastos:
                    tg_linhas.append([
                        Paragraph(str(g.get("data", "")), estilo_td),
                        Paragraph(str(g.get("desc", "")), estilo_td_l),
                        Paragraph(f"R$ {float_para_str_br(float(g.get('valor', 0.0) or 0.0))}", estilo_td),
                    ])
                tg_linhas.append([Paragraph("<b>TOTAL DE DESPESAS EXTRAS</b>", estilo_tot), Paragraph("-", estilo_tot),
                                  Paragraph(f"<b>R$ {float_para_str_br(tot['extras'])}</b>", estilo_tot)])
                tg = Table(tg_linhas, colWidths=[140, 420, 222], repeatRows=1)
                tg.setStyle(TableStyle([
                    ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#134074')),
                    ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
                    ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#CCCCCC')),
                    ('BACKGROUND', (0,-1), (-1,-1), colors.HexColor('#EAEAEA')),
                    ('TOPPADDING', (0,0), (-1,-1), 6), ('BOTTOMPADDING', (0,0), (-1,-1), 6),
        ('LEFTPADDING', (0,0), (-1,-1), 8), ('RIGHTPADDING', (0,0), (-1,-1), 8),
                ]))
                elementos.append(tg)
            else:
                elementos.append(Paragraph("Nenhuma despesa extra nesta semana.", ParagraphStyle('NDEA', fontName='Helvetica-Oblique', fontSize=9.5, textColor=colors.HexColor('#666666'))))
            elementos.append(Spacer(1, 6))
            elementos.append(Paragraph(f"Subtotal da semana {num} (quilometragem + despesas extras): <b>R$ {float_para_str_br(tot['total'])}</b>", estilo_txt))
            elementos.append(Spacer(1, 12))
        elementos.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#134074'), spaceAfter=8))
        elementos.append(Paragraph(f"TOTAL DO PROMOTOR (SEMANAS 51 + 52): R$ {float_para_str_br(item['valor_total'])}",
                                   ParagraphStyle('VTPA', fontName='Helvetica-Bold', fontSize=12.5, textColor=colors.HexColor('#134074'), alignment=2)))
    doc.build(elementos, onFirstPage=adicionar_rodape, onLaterPages=adicionar_rodape)

def enviar_email_relatorio_adriana_51_52(pdf_bytes, consolidado, promotor_individual=None):
    """Envia o consolidado 51+52 só para Adriana, com cópia para Benedito."""
    smtp_password = st.secrets.get("SMTP_PASSWORD", "")
    if not smtp_password:
        return False, "Senha SMTP não configurada nos Secrets."
    destinatarios = [EMAIL_ADRIANA, EMAIL_PRINCIPAL]
    total_geral = sum(i["valor_total"] for i in consolidado)
    pendencias = []
    for i in consolidado:
        for num in ("51", "52"):
            dados = i["semanas"][num]
            if not dados:
                pendencias.append(f"{i['promotor']} — semana {num} sem lançamento")
            elif str(dados.get("status", "")).upper() != "FINALIZADO":
                pendencias.append(f"{i['promotor']} — semana {num} em rascunho")
    bloco_pend = ""
    if pendencias:
        itens = "".join(f"<li>{x}</li>" for x in pendencias)
        bloco_pend = f'<div style="background-color:#FFF9E6;border-left:4px solid #FDD818;padding:10px;margin:15px 0;"><p style="margin:0;font-size:13px;"><b>⚠️ Pendências no momento da geração:</b></p><ul style="font-size:13px;">{itens}</ul></div>'
    if promotor_individual:
        intro_email = f"<p>Adriana, segue em anexo o relatório individual de quilometragem das <b>semanas 51 e 52</b> de <b>{promotor_individual}</b>.</p>"
        rotulo_total_email = f"Valor total a pagar — {promotor_individual} (semanas 51 + 52)"
    else:
        intro_email = "<p>Adriana, segue em anexo o relatório consolidado de quilometragem das <b>semanas 51 e 52</b>, promotor a promotor.</p>"
        rotulo_total_email = "Valor total geral a pagar (semanas 51 + 52)"
    corpo_html = f"""
    <html><body style="font-family: Arial, sans-serif; color: #333;">
      <h2 style="color: #134074;">Minassal — Relatório de KM Semanas 51 e 52</h2>
      {intro_email}
      <p>{TEXTO_FERIAS_51_52.replace('neste único relatório', 'neste relatório') if promotor_individual else TEXTO_FERIAS_51_52}</p>
      {bloco_pend}
      <p><b>{rotulo_total_email}: R$ {float_para_str_br(total_geral)}</b></p>
      <p style="font-size: 11px; color: #777; margin-top: 20px;">E-mail enviado pelo sistema de Controle de KM da Minassal.</p>
      <p style="font-size: 10px; color: #888; border-top: 1px solid #eee; margin-top: 15px; padding-top: 5px;">Desenvolvido por Benedito Bandola</p>
    </body></html>
    """
    msg = MIMEMultipart()
    msg["Subject"] = (f"[Minassal KM] Relatório individual semanas 51 e 52 — {promotor_individual} — férias coletivas"
                      if promotor_individual
                      else "[Minassal KM] Relatório consolidado semanas 51 e 52 — férias coletivas")
    msg["From"] = EMAIL_REMETENTE
    msg["To"] = ", ".join(destinatarios)
    msg.attach(MIMEText(corpo_html, "html"))
    part = MIMEBase("application", "octet-stream")
    part.set_payload(pdf_bytes)
    encoders.encode_base64(part)
    nome_anexo_rel = (f"Relatorio_KM_Semanas_51_e_52_{promotor_individual.replace(' ', '_')}.pdf"
                      if promotor_individual else "Relatorio_KM_Semanas_51_e_52_Adriana.pdf")
    part.add_header("Content-Disposition", f"attachment; filename={nome_anexo_rel}")
    msg.attach(part)
    try:
        server = smtplib.SMTP("smtp.gmail.com", 587)
        server.starttls()
        server.login(EMAIL_REMETENTE, smtp_password)
        server.sendmail(EMAIL_REMETENTE, destinatarios, msg.as_string())
        server.quit()
        return True, "Relatório enviado para a Adriana (com cópia para você)!"
    except Exception as e:
        return False, str(e)

# ==============================================================================
# INTEGRAÇÃO COM GITHUB (JSON CENTRALIZADO COM PROTEÇÃO DE SHA)
# ==============================================================================
def get_github_credentials():
    try:
        return (
            st.secrets["GITHUB_TOKEN"],
            st.secrets["GITHUB_REPO"],
            st.secrets.get("GITHUB_BRANCH", "main")
        )
    except Exception:
        return None, None, None

def carregar_base_historico_github():
    token, repo, branch = get_github_credentials()
    if not token or not repo:
        return {}, None

    url = f"https://api.github.com/repos/{repo}/contents/{ARQUIVO_JSON_GERAL}?ref={branch}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github.v3+json"}
    
    try:
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code == 200:
            data = response.json()
            conteudo_base64 = data.get("content", "")
            sha = data.get("sha", "")
            conteudo_json = json.loads(base64.b64decode(conteudo_base64).decode('utf-8'))
            return conteudo_json, sha
    except requests.RequestException:
        pass
    return {}, None

def salvar_base_historico_github(historico_dict, mensagem_commit="Atualização geral de KM"):
    token, repo, branch = get_github_credentials()
    if not token or not repo:
        st.error("Credenciais do GitHub não configuradas nos Secrets do Streamlit!")
        return False

    _, sha_recente = carregar_base_historico_github()

    url = f"https://api.github.com/repos/{repo}/contents/{ARQUIVO_JSON_GERAL}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github.v3+json"}

    conteudo_json_str = json.dumps(historico_dict, indent=4, ensure_ascii=False)
    conteudo_base64 = base64.b64encode(conteudo_json_str.encode('utf-8')).decode('utf-8')

    payload = {
        "message": mensagem_commit,
        "content": conteudo_base64,
        "branch": branch
    }
    if sha_recente:
        payload["sha"] = sha_recente

    try:
        response = requests.put(url, headers=headers, json=payload, timeout=10)
        return response.status_code in [200, 201]
    except requests.RequestException as e:
        st.error(f"Erro ao salvar dados no GitHub: {e}")
        return False


# --- STATUS ATIVO/DESABILITADO DOS PROMOTORES (JSON SEPARADO NO GITHUB) ---
def _carregar_json_github(arquivo_json):
    token, repo, branch = get_github_credentials()
    if not token or not repo:
        return {}, None
    url = f"https://api.github.com/repos/{repo}/contents/{arquivo_json}?ref={branch}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github.v3+json"}
    try:
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code == 200:
            data = response.json()
            conteudo_json = json.loads(base64.b64decode(data.get("content", "")).decode("utf-8"))
            return (conteudo_json if isinstance(conteudo_json, dict) else {}), data.get("sha", "")
    except Exception:
        pass
    return {}, None

def carregar_status_promotores(dados_status=None):
    if dados_status is None:
        dados_status, _ = _carregar_json_github(ARQUIVO_JSON_STATUS_PROMOTORES)
    # Arquivo inexistente: todos ativos, exceto quem esta no padrao de desabilitados.
    return {
        nome: bool(dados_status.get(nome, nome not in PROMOTORES_DESABILITADOS_PADRAO))
        for nome in PROMOTORES
    }

def salvar_status_promotores(status_dict):
    token, repo, branch = get_github_credentials()
    if not token or not repo:
        st.error("Credenciais do GitHub não configuradas nos Secrets do Streamlit!")
        return False
    dados_existentes, sha_recente = _carregar_json_github(ARQUIVO_JSON_STATUS_PROMOTORES)
    # Mescla para nao apagar outras chaves do arquivo (ex.: modo especial)
    dados_mesclados = dict(dados_existentes)
    dados_mesclados.update(status_dict)
    url = f"https://api.github.com/repos/{repo}/contents/{ARQUIVO_JSON_STATUS_PROMOTORES}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github.v3+json"}
    conteudo_base64 = base64.b64encode(
        json.dumps(dados_mesclados, indent=4, ensure_ascii=False).encode("utf-8")
    ).decode("utf-8")
    payload = {
        "message": "Atualização de promotores ativos/desabilitados",
        "content": conteudo_base64,
        "branch": branch,
    }
    if sha_recente:
        payload["sha"] = sha_recente
    try:
        response = requests.put(url, headers=headers, json=payload, timeout=10)
        return response.status_code in [200, 201]
    except requests.RequestException as e:
        st.error(f"Erro ao salvar status dos promotores no GitHub: {e}")
        return False

def promotores_ativos(status_dict):
    return [nome for nome in PROMOTORES if status_dict.get(nome, True)]

def salvar_modo_especial(ligado):
    token, repo, branch = get_github_credentials()
    if not token or not repo:
        st.error("Credenciais do GitHub não configuradas nos Secrets do Streamlit!")
        return False
    dados_existentes, sha_recente = _carregar_json_github(ARQUIVO_JSON_STATUS_PROMOTORES)
    dados_mesclados = dict(dados_existentes)
    dados_mesclados[CHAVE_MODO_ESPECIAL] = bool(ligado)
    url = f"https://api.github.com/repos/{repo}/contents/{ARQUIVO_JSON_STATUS_PROMOTORES}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github.v3+json"}
    conteudo_base64 = base64.b64encode(
        json.dumps(dados_mesclados, indent=4, ensure_ascii=False).encode("utf-8")
    ).decode("utf-8")
    payload = {
        "message": "Modo especial ultima semana do ano " + ("ligado" if ligado else "desligado"),
        "content": conteudo_base64,
        "branch": branch,
    }
    if sha_recente:
        payload["sha"] = sha_recente
    try:
        response = requests.put(url, headers=headers, json=payload, timeout=10)
        return response.status_code in [200, 201]
    except requests.RequestException as e:
        st.error(f"Erro ao salvar o modo especial no GitHub: {e}")
        return False

HISTORICO_GERAL, SHA_GERAL = carregar_base_historico_github()
DADOS_STATUS_RAW, _ = _carregar_json_github(ARQUIVO_JSON_STATUS_PROMOTORES)
STATUS_PROMOTORES = carregar_status_promotores(DADOS_STATUS_RAW)
PROMOTORES_ATIVOS = promotores_ativos(STATUS_PROMOTORES)
MODO_ESPECIAL_LIGADO = bool(DADOS_STATUS_RAW.get(CHAVE_MODO_ESPECIAL, False))

# ==============================================================================
# TELA DE IDENTIFICAÇÃO (COM AUTENTICAÇÃO PARA BENEDITO)
# ==============================================================================
if "usuario_ativo" not in st.session_state:
    st.session_state.usuario_ativo = None

if not st.session_state.usuario_ativo:
    st.markdown("<h1 style='text-align: center; color: #FDD818 !important;'># ACESSO DE PROMOTORES</h1>", unsafe_allow_html=True)
    st.markdown("<p style='text-align: center; color: #888;'>SELECIONE SEU PERFIL OU ENTRE NA ÁREA DE GESTÃO</p>", unsafe_allow_html=True)
    
    opcoes_acesso = ["-- Selecione seu perfil ou área --", "👑 Benedito Bandola (Painel de Gestão)", "🧪 [ÁREA DE TESTES / SIMULAÇÃO]"] + PROMOTORES_ATIVOS
    escolha_promotor = st.selectbox("QUEM É VOCÊ?", options=opcoes_acesso)
    
    senha_admin = ""
    if "Benedito Bandola" in escolha_promotor:
        senha_admin = st.text_input("DIGITE A SENHA DE ACESSO:", type="password")

    if st.button("ACESSAR SISTEMA ➔", type="primary"):
        if escolha_promotor != "-- Selecione seu perfil ou área --":
            if "Benedito Bandola" in escolha_promotor:
                if senha_admin == "1234":
                    st.session_state.usuario_ativo = escolha_promotor
                    st.rerun()
                else:
                    st.error("❌ Senha incorreta! A senha do painel é 1234.")
            else:
                st.session_state.usuario_ativo = escolha_promotor
                st.rerun()
        else:
            st.warning("Por favor, selecione uma opção antes de prosseguir.")
    st.stop()

promotor_sel = st.session_state.usuario_ativo
if promotor_sel in PROMOTORES and promotor_sel not in PROMOTORES_ATIVOS:
    st.session_state.usuario_ativo = None
    st.rerun()
is_admin_benedito = ("Benedito Bandola" in promotor_sel)
is_area_teste = ("ÁREA DE TESTES" in promotor_sel)

# ==============================================================================
# PAINEL DE GESTÃO EXCLUSIVO (BENEDITO BANDOLA)
# ==============================================================================
if is_admin_benedito:
    st.markdown("<h2 style='color:#FDD818 !important;'>👑 PAINEL DE GESTÃO - CONSULTA E AUDITORIA</h2>", unsafe_allow_html=True)
    st.caption("Consulte os lançamentos por semana, reclassifique semanas, exclua registros ou reenvie e-mails.")
    
    if st.button("⬅️ VOLTAR À SELEÇÃO DE PERFIL"):
        st.session_state.usuario_ativo = None
        st.rerun()

    st.divider()

    with st.expander("🚫 HABILITAR / DESABILITAR PROMOTORES", expanded=False):
        st.caption("Promotor desabilitado não aparece na tela de acesso e não consegue entrar. O histórico dele continua guardado e visível na consulta.")
        novo_status_promotores = {}
        for idx_prom, nome_prom in enumerate(PROMOTORES):
            novo_status_promotores[nome_prom] = st.checkbox(
                f"{nome_prom} — ativo",
                value=STATUS_PROMOTORES.get(nome_prom, True),
                key=f"status_promotor_{idx_prom}",
            )
        if st.button("💾 SALVAR PROMOTORES ATIVOS/DESABILITADOS"):
            if salvar_status_promotores(novo_status_promotores):
                st.success("✅ Status dos promotores salvo com sucesso!")
                st.rerun()
            else:
                st.error("Erro ao salvar o status dos promotores no GitHub.")

    with st.expander("🎄 MODO ESPECIAL — ÚLTIMA SEMANA DO ANO (21 E 22/12/2026)", expanded=False):
        st.caption("Ligado, vale somente para a semana de 21/12/2026: o promotor lança só segunda (21/12) e terça (22/12, pode ser estimada) e o envio fica liberado só nesses dois dias, com a observação de última semana do ano no PDF e no e-mail. Desligado, o app funciona exatamente como sempre. Lembre de desligar quando voltar em janeiro.")
        st.markdown(f"**Situação atual:** {'🟢 LIGADO' if MODO_ESPECIAL_LIGADO else '⚪ DESLIGADO'}")
        novo_modo_especial = st.checkbox(
            "Modo especial — última semana do ano",
            value=MODO_ESPECIAL_LIGADO,
            key="modo_especial_ultima_semana",
        )
        if st.button("💾 SALVAR MODO ESPECIAL"):
            if salvar_modo_especial(novo_modo_especial):
                st.success("✅ Modo especial " + ("ligado" if novo_modo_especial else "desligado") + " e salvo com sucesso!")
                st.rerun()
            else:
                st.error("Erro ao salvar o modo especial no GitHub.")


    with st.expander("📊 RELATÓRIO PARA ADRIANA — SEMANAS 51 E 52 (FÉRIAS COLETIVAS)", expanded=False):
        st.caption("Junta as semanas 51 e 52 de todos os promotores ativos num PDF único para a Adriana, explicando as férias coletivas a partir de 23/12/2026 e o pagamento antecipado das duas semanas (semana 52 só segunda 21/12 e terça 22/12). Confira o resumo e as pendências antes de baixar ou enviar.")
        consolidado_51_52 = consolidar_semanas_51_52(HISTORICO_GERAL, PROMOTORES_ATIVOS)
        linhas_resumo_51_52 = []
        pendencias_51_52 = []
        for item_51_52 in consolidado_51_52:
            def _status_51_52(dados_sem):
                return "Não lançado" if not dados_sem else str(dados_sem.get("status", "RASCUNHO")).title()
            linhas_resumo_51_52.append({
                "Promotor": item_51_52["promotor"],
                "KM 51": float_para_str_br(item_51_52["totais"]["51"]["km"]) if item_51_52["semanas"]["51"] else "—",
                "KM 52": float_para_str_br(item_51_52["totais"]["52"]["km"]) if item_51_52["semanas"]["52"] else "—",
                "Total KM": float_para_str_br(item_51_52["km_total"]),
                "Extras (R$)": float_para_str_br(item_51_52["extras_total"]),
                "Total a pagar (R$)": float_para_str_br(item_51_52["valor_total"]),
                "Situação": f"51: {_status_51_52(item_51_52['semanas']['51'])} | 52: {_status_51_52(item_51_52['semanas']['52'])}",
            })
            for num_sem_51_52 in ("51", "52"):
                dados_sem_51_52 = item_51_52["semanas"][num_sem_51_52]
                if not dados_sem_51_52:
                    pendencias_51_52.append(f"{item_51_52['promotor']} — semana {num_sem_51_52} sem lançamento")
                elif str(dados_sem_51_52.get("status", "")).upper() != "FINALIZADO":
                    pendencias_51_52.append(f"{item_51_52['promotor']} — semana {num_sem_51_52} em rascunho")
        st.dataframe(pd.DataFrame(linhas_resumo_51_52), use_container_width=True, hide_index=True)
        total_geral_51_52 = sum(i["valor_total"] for i in consolidado_51_52)
        st.metric("TOTAL GERAL A PAGAR (51 + 52)", f"R$ {float_para_str_br(total_geral_51_52)}")
        if pendencias_51_52:
            st.warning("⚠️ Confira antes de enviar — pendências: " + "; ".join(pendencias_51_52) + ". O envio não fica bloqueado, mas o relatório sai com essas pendências indicadas.")
        else:
            st.success("✅ Todos os promotores ativos com as semanas 51 e 52 finalizadas.")
        if st.button("📄 GERAR PDF DO RELATÓRIO 51 + 52", key="gerar_pdf_adriana_51_52"):
            buffer_pdf_51_52 = BytesIO()
            gerar_pdf_relatorio_adriana_51_52(consolidado_51_52, buffer_pdf_51_52)
            st.session_state["pdf_adriana_51_52"] = buffer_pdf_51_52.getvalue()
            st.success("✅ PDF gerado! Baixe abaixo ou envie por e-mail para a Adriana.")
        if st.session_state.get("pdf_adriana_51_52"):
            st.download_button(
                label="📥 BAIXAR PDF — RELATÓRIO SEMANAS 51 E 52",
                data=st.session_state["pdf_adriana_51_52"],
                file_name="Relatorio_KM_Semanas_51_e_52_Adriana.pdf",
                mime="application/pdf",
                key="baixar_pdf_adriana_51_52",
            )
            if st.button("📧 ENVIAR PARA ADRIANA (CÓPIA PARA MIM)", key="enviar_pdf_adriana_51_52"):
                with st.spinner("Enviando relatório para a Adriana..."):
                    ok_env_51_52, msg_env_51_52 = enviar_email_relatorio_adriana_51_52(
                        st.session_state["pdf_adriana_51_52"], consolidado_51_52)
                if ok_env_51_52:
                    st.success(f"✅ {msg_env_51_52}")
                else:
                    st.error(f"❌ Erro ao enviar: {msg_env_51_52}")
        st.divider()
        st.markdown("### 👤 RELATÓRIO SEPARADO POR PROMOTOR (SEMANAS 51 + 52)")
        st.caption("Gera o PDF só do promotor escolhido, com a explicação das férias e o detalhamento das duas semanas. O envio vai para a Adriana, com cópia para você (o promotor não recebe este relatório).")
        promotor_ind_51_52 = st.selectbox(
            "Promotor do relatório individual:",
            options=PROMOTORES_ATIVOS,
            key="rel_ind_promotor_51_52",
        )
        item_ind_51_52 = next((i for i in consolidado_51_52 if i["promotor"] == promotor_ind_51_52), None)
        if item_ind_51_52:
            st.markdown(
                f"**{promotor_ind_51_52}** — KM 51: {float_para_str_br(item_ind_51_52['totais']['51']['km'])} | "
                f"KM 52: {float_para_str_br(item_ind_51_52['totais']['52']['km'])} | "
                f"Extras: R$ {float_para_str_br(item_ind_51_52['extras_total'])} | "
                f"**Total a pagar: R$ {float_para_str_br(item_ind_51_52['valor_total'])}**"
            )
            if st.button(f"📄 GERAR PDF INDIVIDUAL — {promotor_ind_51_52.upper()}", key="gerar_pdf_ind_51_52"):
                buffer_pdf_ind = BytesIO()
                gerar_pdf_relatorio_adriana_51_52([item_ind_51_52], buffer_pdf_ind, promotor_individual=promotor_ind_51_52)
                st.session_state[f"pdf_adriana_51_52_ind_{promotor_ind_51_52}"] = buffer_pdf_ind.getvalue()
                st.success("✅ PDF individual gerado! Baixe abaixo ou envie para a Adriana.")
            pdf_ind_bytes = st.session_state.get(f"pdf_adriana_51_52_ind_{promotor_ind_51_52}")
            if pdf_ind_bytes:
                st.download_button(
                    label=f"📥 BAIXAR PDF INDIVIDUAL — {promotor_ind_51_52.upper()}",
                    data=pdf_ind_bytes,
                    file_name=f"Relatorio_KM_Semanas_51_e_52_{promotor_ind_51_52.replace(' ', '_')}.pdf",
                    mime="application/pdf",
                    key="baixar_pdf_ind_51_52",
                )
                if st.button("📧 ENVIAR PDF INDIVIDUAL PARA ADRIANA (CÓPIA PARA MIM)", key="enviar_pdf_ind_51_52"):
                    with st.spinner("Enviando relatório individual para a Adriana..."):
                        ok_env_ind, msg_env_ind = enviar_email_relatorio_adriana_51_52(
                            pdf_ind_bytes, [item_ind_51_52], promotor_individual=promotor_ind_51_52)
                    if ok_env_ind:
                        st.success(f"✅ {msg_env_ind}")
                    else:
                        st.error(f"❌ Erro ao enviar: {msg_env_ind}")

        st.divider()
        st.markdown("### ✏️ EDITAR LANÇAMENTO COMO SE FOSSE O PROMOTOR")
        st.caption("Escolha o promotor e a semana (51 ou 52), corrija os dias e as despesas e salve. Ao salvar, fica gravado como FINALIZADO, igual a se o próprio promotor tivesse finalizado, e o resumo acima é atualizado. Você escolhe: só salvar, ou salvar e já enviar o PDF/e-mail da semana como o promotor (vai para você, para a Adriana e para o promotor).")
        flash_ed = st.session_state.pop("adm_ed_flash_51_52", None)
        if flash_ed:
            st.success(flash_ed)
        # Padrão: primeiro promotor/semana com pendência (ex.: rascunho), se houver
        idx_prom_ed_padrao = 0
        semana_ed_padrao = 51
        for idx_item_ed, item_ed_padrao in enumerate(consolidado_51_52):
            achou_pendencia_ed = False
            for num_pend_ed in ("51", "52"):
                dados_pend_ed = item_ed_padrao["semanas"][num_pend_ed]
                if not dados_pend_ed or str(dados_pend_ed.get("status", "")).upper() != "FINALIZADO":
                    idx_prom_ed_padrao = idx_item_ed
                    semana_ed_padrao = int(num_pend_ed)
                    achou_pendencia_ed = True
                    break
            if achou_pendencia_ed:
                break
        col_prom_ed, col_sem_ed = st.columns(2)
        with col_prom_ed:
            promotor_ed = st.selectbox(
                "Promotor para editar:",
                options=PROMOTORES_ATIVOS,
                index=idx_prom_ed_padrao,
                key="adm_ed_promotor_51_52",
            )
        with col_sem_ed:
            semana_ed = st.selectbox(
                "Semana para editar:",
                options=[51, 52],
                index=0 if semana_ed_padrao == 51 else 1,
                key="adm_ed_semana_51_52",
            )
        chave_ed = f"{promotor_ed}_S{semana_ed}"
        chave_antiga_ed = None
        registro_ed = None
        for chave_reg_ed, dados_reg_ed in HISTORICO_GERAL.items():
            if dados_reg_ed.get("promotor") == promotor_ed and str(dados_reg_ed.get("semana_ref")) == str(semana_ed):
                chave_antiga_ed = chave_reg_ed
                registro_ed = dados_reg_ed
                break
        segunda_ed = SEGUNDAS_SEMANAS_51_52[semana_ed]
        domingo_ed = segunda_ed + timedelta(days=6)
        if registro_ed:
            st.info(f"Registro atual de {promotor_ed} — Semana {semana_ed} ({segunda_ed.strftime('%d/%m/%Y')} a {domingo_ed.strftime('%d/%m/%Y')}): **{str(registro_ed.get('status', 'RASCUNHO')).upper()}**, total R$ {float_para_str_br(_totais_registro_km(registro_ed)['total'])}.")
        else:
            st.warning(f"{promotor_ed} ainda não lançou a Semana {semana_ed} ({segunda_ed.strftime('%d/%m/%Y')} a {domingo_ed.strftime('%d/%m/%Y')}). Você pode preencher do zero e salvar como finalizado.")
        mapa_dias_ed = {}
        if registro_ed and registro_ed.get("detalhes"):
            mapa_dias_ed = {d.get("dia"): d for d in registro_ed["detalhes"]}
        modo_especial_ed = semana_especial_ativa(MODO_ESPECIAL_LIGADO, segunda_ed)
        if modo_especial_ed:
            dias_ed = ["Segunda", "Terça"]
            st.caption("Semana especial (férias coletivas): somente segunda (21/12) e terça (22/12, pode ser estimada).")
        else:
            col_sab_ed, col_dom_ed = st.columns(2)
            with col_sab_ed:
                habilitar_sab_ed = st.checkbox("📅 Habilitar Sábado", value="Sábado" in mapa_dias_ed,
                                               key=f"adm_ed_{promotor_ed}_{semana_ed}_sabado")
            with col_dom_ed:
                habilitar_dom_ed = st.checkbox("📅 Habilitar Domingo", value="Domingo" in mapa_dias_ed,
                                               key=f"adm_ed_{promotor_ed}_{semana_ed}_domingo")
            dias_ed = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta"]
            if habilitar_sab_ed:
                dias_ed.append("Sábado")
            if habilitar_dom_ed:
                dias_ed.append("Domingo")
        detalhes_ed = []
        erros_ed = []
        km_total_ed = 0.0
        km_fim_anterior_ed = 0.0
        for idx_dia_ed, dia_ed in enumerate(dias_ed):
            data_dia_ed = segunda_ed + timedelta(days=idx_dia_ed)
            dados_dia_ed = mapa_dias_ed.get(dia_ed, {})
            with st.expander(f"📌 {dia_ed.upper()} ({data_dia_ed.strftime('%d/%m/%Y')})", expanded=bool(dados_dia_ed)):
                sit_padrao_ed = dados_dia_ed.get("sit", "Normal")
                sit_ed = st.selectbox(
                    f"Situação ({dia_ed})",
                    SITUACOES,
                    index=SITUACOES.index(sit_padrao_ed) if sit_padrao_ed in SITUACOES else 0,
                    key=f"adm_ed_{promotor_ed}_{semana_ed}_{dia_ed}_sit",
                )
                col_kmi_ed, col_kmf_ed = st.columns(2)
                with col_kmi_ed:
                    def_kmi_ed = str_br_para_float(dados_dia_ed.get("km_ini", km_fim_anterior_ed))
                    kmi_ed = str_br_para_float(st.text_input(
                        f"KM Inicial ({dia_ed})",
                        value=float_para_str_br(def_kmi_ed).replace(",00", ""),
                        key=f"adm_ed_{promotor_ed}_{semana_ed}_{dia_ed}_kmi",
                    ))
                with col_kmf_ed:
                    val_kmf_salvo_ed = dados_dia_ed.get("km_fim", None)
                    if val_kmf_salvo_ed is not None and str(val_kmf_salvo_ed) not in ["0", "0.0", ""]:
                        def_kmf_ed = str_br_para_float(val_kmf_salvo_ed)
                    else:
                        def_kmf_ed = def_kmi_ed
                    kmf_ed = str_br_para_float(st.text_input(
                        f"KM Final ({dia_ed})",
                        value=float_para_str_br(def_kmf_ed).replace(",00", ""),
                        key=f"adm_ed_{promotor_ed}_{semana_ed}_{dia_ed}_kmf",
                    ))
                km_dia_ed = 0.0
                if sit_ed == "Normal" and kmf_ed > 0.0:
                    if kmf_ed < kmi_ed:
                        st.error("⚠️ KM Final não pode ser menor que o KM Inicial!")
                        erros_ed.append(f"{dia_ed}: KM final menor que o inicial")
                    else:
                        km_dia_ed = kmf_ed - kmi_ed
                        km_fim_anterior_ed = kmf_ed
                        st.markdown(f"<span style='color:#FDD818; font-weight:bold;'>🚘 KM Rodado: {float_para_str_br(km_dia_ed)} km</span>", unsafe_allow_html=True)
                elif sit_ed != "Normal":
                    km_fim_anterior_ed = kmi_ed
                km_total_ed += km_dia_ed
                detalhes_ed.append({
                    "dia": dia_ed,
                    "data": data_dia_ed.strftime("%d/%m"),
                    "km": km_dia_ed,
                    "sit": sit_ed,
                    "km_ini": kmi_ed,
                    "km_fim": kmf_ed,
                })
        st.markdown("**💰 Despesas extras desta semana**")
        chave_gastos_ed = f"adm_ed_gastos_{promotor_ed}_{semana_ed}"
        if chave_gastos_ed not in st.session_state:
            gastos_iniciais_ed = (registro_ed or {}).get("gastos_extras", [])
            st.session_state[chave_gastos_ed] = [
                dict(g, _uid=f"ini{idx_g_ed}") for idx_g_ed, g in enumerate(gastos_iniciais_ed)
            ]
        if st.button("➕ ADICIONAR DESPESA EXTRA", key=f"adm_ed_add_gasto_{promotor_ed}_{semana_ed}"):
            st.session_state[chave_gastos_ed].append({
                "data": segunda_ed.strftime("%d/%m"), "desc": "", "valor": 0.0,
                "_uid": f"novo{int(datetime.now().timestamp() * 1000)}",
            })
            st.rerun()
        gastos_ed = []
        for idx_gasto_ed, gasto_ed in enumerate(list(st.session_state[chave_gastos_ed])):
            uid_gasto_ed = gasto_ed.get("_uid", f"idx{idx_gasto_ed}")
            col_gdt_ed, col_gdesc_ed, col_gval_ed, col_gdel_ed = st.columns([1.2, 2.6, 1.8, 1.2])
            with col_gdt_ed:
                g_data_ed = st.text_input("Data", value=gasto_ed.get("data", segunda_ed.strftime("%d/%m")),
                                          placeholder="DD/MM", label_visibility="collapsed",
                                          key=f"adm_ed_gasto_{promotor_ed}_{semana_ed}_{uid_gasto_ed}_data")
            with col_gdesc_ed:
                g_desc_ed = st.text_input("Descrição", value=gasto_ed.get("desc", ""),
                                          placeholder="Ex: Almoço...", label_visibility="collapsed",
                                          key=f"adm_ed_gasto_{promotor_ed}_{semana_ed}_{uid_gasto_ed}_desc")
            with col_gval_ed:
                v_gasto_ed = gasto_ed.get("valor", 0.0)
                g_val_ed = str_br_para_float(st.text_input(
                    "Valor R$", value=float_para_str_br(v_gasto_ed) if v_gasto_ed else "",
                    placeholder="0,00", label_visibility="collapsed",
                    key=f"adm_ed_gasto_{promotor_ed}_{semana_ed}_{uid_gasto_ed}_valor"))
            with col_gdel_ed:
                if st.button("🗑️ APAGAR", key=f"adm_ed_del_gasto_{promotor_ed}_{semana_ed}_{uid_gasto_ed}"):
                    st.session_state[chave_gastos_ed] = [
                        g for g in st.session_state[chave_gastos_ed] if g.get("_uid") != uid_gasto_ed
                    ]
                    st.rerun()
            if g_desc_ed.strip() and g_val_ed > 0 and g_data_ed.strip():
                gastos_ed.append({"data": g_data_ed.strip(), "desc": g_desc_ed.strip(), "valor": g_val_ed})
        valor_km_ed = km_total_ed * VALOR_KM_TAXA
        valor_extras_ed = sum(g["valor"] for g in gastos_ed)
        col_m1_ed, col_m2_ed, col_m3_ed = st.columns(3)
        col_m1_ed.metric("KM DA SEMANA", f"{float_para_str_br(km_total_ed)} km")
        col_m2_ed.metric("EXTRAS", f"R$ {float_para_str_br(valor_extras_ed)}")
        col_m3_ed.metric("TOTAL DA SEMANA", f"R$ {float_para_str_br(valor_km_ed + valor_extras_ed)}")

        def salvar_edicao_admin_51_52(enviar_como_promotor):
            if erros_ed:
                st.error("❌ Corrija antes de salvar: " + "; ".join(erros_ed) + ".")
                return
            payload_ed = montar_registro_editado_admin(
                promotor_ed, semana_ed, detalhes_ed, gastos_ed,
                registro_existente=registro_ed, modo_especial_ligado=MODO_ESPECIAL_LIGADO)
            HISTORICO_GERAL[chave_ed] = payload_ed
            if chave_antiga_ed and chave_antiga_ed != chave_ed and chave_antiga_ed in HISTORICO_GERAL:
                del HISTORICO_GERAL[chave_antiga_ed]
            ok_salvar_ed = salvar_base_historico_github(
                HISTORICO_GERAL,
                mensagem_commit=f"Edicao admin S{semana_ed} - {promotor_ed} (salvo como finalizado pelo gestor)")
            if not ok_salvar_ed:
                st.error("❌ Erro ao salvar no GitHub. Nada foi gravado; tente de novo.")
                return
            # PDFs ja gerados ficam desatualizados depois da edicao
            st.session_state.pop("pdf_adriana_51_52", None)
            st.session_state.pop(f"pdf_adriana_51_52_ind_{promotor_ed}", None)
            msg_flash_ed = (f"✅ Semana {semana_ed} de {promotor_ed} salva como FINALIZADO "
                            f"(total R$ {float_para_str_br(payload_ed['valor_total'])}), igual a se o promotor tivesse finalizado. "
                            "Gere os PDFs de novo para saírem atualizados.")
            if enviar_como_promotor:
                with st.spinner("Salvando e enviando PDF/e-mail como o promotor..."):
                    ok_mail_ed, msg_mail_ed = enviar_email_com_pdf(
                        promotor_ed, semana_ed, payload_ed["intervalo_datas"], payload_ed)
                if ok_mail_ed:
                    msg_flash_ed += " 📧 PDF/e-mail da semana enviado como o promotor (para você, Adriana e o promotor)."
                else:
                    msg_flash_ed += f" ⚠️ Salvo, mas o e-mail falhou: {msg_mail_ed}"
            st.session_state["adm_ed_flash_51_52"] = msg_flash_ed
            st.rerun()

        col_btn_salvar_ed, col_btn_enviar_ed = st.columns(2)
        with col_btn_salvar_ed:
            if st.button("💾 SALVAR COMO FINALIZADO (SEM ENVIAR E-MAIL)", key="adm_ed_salvar_51_52"):
                salvar_edicao_admin_51_52(False)
        with col_btn_enviar_ed:
            if st.button("📧 SALVAR E ENVIAR COMO O PROMOTOR", key="adm_ed_salvar_enviar_51_52"):
                salvar_edicao_admin_51_52(True)


    with st.expander("🧾 EDITAR DESPESAS EXTRAS (MESMO COM SEMANA FECHADA)", expanded=False):
        st.caption("Edita somente as despesas extras de um lançamento já existente, mesmo se a semana estiver FINALIZADA/fechada. O KM, os dias lançados e o status não mudam: só as despesas e o total são recalculados. Use, por exemplo, para acrescentar a despesa de impressão da Fernanda de 22/12/2026 na semana 52.")
        flash_desp = st.session_state.pop("adm_desp_flash", None)
        if flash_desp:
            st.success(flash_desp)
        if not HISTORICO_GERAL:
            st.info("Nenhum lançamento registrado no sistema até o momento.")
        else:
            # Padrao: Fernanda (despesa de impressao de 22/12), se cadastrada
            idx_prom_desp_padrao = next(
                (i for i, nome_desp in enumerate(PROMOTORES) if nome_desp.startswith("Fernanda")), 0)
            promotor_desp = st.selectbox(
                "Promotor para editar as despesas:",
                options=PROMOTORES,
                index=idx_prom_desp_padrao,
                key="adm_desp_promotor",
            )
            semanas_desp = sorted(
                {int(d.get("semana_ref")) for d in HISTORICO_GERAL.values()
                 if d.get("promotor") == promotor_desp and str(d.get("semana_ref", "")).isdigit()},
                reverse=True,
            )
            if not semanas_desp:
                st.warning(f"{promotor_desp} ainda não tem nenhum lançamento registrado para editar as despesas.")
            else:
                semana_desp = st.selectbox(
                    "Semana do lançamento:",
                    options=semanas_desp,
                    index=semanas_desp.index(52) if 52 in semanas_desp else 0,
                    format_func=lambda num_sem_desp: f"Semana {num_sem_desp}",
                    key=f"adm_desp_semana_{promotor_desp}",
                )
                chave_desp = None
                registro_desp = None
                for chave_reg_desp, dados_reg_desp in HISTORICO_GERAL.items():
                    if dados_reg_desp.get("promotor") == promotor_desp and str(dados_reg_desp.get("semana_ref")) == str(semana_desp):
                        chave_desp = chave_reg_desp
                        registro_desp = dados_reg_desp
                        break
                totais_desp_atual = _totais_registro_km(registro_desp)
                intervalo_desp = (registro_desp or {}).get("intervalo_datas", "")
                if not intervalo_desp:
                    segunda_desp = resolver_segunda_semana(semana_desp)
                    intervalo_desp = f"{segunda_desp.strftime('%d/%m/%Y')} a {(segunda_desp + timedelta(days=6)).strftime('%d/%m/%Y')}"
                st.info(
                    f"Lançamento atual de {promotor_desp} — Semana {semana_desp} ({intervalo_desp}): "
                    f"**{str((registro_desp or {}).get('status', 'RASCUNHO')).upper()}**, "
                    f"KM {float_para_str_br(totais_desp_atual['km'])} km, "
                    f"extras atuais R$ {float_para_str_br(totais_desp_atual['extras'])}, "
                    f"total atual R$ {float_para_str_br(totais_desp_atual['total'])}."
                )
                chave_gastos_desp = f"adm_desp_gastos_{promotor_desp}_{semana_desp}"
                if chave_gastos_desp not in st.session_state:
                    st.session_state[chave_gastos_desp] = [
                        dict(g, _uid=f"ini{idx_g_desp}")
                        for idx_g_desp, g in enumerate((registro_desp or {}).get("gastos_extras", []))
                    ]
                col_add_desp, col_imp_desp, col_rec_desp = st.columns(3)
                with col_add_desp:
                    if st.button("➕ ADICIONAR DESPESA EXTRA", key=f"adm_desp_add_{promotor_desp}_{semana_desp}"):
                        st.session_state[chave_gastos_desp].append({
                            "data": "", "desc": "", "valor": 0.0,
                            "_uid": f"novo{int(datetime.now().timestamp() * 1000)}{random.randint(0, 99999)}",
                        })
                        st.rerun()
                with col_imp_desp:
                    if st.button("🖨️ ADICIONAR DESPESA DE IMPRESSÃO (22/12)", key=f"adm_desp_impressao_{promotor_desp}_{semana_desp}"):
                        st.session_state[chave_gastos_desp].append({
                            "data": "22/12", "desc": "Impressão", "valor": 0.0,
                            "_uid": f"imp{int(datetime.now().timestamp() * 1000)}{random.randint(0, 99999)}",
                        })
                        st.rerun()
                with col_rec_desp:
                    if st.button("↩️ RECARREGAR DESPESAS SALVAS", key=f"adm_desp_recarregar_{promotor_desp}_{semana_desp}"):
                        st.session_state[chave_gastos_desp] = [
                            dict(g, _uid=f"ini{idx_g_desp}")
                            for idx_g_desp, g in enumerate((registro_desp or {}).get("gastos_extras", []))
                        ]
                        st.rerun()
                st.caption("Preencha data, descrição e valor de cada despesa. Linha totalmente vazia é ignorada; linha pela metade bloqueia o salvar até completar ou apagar.")
                gastos_desp = []
                erros_desp = []
                for idx_gasto_desp, gasto_desp in enumerate(list(st.session_state[chave_gastos_desp])):
                    uid_gasto_desp = gasto_desp.get("_uid", f"idx{idx_gasto_desp}")
                    col_gdt_desp, col_gdesc_desp, col_gval_desp, col_gdel_desp = st.columns([1.2, 2.6, 1.8, 1.2])
                    with col_gdt_desp:
                        g_data_desp = st.text_input(
                            "Data", value=gasto_desp.get("data", ""), placeholder="DD/MM",
                            label_visibility="collapsed",
                            key=f"adm_desp_gasto_{promotor_desp}_{semana_desp}_{uid_gasto_desp}_data")
                    with col_gdesc_desp:
                        g_desc_desp = st.text_input(
                            "Descrição", value=gasto_desp.get("desc", ""), placeholder="Ex: Impressão",
                            label_visibility="collapsed",
                            key=f"adm_desp_gasto_{promotor_desp}_{semana_desp}_{uid_gasto_desp}_desc")
                    with col_gval_desp:
                        v_gasto_desp = gasto_desp.get("valor", 0.0)
                        g_val_desp = str_br_para_float(st.text_input(
                            "Valor R$", value=float_para_str_br(v_gasto_desp) if v_gasto_desp else "",
                            placeholder="0,00", label_visibility="collapsed",
                            key=f"adm_desp_gasto_{promotor_desp}_{semana_desp}_{uid_gasto_desp}_valor"))
                    with col_gdel_desp:
                        if st.button("🗑️ APAGAR", key=f"adm_desp_del_{promotor_desp}_{semana_desp}_{uid_gasto_desp}"):
                            st.session_state[chave_gastos_desp] = [
                                g for g in st.session_state[chave_gastos_desp] if g.get("_uid") != uid_gasto_desp
                            ]
                            st.rerun()
                    if not g_data_desp.strip() and not g_desc_desp.strip() and g_val_desp == 0:
                        continue
                    if not g_data_desp.strip() or not g_desc_desp.strip() or g_val_desp <= 0:
                        erros_desp.append(
                            f"linha {idx_gasto_desp + 1} ({g_desc_desp.strip() or 'sem descrição'}): "
                            "preencha data, descrição e valor maior que zero, ou apague a linha")
                    else:
                        gastos_desp.append({"data": g_data_desp.strip(), "desc": g_desc_desp.strip(), "valor": g_val_desp})
                if erros_desp:
                    st.warning("⚠️ Complete antes de salvar — " + "; ".join(erros_desp) + ".")
                valor_extras_desp_novo = sum(g["valor"] for g in gastos_desp)
                total_desp_novo = totais_desp_atual["valor_km"] + valor_extras_desp_novo
                col_m1_desp, col_m2_desp, col_m3_desp = st.columns(3)
                col_m1_desp.metric("EXTRAS (NOVO)", f"R$ {float_para_str_br(valor_extras_desp_novo)}")
                col_m2_desp.metric("TOTAL DA SEMANA (NOVO)", f"R$ {float_para_str_br(total_desp_novo)}")
                col_m3_desp.metric("DIFERENÇA NO TOTAL", f"R$ {float_para_str_br(total_desp_novo - totais_desp_atual['total'])}")

                def salvar_despesas_admin(enviar_email_desp):
                    if erros_desp:
                        st.error("❌ Corrija antes de salvar: " + "; ".join(erros_desp) + ".")
                        return
                    registro_original_desp = HISTORICO_GERAL.get(chave_desp)
                    registro_novo_desp = aplicar_edicao_despesas_registro(registro_desp, gastos_desp)
                    HISTORICO_GERAL[chave_desp] = registro_novo_desp
                    ok_salvar_desp = salvar_base_historico_github(
                        HISTORICO_GERAL,
                        mensagem_commit=f"Edicao despesas S{semana_desp} - {promotor_desp} pelo gestor (KM e status preservados)")
                    if not ok_salvar_desp:
                        HISTORICO_GERAL[chave_desp] = registro_original_desp
                        st.error("❌ Erro ao salvar no GitHub. Nada foi gravado; tente de novo.")
                        return
                    st.session_state[chave_gastos_desp] = [
                        dict(g, _uid=f"ini{idx_g_desp}")
                        for idx_g_desp, g in enumerate(registro_novo_desp.get("gastos_extras", []))
                    ]
                    # PDFs ja gerados ficam desatualizados depois da edicao
                    st.session_state.pop("pdf_adriana_51_52", None)
                    st.session_state.pop(f"pdf_adriana_51_52_ind_{promotor_desp}", None)
                    msg_flash_desp = (
                        f"✅ Despesas da Semana {semana_desp} de {promotor_desp} salvas "
                        f"(extras R$ {float_para_str_br(registro_novo_desp['valor_extras'])}, "
                        f"total R$ {float_para_str_br(registro_novo_desp['valor_total'])}). "
                        f"KM e status ({str(registro_novo_desp.get('status', 'RASCUNHO')).upper()}) não mudaram. "
                        "Gere os PDFs de novo para saírem atualizados.")
                    if enviar_email_desp:
                        with st.spinner("Salvando e reenviando PDF/e-mail da semana..."):
                            ok_mail_desp, msg_mail_desp = enviar_email_com_pdf(
                                promotor_desp, semana_desp, intervalo_desp, registro_novo_desp)
                        if ok_mail_desp:
                            msg_flash_desp += " 📧 PDF/e-mail da semana reenviado (para você, Adriana e o promotor)."
                        else:
                            msg_flash_desp += f" ⚠️ Salvo, mas o e-mail falhou: {msg_mail_desp}"
                    st.session_state["adm_desp_flash"] = msg_flash_desp
                    st.rerun()

                col_btn_salvar_desp, col_btn_enviar_desp = st.columns(2)
                with col_btn_salvar_desp:
                    if st.button("💾 SALVAR DESPESAS (SEM ENVIAR E-MAIL)", key="adm_desp_salvar"):
                        salvar_despesas_admin(False)
                with col_btn_enviar_desp:
                    if st.button("📧 SALVAR E REENVIAR PDF/E-MAIL DA SEMANA", key="adm_desp_salvar_enviar"):
                        salvar_despesas_admin(True)

    with st.expander("🗑️ EXCLUIR LANÇAMENTO DE UM PROMOTOR (COM JUSTIFICATIVA)", expanded=False):
        if HISTORICO_GERAL:
            chaves_existentes_del = sorted(list(HISTORICO_GERAL.keys()))
            chave_para_deletar = st.selectbox("Selecione o registro (Promotor + Semana) para apagar:", options=chaves_existentes_del, key="sel_del_reg")
            
            if chave_para_deletar:
                dados_del_item = HISTORICO_GERAL[chave_para_deletar]
                p_del_nome = dados_del_item.get("promotor", "")
                s_del_num = dados_del_item.get("semana_ref", "")
                
                st.warning(f"⚠️ Atenção: Você está selecionando o lançamento do(a) promotor(a) **{p_del_nome}** referente à **Semana {s_del_num}**.")
                
                justificativa_exclusao = st.text_input("✍️ INFORME A JUSTIFICATIVA OBRIGATÓRIA PARA A EXCLUSÃO:", placeholder="Ex: Lançamento duplicado, enviado incorretamente...")
                
                if st.button("🔥 CONFIRMAR E APAGAR ESTE REGISTRO"):
                    if not justificativa_exclusao.strip():
                        st.error("❌ A justificativa é obrigatória para prosseguir com a exclusão!")
                    else:
                        del HISTORICO_GERAL[chave_para_deletar]
                        msg_commit = f"Excluído {chave_para_deletar} por Benedito. Justificativa: {justificativa_exclusao.strip()}"
                        ok_del = salvar_base_historico_github(
                            HISTORICO_GERAL,
                            mensagem_commit=msg_commit
                        )
                        if ok_del:
                            # DISPARA E-MAIL DE AVISO PARA A ADRIANA SOBRE A EXCLUSÃO
                            detalhe_aviso_del = f"O registro do(a) promotor(a) <b>{p_del_nome}</b> referente à <b>Semana {s_del_num}</b> foi <b>APAGADO</b> pelo administrador Benedito Bandola.<br><br><b>Justificativa registrada:</b> {justificativa_exclusao.strip()}"
                            enviar_email_aviso_auditoria(f"Exclusão de Lançamento - {p_del_nome} (Semana {s_del_num})", detalhe_aviso_del)

                            st.success("✅ Registro apagado com sucesso, justificativa registrada e Adriana notificada por e-mail!")
                            st.rerun()
                        else:
                            st.error("Erro ao salvar alteração no GitHub.")
        else:
            st.info("Nenhum registro para excluir.")

    with st.expander("🔄 RECLASSIFICAR SEMANA DE UM LANÇAMENTO (EX: CORRIGIR 40 PARA 39)", expanded=False):
        if HISTORICO_GERAL:
            chaves_existentes = sorted(list(HISTORICO_GERAL.keys()))
            chave_para_editar = st.selectbox("Selecione o registro para alterar a semana:", options=chaves_existentes, key="sel_edit_reg")
            
            if chave_para_editar:
                dados_atual_editar = HISTORICO_GERAL[chave_para_editar]
                promotor_obj = dados_atual_editar.get("promotor", "")
                semana_atual_obj = int(dados_atual_editar.get("semana_ref", "1"))
                
                st.markdown(f"**Promotor:** {promotor_obj} | **Semana Atual no Registro:** {semana_atual_obj}")
                
                nova_semana_alvo = st.number_input("NOVO NÚMERO DA SEMANA CORRETO:", min_value=1, max_value=53, value=semana_atual_obj)
                
                if st.button("⚡ SALVAR NOVA SEMANA PARA ESTE REGISTRO"):
                    seg_n, dom_n = calcular_intervalo_semana(int(nova_semana_alvo))
                    novo_intervalo_str = f"{seg_n.strftime('%d/%m/%Y')} a {dom_n.strftime('%d/%m/%Y')}"
                    
                    dias_nomes_padrao = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]
                    novos_detalhes_reclassificados = []
                    for idx_d, d_nome in enumerate(dias_nomes_padrao):
                        dt_dia_calc = seg_n + timedelta(days=idx_d)
                        dt_str = dt_dia_calc.strftime("%d/%m")
                        
                        km_antigo = 0.0
                        sit_antiga = "Normal"
                        kmi_antigo = 0.0
                        kmf_antigo = 0.0
                        for d_old in dados_atual_editar.get("detalhes", []):
                            if d_old.get("dia") == d_nome:
                                km_antigo = d_old.get("km", 0.0)
                                sit_antiga = d_old.get("sit", "Normal")
                                kmi_antigo = d_old.get("km_ini", 0.0)
                                kmf_antigo = d_old.get("km_fim", 0.0)
                                break
                                
                        novos_detalhes_reclassificados.append({
                            "dia": d_nome,
                            "data": dt_str,
                            "km": km_antigo,
                            "sit": sit_antiga,
                            "km_ini": kmi_antigo,
                            "km_fim": kmf_antigo
                        })

                    dados_atual_editar["semana_ref"] = str(nova_semana_alvo)
                    dados_atual_editar["intervalo_datas"] = novo_intervalo_str
                    dados_atual_editar["detalhes"] = novos_detalhes_reclassificados
                    
                    nova_chave = f"{promotor_obj}_S{nova_semana_alvo}"
                    HISTORICO_GERAL[nova_chave] = dados_atual_editar
                    if chave_para_editar != nova_chave and chave_para_editar in HISTORICO_GERAL:
                        del HISTORICO_GERAL[chave_para_editar]
                    
                    ok_reclassificar = salvar_base_historico_github(
                        HISTORICO_GERAL,
                        mensagem_commit=f"Reclassificado {promotor_obj} para Semana {nova_semana_alvo} com calendário exato"
                    )
                    if ok_reclassificar:
                        # DISPARA E-MAIL DE AVISO PARA A ADRIANA SOBRE A RECLASSIFICAÇÃO
                        detalhe_aviso_rec = f"O lançamento do(a) promotor(a) <b>{promotor_obj}</b> foi reclassificado da <b>Semana {semana_atual_obj}</b> para a <b>Semana {nova_semana_alvo} ({novo_intervalo_str})</b> pelo administrador Benedito Bandola."
                        enviar_email_aviso_auditoria(f"Reclassificação de Semana - {promotor_obj} (Movido para Semana {nova_semana_alvo})", detalhe_aviso_rec)

                        st.success(f"✅ Lançamento movido para a Semana {nova_semana_alvo}, calendário atualizado e Adriana notificada por e-mail!")
                        st.rerun()
                    else:
                        st.error("Erro ao salvar alteração no GitHub.")
        else:
            st.info("Nenhum registro para reclassificar.")

    st.divider()

    if not HISTORICO_GERAL:
        st.info("Nenhum lançamento registrado no sistema até o momento.")
        st.stop()

    semanas_cadastradas = sorted(
        list(set([v.get("semana_ref") for v in HISTORICO_GERAL.values() if "semana_ref" in v])), 
        key=lambda x: int(x) if x.isdigit() else 0
    )

    if not semanas_cadastradas:
        st.warning("Nenhuma semana encontrada nos registros.")
        st.stop()

    semana_atual_default = obter_semana_padrao_inteligente()
    opcoes_semanas_fmt = [f"Semana {s}" for s in semanas_cadastradas]
    
    default_index = 0
    s_atual_str = f"Semana {semana_atual_default}"
    if s_atual_str in opcoes_semanas_fmt:
        default_index = opcoes_semanas_fmt.index(s_atual_str)

    semana_escolhida_str = st.selectbox("📅 SELECIONE A SEMANA PARA CONSULTA:", options=opcoes_semanas_fmt, index=default_index)
    num_semana_sel = semana_escolhida_str.replace("Semana ", "")

    seg_sel, dom_sel = calcular_intervalo_semana(int(num_semana_sel))
    intervalo_sel_str = f"{seg_sel.strftime('%d/%m/%Y')} a {dom_sel.strftime('%d/%m/%Y')}"
    st.markdown(f"<div style='padding:8px 14px; background:#141414; border-left:4px solid #FDD818; margin-bottom:15px;'>📌 <b>PERÍODO DA SEMANA {num_semana_sel}:</b> {intervalo_sel_str}</div>", unsafe_allow_html=True)

    tabela_registros = []
    for chave, dados in HISTORICO_GERAL.items():
        if dados.get("semana_ref") == str(num_semana_sel):
            tabela_registros.append({
                "Chave": chave,
                "Promotor": dados.get("promotor", "Desconhecido"),
                "Status": dados.get("status", "RASCUNHO"),
                "KM Total": dados.get("km_total", 0.0),
                "Valor KM (R$)": dados.get("valor_km", 0.0),
                "Extras (R$)": dados.get("valor_extras", 0.0),
                "Total (R$)": dados.get("valor_total", 0.0),
                "DadosCompletos": dados
            })

    if not tabela_registros:
        st.warning(f"Nenhum lançamento encontrado para a Semana {num_semana_sel}.")
    else:
        df_resumo = pd.DataFrame(tabela_registros)
        
        total_km_semana = df_resumo["KM Total"].sum()
        total_pago_semana = df_resumo["Total (R$)"].sum()
        
        m1, m2, m3 = st.columns(3)
        m1.metric("PROMOTORES LANÇARAM", f"{len(df_resumo)} / {len(PROMOTORES_ATIVOS)}")
        m2.metric("TOTAL KM DA SEMANA", f"{float_para_str_br(total_km_semana)} km")
        m3.metric("VALOR TOTAL DA SEMANA", f"R$ {float_para_str_br(total_pago_semana)}")

        st.write("")
        st.markdown(f"### 📋 RESUMO DOS PROMOTORES — {semana_escolhida_str.upper()}")
        
        df_exibicao = df_resumo[["Promotor", "Status", "KM Total", "Total (R$)"]].copy()
        df_exibicao["KM Total"] = df_exibicao["KM Total"].apply(lambda x: f"{float_para_str_br(x)} km")
        df_exibicao["Total (R$)"] = df_exibicao["Total (R$)"].apply(lambda x: f"R$ {float_para_str_br(x)}")
        st.dataframe(df_exibicao, use_container_width=True, hide_index=True)

        csv_data = df_resumo.drop(columns=["DadosCompletos"]).to_csv(index=False, encoding='utf-8-sig').encode('utf-8')
        st.download_button(
            label=f"📥 BAIXAR DADOS DA {semana_escolhida_str.upper()} EM CSV (EXCEL)",
            data=csv_data,
            file_name=f"relatorio_km_minassal_semana_{num_semana_sel}_{datetime.now().strftime('%Y%m%d')}.csv",
            mime="text/csv"
        )

        st.divider()
        st.markdown("### 🔍 INSPEÇÃO DETALHADA POR PROMOTOR NESTA SEMANA")
        
        promotores_na_semana = df_resumo["Promotor"].tolist()
        promotor_escolhido_detalhe = st.selectbox("Selecione o promotor para ver o diário e despesas:", options=promotores_na_semana)
        
        if promotor_escolhido_detalhe:
            item_filtrado = df_resumo[df_resumo["Promotor"] == promotor_escolhido_detalhe].iloc[0]
            detalhe_item = item_filtrado["DadosCompletos"]
            
            st.markdown(f"**Promotor(a):** {promotor_escolhido_detalhe} | **Status:** {detalhe_item.get('status')}")
            
            dias_det = detalhe_item.get("detalhes", [])
            if dias_det:
                st.markdown("**Quilometragem Diária:**")
                df_dias = pd.DataFrame(dias_det)
                cols_mostrar = [c for c in ["dia", "data", "sit", "km_ini", "km_fim", "km"] if c in df_dias.columns]
                df_dias_ex = df_dias[cols_mostrar].rename(columns={
                    "dia": "Dia", "data": "Data", "sit": "Situação", "km_ini": "KM Inicial", "km_fim": "KM Final", "km": "KM Rodado"
                })
                st.dataframe(df_dias_ex, use_container_width=True, hide_index=True)
            
            gastos_det = detalhe_item.get("gastos_extras", [])
            if gastos_det:
                st.markdown("**Gastos Extras Registrados:**")
                df_gastos = pd.DataFrame(gastos_det)
                st.dataframe(df_gastos, use_container_width=True, hide_index=True)
            else:
                st.info("Nenhum gasto extra registrado por este promotor nesta semana.")

            st.write("")
            obs_para_adriana = st.text_area(
                f"💬 Observação / Justificativa para a Adriana (Exclusivo para este envio de {promotor_escolhido_detalhe}):",
                value=detalhe_item.get("observacao_adriana", ""),
                placeholder="Insira aqui qualquer recado ou justificativa para a Adriana...",
                key=f"obs_adm_{promotor_escolhido_detalhe}_{num_semana_sel}"
            )

            if st.button(f"📧 REENVIAR E-MAIL COM PDF PARA {promotor_escolhido_detalhe.upper()}", type="primary"):
                detalhe_item["observacao_adriana"] = obs_para_adriana.strip()
                HISTORICO_GERAL[item_filtrado["Chave"]] = detalhe_item
                salvar_base_historico_github(HISTORICO_GERAL, mensagem_commit=f"Atualizada observação Adriana para {promotor_escolhido_detalhe}")

                with st.spinner("Gerando PDF e disparando e-mail..."):
                    ok_re, msg_re = enviar_email_com_pdf(promotor_escolhido_detalhe, int(num_semana_sel), intervalo_sel_str, detalhe_item)
                    if ok_re:
                        st.success(f"✅ E-mail reenviado com sucesso para {promotor_escolhido_detalhe} com a observação inclusa!")
                    else:
                        st.error(f"❌ Erro ao enviar e-mail: {msg_re}")

    st.stop()

# ==============================================================================
# ÁREA DE TESTES
# ==============================================================================
if is_area_teste:
    st.markdown("### 🧪 ÁREA DE TESTES E SIMULAÇÃO")
    st.info("Escolha abaixo o promotor (ou todos em lote), informe a semana e clique para gerar e disparar os testes de e-mail com PDF.")
    
    escolha_teste_promotor = st.selectbox("ESCOLHA O PROMOTOR PARA O TESTE:", options=["🔄 Todos os Promotores (Lote)"] + PROMOTORES_ATIVOS)
    num_semana_teste = st.number_input("Nº DA SEMANA PARA O TESTE:", min_value=1, max_value=53, value=obter_semana_padrao_inteligente())
    
    if st.button("⚡ GERAR E DISPARAR TESTE(S) AGORA"):
        promotores_alvo = PROMOTORES_ATIVOS if escolha_teste_promotor == "🔄 Todos os Promotores (Lote)" else [escolha_teste_promotor]
        seg_t, dom_t = calcular_intervalo_semana(num_semana_teste)
        int_str_t = f"{seg_t.strftime('%d/%m/%Y')} a {dom_t.strftime('%d/%m/%Y')}"

        sucessos = 0
        for p_nome in promotores_alvo:
            dias_semana_teste = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta"]
            detalhes_ficticios = []
            km_tot_fict = 0.0
            km_base = 100.0

            for idx_d, d_nome in enumerate(dias_semana_teste):
                dt_dia_calc = seg_t + timedelta(days=idx_d)
                dt_d = dt_dia_calc.strftime("%d/%m")
                sit_f = "Normal"
                km_d_f = round(random.uniform(45.0, 95.0), 1)
                kmi_f = km_base
                kmf_f = km_base + km_d_f
                km_base = kmf_f

                detalhes_ficticios.append({
                    "dia": d_nome,
                    "data": dt_d,
                    "km": km_d_f,
                    "sit": sit_f,
                    "km_ini": kmi_f,
                    "km_fim": kmf_f
                })
                km_tot_fict += km_d_f

            gastos_fict = [{"data": seg_t.strftime("%d/%m"), "desc": "Almoço de Teste", "valor": 42.50}, {"data": seg_t.strftime("%d/%m"), "desc": "Estacionamento", "valor": 15.00}]
            v_km_fict = km_tot_fict * VALOR_KM_TAXA
            v_ext_fict = sum(g["valor"] for g in gastos_fict)
            v_tot_fict = v_km_fict + v_ext_fict

            payload_teste = {
                "id": int(datetime.now().timestamp()),
                "semana_ref": str(num_semana_teste),
                "intervalo_datas": int_str_t,
                "promotor": p_nome,
                "status": "FINALIZADO",
                "is_teste": True,
                "km_total": km_tot_fict,
                "valor_km": v_km_fict,
                "valor_extras": v_ext_fict,
                "valor_total": v_tot_fict,
                "gastos_extras": gastos_fict,
                "detalhes": detalhes_ficticios,
                "observacao_adriana": "Teste automatizado do sistema."
            }

            chave_reg_t = f"{p_nome}_S{num_semana_teste}"
            HISTORICO_GERAL[chave_reg_t] = payload_teste
            ok_mail, _ = enviar_email_com_pdf(p_nome, num_semana_teste, int_str_t, payload_teste)
            if ok_mail:
                sucessos += 1

        ok_salvar = salvar_base_historico_github(HISTORICO_GERAL, mensagem_commit=f"Testes em lote S{num_semana_teste}")
        if ok_salvar and sucessos > 0:
            st.success(f"✅ Testes executados com sucesso! {sucessos} relatório(s) gerado(s) e e-mail(s) disparado(s).")
            st.balloons()
        else:
            st.warning("Houve falha ao salvar no GitHub ou disparar os e-mails.")

    st.write("")
    if st.button("⬅️ VOLTAR À SELEÇÃO DE PERFIL"):
        st.session_state.usuario_ativo = None
        st.rerun()
    st.stop()

# ==============================================================================
# FLUXO NORMAL DO PROMOTOR (SEM OPÇÃO DE EXCLUIR LANÇAMENTOS)
# ==============================================================================
dados_promotor_atual = DADOS_PROMOTORES.get(promotor_sel, {})

col_tit, col_sair = st.columns([3, 1])
with col_tit:
    st.markdown("<h2 style='color:#FDD818 !important; margin:0;'># CONTROLE DE KM</h2>", unsafe_allow_html=True)
with col_sair:
    st.write("")
    if st.button("TROCAR 🔄"):
        st.session_state.usuario_ativo = None
        st.session_state.clear()
        st.rerun()

st.markdown(f"**PROMOTOR(A):** {promotor_sel}")
st.caption(f"🏠 {dados_promotor_atual.get('endereco', 'Não cadastrado')}")

st.divider()

st.markdown("### 🎯 QUAL É A SEMANA QUE DESEJA INFORMAR?")
st.caption("Selecione com atenção o número da semana correspondente aos seus lançamentos.")

semana_padrao_default = obter_semana_padrao_inteligente()
num_semana = st.number_input("Nº DA SEMANA DE REFERÊNCIA:", min_value=1, max_value=53, value=semana_padrao_default)

segunda = datetime.combine(resolver_segunda_semana(num_semana), datetime.min.time())
domingo = segunda + timedelta(days=6)
intervalo_str = f"{segunda.strftime('%d/%m/%Y')} a {domingo.strftime('%d/%m/%Y')}"
classificacao_semana = classificar_semana_promotor(segunda)

modo_especial_semana = semana_especial_ativa(MODO_ESPECIAL_LIGADO, segunda)
envio_liberado = envio_especial_liberado(MODO_ESPECIAL_LIGADO, segunda)
if modo_especial_semana:
    st.warning("🎄 **ÚLTIMA SEMANA DO ANO:** por motivo das férias coletivas a partir de 23/12, lance somente **segunda (21/12)** e **terça (22/12)**. A quilometragem de terça pode ser estimada. O envio desta semana fica liberado somente hoje e amanhã (21 e 22/12).")
    if not envio_liberado:
        st.error("🔒 O prazo de envio desta semana já encerrou (era somente 21 e 22/12/2026). Não é mais possível salvar rascunho nem finalizar esta semana pelo aplicativo.")

if modo_especial_semana:
    st.markdown(f"""
<div style='padding: 14px; background: #141414; border: 1px solid #333; border-left: 5px solid #FDD818; border-radius: 6px; margin-bottom: 20px;'>
    <h4 style='color: #FDD818 !important; margin: 0 0 8px 0;'>📌 ÚLTIMA SEMANA DO ANO — SEMANA {num_semana}:</h4>
    <p style='font-size: 16px; margin: 0 0 10px 0;'><b>Lançar somente segunda e terça (férias coletivas a partir de 23/12/2026)</b></p>
    <hr style='border-color: #222; margin: 8px 0;'/>
    <ul style='font-size: 13px; color: #AAA; margin: 4px 0 0 0; padding-left: 20px;'>
        <li>Segunda-feira: {(segunda).strftime('%d/%m/%Y')}</li>
        <li>Terça-feira: {(segunda + timedelta(days=1)).strftime('%d/%m/%Y')} (pode ser estimada)</li>
    </ul>
</div>
""", unsafe_allow_html=True)
else:
    st.markdown(f"""
<div style='padding: 14px; background: #141414; border: 1px solid #333; border-left: 5px solid #FDD818; border-radius: 6px; margin-bottom: 20px;'>
    <h4 style='color: #FDD818 !important; margin: 0 0 8px 0;'>📌 CALENDÁRIO EXATO DA SEMANA {num_semana}:</h4>
    <p style='font-size: 16px; margin: 0 0 10px 0;'><b>De {segunda.strftime('%d/%m/%Y')} até {domingo.strftime('%d/%m/%Y')}</b></p>
    <hr style='border-color: #222; margin: 8px 0;'/>
    <p style='font-size: 13px; color: #CCC; margin: 0;'><b>Datas oficiais de cada dia desta semana:</b></p>
    <ul style='font-size: 13px; color: #AAA; margin: 4px 0 0 0; padding-left: 20px;'>
        <li>Segunda-feira: {(segunda).strftime('%d/%m/%Y')}</li>
        <li>Terça-feira: {(segunda + timedelta(days=1)).strftime('%d/%m/%Y')}</li>
        <li>Quarta-feira: {(segunda + timedelta(days=2)).strftime('%d/%m/%Y')}</li>
        <li>Quinta-feira: {(segunda + timedelta(days=3)).strftime('%d/%m/%Y')}</li>
        <li>Sexta-feira: {(segunda + timedelta(days=4)).strftime('%d/%m/%Y')}</li>
        <li>Sábado: {(segunda + timedelta(days=5)).strftime('%d/%m/%Y')} (Opcional)</li>
        <li>Domingo: {(segunda + timedelta(days=6)).strftime('%d/%m/%Y')} (Opcional)</li>
    </ul>
</div>
    """, unsafe_allow_html=True)

chave_registro = f"{promotor_sel}_S{num_semana}"
dados_salvos = HISTORICO_GERAL.get(chave_registro, None)

st.divider()

esta_finalizado = False
if dados_salvos and dados_salvos.get("status") == "FINALIZADO":
    esta_finalizado = True
    is_t = dados_salvos.get("is_teste", False)
    txt_t = " [TESTE]" if is_t else ""
    st.success(f"🔒 **SEMANA {num_semana} FINALIZADA E TRANSMITIDA{txt_t}.** Todos os campos estão bloqueados.")
    if classificacao_semana == "passada":
        st.info("✏️ Esta é a semana passada. Se precisar corrigir a quilometragem já enviada, use o botão abaixo. Ao finalizar de novo, o e-mail com o PDF é reenviado com os valores corrigidos.")
        if st.button("✏️ CORRIGIR QUILOMETRAGEM JÁ ENVIADA (SEMANA PASSADA)"):
            dados_salvos["status"] = "RASCUNHO"
            dados_salvos["correcao_semana_passada"] = True
            HISTORICO_GERAL[chave_registro] = dados_salvos
            sucesso_reabrir = salvar_base_historico_github(
                HISTORICO_GERAL,
                mensagem_commit=f"Reaberto para correção da semana passada S{num_semana} - {promotor_sel}"
            )
            if sucesso_reabrir:
                st.success("Semana passada destravada para correção!")
                st.rerun()
    elif classificacao_semana == "encerrada":
        st.info("🔒 Esta semana já está encerrada. Correções de semanas anteriores à semana passada só o gestor pode fazer.")
    else:
        if st.button("🔓 REABRIR PARA CORREÇÃO"):
            dados_salvos["status"] = "RASCUNHO"
            HISTORICO_GERAL[chave_registro] = dados_salvos
            sucesso_reabrir = salvar_base_historico_github(
                HISTORICO_GERAL,
                mensagem_commit=f"Reaberto para edição S{num_semana} - {promotor_sel}"
            )
            if sucesso_reabrir:
                st.success("Semana destravada com sucesso!")
                st.rerun()
elif dados_salvos:
    if dados_salvos.get("correcao_semana_passada"):
        st.warning(f"✏️ Você está corrigindo a quilometragem já enviada da Semana {num_semana} (semana passada). Ao finalizar de novo, o e-mail com o PDF é reenviado com os valores corrigidos.")
    else:
        st.warning(f"📝 Rascunho da Semana {num_semana} salvo em aberto. Edição liberada.")

# ==============================================================================
# REGISTROS DIÁRIOS (QUILOMETRAGEM COM CALENDÁRIO EXATO VINCULADO)
# ==============================================================================
st.markdown("### 📋 REGISTROS DIÁRIOS DE QUILOMETRAGEM")

mapa_dados_salvos = {}
if dados_salvos and "detalhes" in dados_salvos:
    mapa_dados_salvos = {d["dia"]: d for d in dados_salvos["detalhes"]}

if modo_especial_semana:
    # Ultima semana do ano: somente segunda e terca, sem opcoes de fim de semana.
    # Dias antigos salvos alem de terca nao sao apagados do JSON ate salvar de novo.
    dias_semana = ["Segunda", "Terça"]
else:
    tem_sabado_salvo = "Sábado" in mapa_dados_salvos
    tem_domingo_salvo = "Domingo" in mapa_dados_salvos

    col_flag1, col_flag2 = st.columns(2)
    with col_flag1:
        habilitar_sabado = st.checkbox("📅 Habilitar Sábado", value=tem_sabado_salvo, disabled=esta_finalizado)
    with col_flag2:
        habilitar_domingo = st.checkbox("📅 Habilitar Domingo", value=tem_domingo_salvo, disabled=esta_finalizado)

    dias_semana = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta"]
    if habilitar_sabado:
        dias_semana.append("Sábado")
    if habilitar_domingo:
        dias_semana.append("Domingo")

detalhes_dias = []
km_total_calculado = 0.0
km_fim_anterior = 0.0

for i, dia_nome in enumerate(dias_semana):
    data_dia_dt = segunda + timedelta(days=i)
    data_dia = data_dia_dt.strftime("%d/%m")
    
    dados_dia_salvo = mapa_dados_salvos.get(dia_nome, {})

    with st.expander(f"📌 {dia_nome.upper()} ({data_dia_dt.strftime('%d/%m/%Y')})", expanded=(i == 0 or bool(dados_dia_salvo))):
        sit_default = dados_dia_salvo.get("sit", "Normal")
        idx_sit = SITUACOES.index(sit_default) if sit_default in SITUACOES else 0
        sit_sel = st.selectbox(
            f"Situação ({dia_nome})", 
            SITUACOES, 
            index=idx_sit, 
            disabled=esta_finalizado,
            key=f"sit_{dia_nome}"
        )

        dia_eh_normal = (sit_sel == "Normal")

        col_kmi, col_kmf = st.columns(2)
        with col_kmi:
            def_kmi = str_br_para_float(dados_dia_salvo.get("km_ini", km_fim_anterior))
            km_ini_str = st.text_input(
                f"KM Inicial ({dia_nome})", 
                value=float_para_str_br(def_kmi).replace(",00", ""), 
                disabled=esta_finalizado or (not dia_eh_normal),
                key=f"kmi_{dia_nome}"
            )
            km_ini = str_br_para_float(km_ini_str)

        with col_kmf:
            if dia_eh_normal:
                val_salvo_kmf = dados_dia_salvo.get("km_fim", None)
                if val_salvo_kmf is not None and str(val_salvo_kmf) not in ["0", "0.0", ""]:
                    def_kmf = str_br_para_float(val_salvo_kmf)
                else:
                    def_kmf = def_kmi
            else:
                def_kmf = km_ini

            km_fim_str = st.text_input(
                f"KM Final ({dia_nome})", 
                value=float_para_str_br(def_kmf).replace(",00", ""), 
                disabled=esta_finalizado or (not dia_eh_normal),
                key=f"kmf_{dia_nome}"
            )
            km_fim = str_br_para_float(km_fim_str)

        km_dia = 0.0
        if dia_eh_normal and km_fim > 0.0:
            if km_fim < km_ini:
                st.error("⚠️ KM Final não pode ser menor que o KM Inicial!")
            else:
                km_dia = km_fim - km_ini
                km_fim_anterior = km_fim
                st.markdown(f"<span style='color:#FDD818; font-weight:bold;'>🚘 KM Rodado: {float_para_str_br(km_dia)} km</span>", unsafe_allow_html=True)
        elif not dia_eh_normal:
            km_fim_anterior = km_ini

        km_total_calculado += km_dia

        detalhes_dias.append({
            "dia": dia_nome,
            "data": data_dia,
            "km": km_dia,
            "sit": sit_sel,
            "km_ini": km_ini,
            "km_fim": km_fim
        })

# ==============================================================================
# GASTOS EXTRAS
# ==============================================================================
st.divider()
st.markdown("### 💰 GASTOS EXTRAS")

if "lista_gastos_extras" not in st.session_state:
    gastos_salvos_default = dados_salvos.get("gastos_extras", []) if dados_salvos else []
    if gastos_salvos_default:
        st.session_state.lista_gastos_extras = gastos_salvos_default
    else:
        st.session_state.lista_gastos_extras = []

if not esta_finalizado:
    if st.button("➕ ADICIONAR DESPESA EXTRA"):
        st.session_state.lista_gastos_extras.append({"data": segunda.strftime("%d/%m"), "desc": "", "valor": 0.0})
        st.rerun()

gastos_extras = []
for idx, g_item in enumerate(st.session_state.lista_gastos_extras):
    col_dt, col_desc, col_val, col_del = st.columns([1.2, 2.6, 1.8, 1.2])
    
    with col_dt:
        g_data_str = st.text_input(
            "Data",
            value=g_item.get("data", segunda.strftime("%d/%m")),
            placeholder="DD/MM",
            disabled=esta_finalizado,
            key=f"gdata_{idx}",
            label_visibility="collapsed"
        )
    with col_desc:
        g_desc = st.text_input(
            "Descrição", 
            value=g_item.get("desc", ""), 
            placeholder="Ex: Almoço...", 
            disabled=esta_finalizado,
            key=f"gdesc_{idx}",
            label_visibility="collapsed"
        )
    with col_val:
        v_salvo_num = g_item.get("valor", 0.0)
        v_salvo_txt = float_para_str_br(v_salvo_num) if v_salvo_num > 0 else ""
        g_val_txt = st.text_input(
            "Valor R$", 
            value=v_salvo_txt, 
            placeholder="0,00", 
            disabled=esta_finalizado,
            key=f"gval_{idx}",
            label_visibility="collapsed"
        )
        v_float = str_br_para_float(g_val_txt)

    with col_del:
        if not esta_finalizado:
            if st.button("🗑️ APAGAR", key=f"del_gasto_{idx}"):
                st.session_state.lista_gastos_extras.pop(idx)
                st.rerun()

    if g_desc.strip() and v_float > 0 and g_data_str.strip():
        gastos_extras.append({"data": g_data_str.strip(), "desc": g_desc.strip(), "valor": v_float})

# ==============================================================================
# RESUMO FINANCEIRO
# ==============================================================================
st.divider()
st.markdown("### 📊 FECHAMENTO DA SEMANA")

valor_total_km = km_total_calculado * VALOR_KM_TAXA
valor_extras_total = sum(g["valor"] for g in gastos_extras)
valor_total_reembolso = valor_total_km + valor_extras_total

c_km, c_ext, c_tot = st.columns(3)
c_km.metric("REEMBOLSO KM", f"R$ {float_para_str_br(valor_total_km)}")
c_ext.metric("GASTOS EXTRAS", f"R$ {float_para_str_br(valor_extras_total)}")
c_tot.metric("TOTAL A RECEBER", f"R$ {float_para_str_br(valor_total_reembolso)}")

def construir_payload(status_envio):
    return {
        "id": int(datetime.now().timestamp()),
        "semana_ref": str(num_semana),
        "intervalo_datas": intervalo_str,
        "promotor": promotor_sel,
        "status": status_envio,
        "is_teste": False,
        "km_total": km_total_calculado,
        "valor_km": valor_total_km,
        "valor_extras": valor_extras_total,
        "valor_total": valor_total_reembolso,
        "gastos_extras": gastos_extras,
        "detalhes": detalhes_dias,
        "observacao_adriana": dados_salvos.get("observacao_adriana", "") if dados_salvos else "",
        "observacao_ultima_semana": OBS_ULTIMA_SEMANA if modo_especial_semana else (dados_salvos.get("observacao_ultima_semana", "") if dados_salvos else ""),
        "correcao_semana_passada": bool(dados_salvos.get("correcao_semana_passada")) if dados_salvos else False,
        "observacao_correcao_semana_passada": OBS_CORRECAO_SEMANA_PASSADA if (status_envio == "FINALIZADO" and dados_salvos and dados_salvos.get("correcao_semana_passada")) else (dados_salvos.get("observacao_correcao_semana_passada", "") if dados_salvos else "")
    }

st.write("")
if not esta_finalizado:
    col_btn1, col_btn2 = st.columns(2)

    with col_btn1:
        if st.button("SALVAR RASCUNHO 💾", disabled=not envio_liberado):
            payload = construir_payload("RASCUNHO")
            HISTORICO_GERAL[chave_registro] = payload
            sucesso = salvar_base_historico_github(
                HISTORICO_GERAL, 
                mensagem_commit=f"Rascunho S{num_semana} - {promotor_sel}"
            )
            if sucesso:
                st.success(f"Rascunho da Semana {num_semana} salvo com sucesso!")
                st.rerun()

    with col_btn2:
        st.markdown(f"<p style='font-size: 13px; color: #EDEDED; line-height: 1.4; margin-bottom: 8px;'>⚠️ <b>ATENÇÃO:</b> Você está enviando os dados referentes à <b>Semana {num_semana} ({intervalo_str})</b>. Confirmo que a semana está correta e assumo total responsabilidade pelas informações.</p>", unsafe_allow_html=True)
        
        confirmacao_texto = st.text_input(f"DIGITE 'SIM' PARA CONFIRMAR O ENVIO DA SEMANA {num_semana}:", placeholder="Digite SIM aqui", key=f"conf_envio_s{num_semana}")
        termo_aceito = st.checkbox("Li e concordo com os termos e valores informados")
        
        if st.button("FINALIZAR SEMANA 🚀", type="primary", disabled=not envio_liberado):
            if confirmacao_texto.strip().upper() != "SIM":
                st.error(f"❌ Você precisa digitar 'SIM' no campo acima confirmando que está enviando a Semana {num_semana}!")
            elif not termo_aceito:
                st.error("❌ Você precisa marcar o termo de confirmação e responsabilidade antes de finalizar a semana!")
            else:
                payload = construir_payload("FINALIZADO")
                HISTORICO_GERAL[chave_registro] = payload
                sucesso = salvar_base_historico_github(
                    HISTORICO_GERAL, 
                    mensagem_commit=f"FINALIZADO S{num_semana} - {promotor_sel}"
                )
                if sucesso:
                    ok_email, msg_email = enviar_email_com_pdf(promotor_sel, num_semana, intervalo_str, payload)
                    if ok_email:
                        st.success(f"Semana {num_semana} finalizada, bloqueada e e-mail com PDF executivo enviado com sucesso!")
                    else:
                        st.warning(f"Semana finalizada no GitHub, mas houve um erro ao enviar o e-mail: {msg_email}")
                    st.balloons()
                    st.rerun()

st.markdown("<br><hr><p style='text-align: center; color: #555555; font-size: 11px;'>Desenvolvido por Benedito Bandola</p>", unsafe_allow_html=True)
