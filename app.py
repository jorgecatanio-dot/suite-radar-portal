import hashlib
import io
import json
import os
import re
import unicodedata
import zipfile
from datetime import datetime
from pathlib import Path

import streamlit as st

# -----------------------------
# Configurações gerais
# -----------------------------
st.set_page_config(
    page_title="Suite Radar 14.133 — Portal de Editais",
    page_icon="🛡️",
    layout="centered",
)

PASTA_BASE = Path("recebidos")
EXTENSOES_UPLOAD = ["pdf", "xls", "xlsx", "zip"]
EXTENSOES_INTERNAS_ZIP = {"pdf", "xls", "xlsx"}
TAMANHO_MAX_ARQUIVO_MB = 50
TAMANHO_MAX_ZIP_EXTRAIDO_MB = 250


def obter_senha_admin() -> str:
    try:
        return st.secrets["ADMIN_PASSWORD"]
    except Exception:
        return os.environ.get("ADMIN_PASSWORD", "radar14133")


def normalizar_texto(texto: str) -> str:
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return sem_acento.strip().lower()


def eh_sao_bonifacio(*campos: str) -> bool:
    return any("sao bonifacio" in normalizar_texto(c) for c in campos)


def gerar_protocolo() -> str:
    return f"SR-{datetime.now().strftime('%Y%m%d-%H%M%S')}"


def sanitizar_nome_arquivo(nome: str) -> str:
    nome_limpo = os.path.basename(nome)
    nome_limpo = re.sub(r"[^a-zA-Z0-9._\-() ]+", "_", nome_limpo)
    return nome_limpo.strip() or "arquivo_sem_nome"


def calcular_sha512(dados: bytes) -> str:
    return hashlib.sha512(dados).hexdigest()


def compactar_pasta_em_memoria(pasta: Path) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in sorted(pasta.iterdir()):
            if item.is_file():
                zf.write(item, arcname=item.name)
    return buffer.getvalue()


# -----------------------------
# Cabeçalho e Abas
# -----------------------------
st.title("🛡️ Suite Radar 14.133")
aba_envio, aba_admin = st.tabs(["📤 Enviar Edital", "🔒 Área Admin"])

# =============================
# ABA 1: ENVIO DO CLIENTE
# =============================
with aba_envio:
    st.subheader("Recebimento de Edital e Auditoria de Integridade")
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
            f"Se houver mais de 10 arquivos, compacte a pasta em 1 único **.ZIP** e envie. "
            f"O sistema descompacta e gera o SHA-512 de cada PDF/XLS/XLSX. Limite: {TAMANHO_MAX_ARQUIVO_MB} MB por arquivo."
        )
        arquivos = st.file_uploader(
            "Selecione o Edital, TR, Planilhas, Projetos ou 1 arquivo .ZIP com tudo",
            type=EXTENSOES_UPLOAD,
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

    if enviado:
        if eh_sao_bonifacio(orgao_certame, municipio_empresa):
            st.error(
                "⛔ **BLOQUEIO DE COMPLIANCE:** Não é permitida a prestação de consultoria, "
                "análise estratégica ou elaboração de peças para licitações ou empresas vinculadas "
                "ao município de **São Bonifácio/SC**."
            )
            st.stop()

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
            if tamanho_mb > TAMANHO_MAX_ARQUIVO_MB:
                erros.append(f"O arquivo '{arq.name}' excede {TAMANHO_MAX_ARQUIVO_MB} MB ({tamanho_mb:.1f} MB).")

        if erros:
            for e in erros:
                st.warning(f"⚠️ {e}")
            st.stop()

        protocolo = gerar_protocolo()
        pasta_protocolo = PASTA_BASE / protocolo
        pasta_protocolo.mkdir(parents=True, exist_ok=True)

        registros_arquivos = []
        total_extraido_bytes = 0
        limite_extraido_bytes = TAMANHO_MAX_ZIP_EXTRAIDO_MB * 1024 * 1024

        for arq in arquivos:
            dados = arq.getvalue()
            if arq.name.lower().endswith(".zip"):
                try:
                    with zipfile.ZipFile(io.BytesIO(dados)) as zf:
                        for info in zf.infolist():
                            if info.is_dir():
                                continue
                            nome_interno = info.filename
                            if "__MACOSX" in nome_interno or os.path.basename(nome_interno).startswith("."):
                                continue
                            ext = Path(nome_interno).suffix.lower().lstrip(".")
                            if ext not in EXTENSOES_INTERNAS_ZIP:
                                continue

                            total_extraido_bytes += info.file_size
                            if total_extraido_bytes > limite_extraido_bytes:
                                st.error(
                                    f"⛔ O conteúdo descompactado excede {TAMANHO_MAX_ZIP_EXTRAIDO_MB} MB."
                                )
                                st.stop()

                            dados_interno = zf.read(info)
                            nome_seguro = sanitizar_nome_arquivo(nome_interno)
                            (pasta_protocolo / nome_seguro).write_bytes(dados_interno)

                            registros_arquivos.append(
                                {
                                    "origem": f"ZIP:{arq.name}",
                                    "nome_original": nome_interno,
                                    "nome_salvo": nome_seguro,
                                    "tamanho_bytes": len(dados_interno),
                                    "sha512": calcular_sha512(dados_interno),
                                }
                            )
                except zipfile.BadZipFile:
                    st.error(f"⛔ O arquivo '{arq.name}' não é um .ZIP válido ou está corrompido.")
                    st.stop()
            else:
                nome_seguro = sanitizar_nome_arquivo(arq.name)
                (pasta_protocolo / nome_seguro).write_bytes(dados)
                registros_arquivos.append(
                    {
                        "origem": "UPLOAD_DIRETO",
                        "nome_original": arq.name,
                        "nome_salvo": nome_seguro,
                        "tamanho_bytes": len(dados),
                        "sha512": calcular_sha512(dados),
                    }
                )

        if not registros_arquivos:
            st.warning("⚠️ Nenhum arquivo PDF, XLS ou XLSX válido foi encontrado no pacote.")
            st.stop()

        manifesto = {
            "protocolo": protocolo,
            "data_hora_envio": datetime.now().isoformat(timespec="seconds"),
            "trava_compliance": {
                "status": "LIBERADA",
                "bloqueio_municipio": "São Bonifácio/SC",
            },
            "configuracao": {"modo": modo},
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
        st.info(f"Foram salvos **{len(registros_arquivos)} arquivo(s)** com conferência **SHA-512**.")

        with st.expander("Visualizar resumo do manifesto_integridade.json"):
            st.json(manifesto)

        st.download_button(
            label="⬇️ Baixar Recibo (manifesto_integridade.json)",
            data=manifesto_bytes,
            file_name=f"manifesto_{protocolo}.json",
            mime="application/json",
            use_container_width=True,
        )

# =============================
# ABA 2: ÁREA ADMIN
# =============================
with aba_admin:
    st.subheader("Protocolos Recebidos")
    st.caption(
        "Atenção: no plano gratuito do Streamlit Cloud, esta pasta é temporária e "
        "pode ser limpa quando o servidor reinicia."
    )

    senha_digitada = st.text_input("Senha de administrador", type="password")
    if not senha_digitada:
        st.info("Digite a senha para visualizar e baixar os pacotes enviados.")
    elif senha_digitada != obter_senha_admin():
        st.error("Senha incorreta.")
    else:
        if not PASTA_BASE.exists():
            st.info("Nenhum pacote recebido ainda nesta sessão do servidor.")
        else:
            pastas = sorted([p for p in PASTA_BASE.iterdir() if p.is_dir()], reverse=True)
            if not pastas:
                st.info("Nenhum pacote recebido ainda nesta sessão do servidor.")
            else:
                st.success(f"**{len(pastas)}** protocolo(s) disponível(is) neste servidor.")
                for pasta in pastas:
                    manifesto_path = pasta / "manifesto_integridade.json"
                    titulo = pasta.name
                    manifesto_dados = None

                    if manifesto_path.exists():
                        manifesto_dados = json.loads(manifesto_path.read_text(encoding="utf-8"))
                        orgao = manifesto_dados.get("certame", {}).get("orgao_municipio", "")
                        edital = manifesto_dados.get("certame", {}).get("numero_edital", "")
                        total = manifesto_dados.get("integridade_pacote", {}).get("total_arquivos", 0)
                        titulo = f"{pasta.name} — {orgao} ({edital}) | {total} arq."

                    with st.expander(titulo):
                        if manifesto_dados:
                            st.write(
                                f"**Cliente:** {manifesto_dados['cliente']['empresa']} "
                                f"| **Contato:** {manifesto_dados['cliente']['contato']} "
                                f"| **Modo:** {manifesto_dados['configuracao']['modo']}"
                            )
                            st.json(manifesto_dados)

                        pacote_zip = compactar_pasta_em_memoria(pasta)
                        st.download_button(
                            label=f"⬇️ Baixar pacote completo ({pasta.name}.zip)",
                            data=pacote_zip,
                            file_name=f"{pasta.name}.zip",
                            mime="application/zip",
                            key=f"dl_{pasta.name}",
                            use_container_width=True,
                        )
