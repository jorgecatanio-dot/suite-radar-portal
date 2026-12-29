import hashlib
import json
import os
import re
import unicodedata
from datetime import datetime
from pathlib import Path

import streamlit as st

# -----------------------------
# Configurações gerais
# -----------------------------
st.set_page_config(
    page_title="Suite Radar 14.133 — Envio de Edital",
    page_icon="🛡️",
    layout="centered",
)

PASTA_BASE = Path("recebidos")
EXTENSOES_PERMITIDAS = ["pdf", "xls", "xlsx", "zip"]
TAMANHO_MAX_MB = 50


def normalizar_texto(texto: str) -> str:
    """Remove acentos e deixa minúsculo para validar compliance sem falhas."""
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return sem_acento.strip().lower()


def eh_sao_bonifacio(*campos: str) -> bool:
    """Bloqueia variações como 'São Bonifácio', 'sao bonifacio/sc', etc."""
    for campo in campos:
        if "sao bonifacio" in normalizar_texto(campo):
            return True
    return False


def gerar_protocolo() -> str:
    agora = datetime.now()
    return f"SR-{agora.strftime('%Y%m%d-%H%M%S')}"


def sanitizar_nome_arquivo(nome: str) -> str:
    """Evita caracteres problemáticos no Windows e em caminhos."""
    nome_limpo = os.path.basename(nome)
    nome_limpo = re.sub(r"[^a-zA-Z0-9._\-() ]+", "_", nome_limpo)
    return nome_limpo.strip() or "arquivo_sem_nome"


def calcular_sha512(dados: bytes) -> str:
    return hashlib.sha512(dados).hexdigest()


# -----------------------------
# Interface
# -----------------------------
st.title("🛡️ Suite Radar 14.133")
st.subheader("Portal de Recebimento de Edital e Auditoria de Integridade")
st.caption("Envie o pacote completo da licitação (Lei nº 14.133/2021) para triagem técnica.")

with st.form("form_envio_edital", clear_on_submit=False):
    st.markdown("### 1. Identificação")
    col1, col2 = st.columns(2)
    with col1:
        modo = st.selectbox("Modo de Atendimento", ["Cliente Final", "White Label"])
        nome_empresa = st.text_input("Empresa / Escritório Parceiro *")
        municipio_empresa = st.text_input("Município / UF da Empresa *")
    with col2:
        email_contato = st.text_input("E-mail ou WhatsApp para retorno *")
        orgao_certame = st.text_input("Órgão / Município do Certame *")
        numero_edital = st.text_input("Nº do Edital / Processo (ex.: 275/2026/PMP)")

    link_pncp = st.text_input("Link do PNCP ou Portal (opcional)")

    st.markdown("### 2. Pacote de Arquivos")
    st.caption(
        f"Formatos aceitos: {', '.join(e.upper() for e in EXTENSOES_PERMITIDAS)} "
        f"| Limite sugerido: {TAMANHO_MAX_MB} MB por arquivo."
    )
    arquivos = st.file_uploader(
        "Selecione o Edital, TR, Planilhas, Projetos, Matriz de Riscos ou um arquivo .ZIP",
        type=EXTENSOES_PERMITIDAS,
        accept_multiple_files=True,
    )

    observacoes = st.text_area(
        "Observações ou foco da análise (opcional)",
        placeholder="Ex.: Conferir Art. 59, prazo pós-disputa e pontos para esclarecimento (Art. 164).",
    )

    aceite_lgpd = st.checkbox(
        "Declaro que autorizo o uso destes documentos exclusivamente para a análise técnica "
        "do certame informado, nos termos da LGPD."
    )

    enviado = st.form_submit_button("Enviar Pacote e Gerar Manifesto SHA-512", use_container_width=True)

# -----------------------------
# Validação e Processamento
# -----------------------------
if enviado:
    # 1. Trava ética absoluta (São Bonifácio/SC)
    if eh_sao_bonifacio(orgao_certame, municipio_empresa):
        st.error(
            "⛔ **BLOQUEIO DE COMPLIANCE:** Não é permitida a prestação de consultoria, "
            "análise estratégica ou elaboração de peças para licitações ou empresas vinculadas "
            "ao município de **São Bonifácio/SC**."
        )
        st.stop()

    # 2. Validações obrigatórias
    erros = []
    if not nome_empresa.strip():
        erros.append("Informe o nome da empresa ou escritório.")
    if not municipio_empresa.strip():
        erros.append("Informe o município/UF da empresa.")
    if not email_contato.strip():
        erros.append("Informe um e-mail ou WhatsApp para retorno.")
    if not orgao_certame.strip():
        erros.append("Informe o órgão/município do certame.")
    if not arquivos:
        erros.append("Anexe pelo menos um arquivo do certame.")
    if not aceite_lgpd:
        erros.append("Marque o aceite de uso dos documentos (LGPD).")

    for arq in arquivos or []:
        tamanho_mb = arq.size / (1024 * 1024)
        if tamanho_mb > TAMANHO_MAX_MB:
            erros.append(f"O arquivo '{arq.name}' excede {TAMANHO_MAX_MB} MB ({tamanho_mb:.1f} MB).")

    if erros:
        for e in erros:
            st.warning(f"⚠️ {e}")
        st.stop()

    # 3. Salvamento isolado e geração do manifesto SHA-512
    protocolo = gerar_protocolo()
    pasta_protocolo = PASTA_BASE / protocolo
    pasta_protocolo.mkdir(parents=True, exist_ok=True)

    registros_arquivos = []
    for arq in arquivos:
        dados = arq.getvalue()
        nome_seguro = sanitizar_nome_arquivo(arq.name)
        caminho_destino = pasta_protocolo / nome_seguro
        caminho_destino.write_bytes(dados)

        registros_arquivos.append(
            {
                "nome_original": arq.name,
                "nome_salvo": nome_seguro,
                "tamanho_bytes": len(dados),
                "sha512": calcular_sha512(dados),
            }
        )

    manifesto = {
        "protocolo": protocolo,
        "data_hora_envio": datetime.now().isoformat(timespec="seconds"),
        "trava_compliance": {
            "status": "LIBERADA",
            "bloqueio_municipio": "São Bonifácio/SC",
        },
        "configuracao": {
            "modo": modo,
        },
        "cliente": {
            "empresa": nome_empresa.strip(),
            "municipio_uf": municipio_empresa.strip(),
            "contato": email_contato.strip(),
        },
        "certame": {
            "orgao_municipio": orgao_certame.strip(),
            "numero_edital": numero_edital.strip(),
            "link_pncp": link_pncp.strip(),
            "observacoes": observacoes.strip(),
        },
        "integridade_pacote": {
            "algoritmo": "SHA-512",
            "total_arquivos": len(registros_arquivos),
            "arquivos": registros_arquivos,
        },
    }

    manifesto_bytes = json.dumps(manifesto, ensure_ascii=False, indent=2).encode("utf-8")
    (pasta_protocolo / "manifesto_integridade.json").write_bytes(manifesto_bytes)

    st.success(f"✅ Pacote recebido com sucesso! **Protocolo: `{protocolo}`**")
    st.info(
        f"Foram salvos **{len(registros_arquivos)} arquivo(s)** em `{pasta_protocolo}` "
        "com conferência de integridade **SHA-512**."
    )

    with st.expander("Visualizar resumo do manifesto_integridade.json"):
        st.json(manifesto)

    st.download_button(
        label="⬇️ Baixar Recibo (manifesto_integridade.json)",
        data=manifesto_bytes,
        file_name=f"manifesto_{protocolo}.json",
        mime="application/json",
        use_container_width=True,
    )